
from dataclasses import dataclass, field

from core.instruction import Instruction
from core.parser import InstructionParser
from core.config import (
    TomasuloConfig,
    CacheConfig,
    SimulatorConfig
)

from hardware.registers import RegisterFile
from hardware.memory import Memory
from hardware.cache import Cache
from hardware.branch_predictor import BranchPredictor

from tomasulo.reservation_station import (
    ReservationStationBank
)

from tomasulo.functional_unit import (
    TomasuloFunctionalUnit
)

from tomasulo.load_buffer import LoadBufferBank
from tomasulo.store_buffer import StoreBufferBank
from tomasulo.address_unit import AddressUnit
from tomasulo.cdb import CommonDataBus


@dataclass
class TomasuloEntry:

    uid: int
    pc: int
    instruction: Instruction

    status: str = "ISSUED"

    station: str | None = None

    issue_cycle: int | None = None

    address_start: int | None = None
    address_end: int | None = None

    # Effective address of a load or store, once computed.
    address: int | None = None

    buffer_cycle: int | None = None

    execution_start: int | None = None
    execution_end: int | None = None

    write_result: int | None = None

    predicted_taken: bool | None = None
    predicted_pc: int | None = None
    actual_taken: bool | None = None

    result: int | float | bool | None = None

    # Issued after an unresolved branch (on the
    # predicted path). Held back from execution
    # until that branch resolves.
    speculative: bool = False

    timing: dict = field(default_factory=dict)
    stall_reasons: dict = field(default_factory=dict)


class Tomasulo:

    def __init__(
        self,
        tomasulo_config=None,
        cache_config=None,
        simulator_config=None
    ):

        self.config = (
            tomasulo_config or TomasuloConfig()
        )

        self.cache_config = (
            cache_config or CacheConfig()
        )

        self.simulator_config = (
            simulator_config or SimulatorConfig()
        )

        sc = self.simulator_config
        cc = self.cache_config
        tc = self.config

        self.registers = RegisterFile(
            integer_count=sc.integer_register_count,
            floating_count=sc.floating_register_count
        )

        self.memory = Memory(
            size=sc.memory_size
        )

        self.cache = Cache(
            memory=self.memory,
            number_of_blocks=cc.number_of_blocks,
            block_size=cc.block_size,
            hit_latency=cc.hit_latency,
            miss_penalty=cc.miss_penalty,
            max_concurrent_requests=(
                tc.max_memory_operations
            )
        )

        self.predictor = BranchPredictor(
            initial_state=sc.initial_branch_prediction
        )

        self.station_bank = (
            ReservationStationBank(tc)
        )

        self.load_bank = LoadBufferBank(
            tc.load_buffers
        )

        self.store_bank = StoreBufferBank(
            tc.store_buffers
        )

        self.address_unit = AddressUnit(
            tc.address_latency
        )

        self.cdb = CommonDataBus(
            tc.cdb_count
        )

        self.program = []
        self.labels = {}

        self.reset()

    # =====================================
    # INITIALIZATION
    # =====================================

    def reset(self):

        self.cycle = 0
        self.pc = 0
        self.next_uid = 1

        self.entries = []
        self.entries_by_id = {}

        self.events = []
        self.event_history = []

        self.completed_instructions = 0

        self.stall_count = 0
        self.flush_count = 0

        self.pending_branch = None
        self.predicted_fetch = None

        # Register status saved when a branch issues,
        # used to undo renaming on a misprediction.
        self.branch_checkpoint = None

        self.flushed_instructions = 0

        self.redirected_this_cycle = False

        self.freed_this_cycle = set()

        self.registers.reset()
        self.memory.reset()
        self.cache.reset()

        self.predictor.reset()

        self.station_bank.reset()
        self.load_bank.reset()
        self.store_bank.reset()

        self.address_unit.reset()
        self.cdb.reset()

    def load_program(
        self,
        program,
        labels=None
    ):

        if isinstance(program, str):

            parser = InstructionParser()

            self.program = parser.parse(program)

            self.labels = parser.labels.copy()

        else:

            self.program = list(program)

            if labels is not None:

                self.labels = dict(labels)

            else:

                self.labels = {
                    instruction.label: index
                    for index, instruction
                    in enumerate(self.program)
                    if instruction.label is not None
                }

        self.reset()

    # =====================================
    # LOGGING
    # =====================================

    def log(self, message):

        event = {
            "cycle": self.cycle,
            "message": message
        }

        self.events.append(event)
        self.event_history.append(event)

    def mark(self, instruction_id, stage):

        entry = self.entries_by_id[
            instruction_id
        ]

        entry.timing[self.cycle] = stage

    def stall(self, instruction_id, reason):

        self.stall_count += 1

        if instruction_id is not None:

            entry = self.entries_by_id[
                instruction_id
            ]

            entry.timing.setdefault(
                self.cycle,
                "s"
            )

            entry.stall_reasons[
                self.cycle
            ] = reason

        self.log(
            f"Stall: {reason}"
        )

    def _create_entry(self, instruction):

        entry = TomasuloEntry(
            uid=self.next_uid,
            pc=self.pc,
            instruction=instruction,
            issue_cycle=self.cycle,
            speculative=self.pending_branch is not None
        )

        self.next_uid += 1

        self.entries.append(entry)

        self.entries_by_id[
            entry.uid
        ] = entry

        self.mark(entry.uid, "ISSUE")

        return entry

    def _finish(self, entry):

        if entry.status in ("DONE", "FLUSHED"):
            return

        entry.status = "DONE"

        self.completed_instructions += 1

    # =====================================
    # INSTRUCTION ISSUE
    # =====================================

    def _issue(self):

        if self.redirected_this_cycle:
            return

        if not 0 <= self.pc < len(self.program):

            return

        instruction = self.program[self.pc]

        # Only one unresolved branch at a time:
        # a second branch waits at issue.
        if (
            instruction.is_branch
            and self.pending_branch is not None
        ):

            self.log(
                "Issue waiting: an earlier branch "
                "is unresolved"
            )

            return

        # ------------------------------
        # LOAD / STORE
        # ------------------------------

        if instruction.is_memory:

            bank = (
                self.load_bank
                if instruction.is_load
                else self.store_bank
            )

            buffer = bank.find_free(
                self.freed_this_cycle
            )

            if buffer is None:

                self.stall(
                    None,
                    "No free "
                    + (
                        "load"
                        if instruction.is_load
                        else "store"
                    )
                    + " buffer"
                    + self._freed_note(bank.buffers)
                )

                return

            entry = self._create_entry(
                instruction
            )

            # The base register is captured by the
            # in-order address queue; the effective
            # address fills the buffer's A field later.
            request = self.address_unit.enqueue(
                instruction,
                entry.uid,
                self.registers,
                self.cycle
            )

            if instruction.is_load:

                buffer.issue(
                    instruction,
                    entry.uid,
                    None,
                    self.cycle
                )

                # Capture sources before renaming
                # the destination.
                self.registers.set_tag(
                    instruction.destination,
                    buffer.name
                )

            else:

                buffer.issue_captured(
                    instruction,
                    entry.uid,
                    None,
                    request.store_value,
                    request.store_tag,
                    self.cycle
                )

            entry.station = buffer.name
            entry.buffer_cycle = self.cycle
            entry.status = "ADDRESS_WAIT"

            self.pc += 1

            self.log(
                f"I{entry.uid}: Issued to {buffer.name}"
            )

            return

        # ------------------------------
        # ARITHMETIC / BRANCH
        # ------------------------------

        unit_type = (
            TomasuloFunctionalUnit.get_unit_type(
                instruction
            )
        )

        station = self.station_bank.find_free(
            unit_type,
            self.freed_this_cycle
        )

        if station is None:

            self.stall(
                None,
                f"No free {unit_type} reservation station"
                + self._freed_note(
                    station
                    for station in self.station_bank.stations
                    if station.unit_type == unit_type
                )
            )

            return

        entry = self._create_entry(
            instruction
        )

        latency = (
            TomasuloFunctionalUnit.get_latency(
                instruction,
                self.config
            )
        )

        station.issue(
            instruction,
            entry.uid,
            self.registers,
            latency,
            self.cycle
        )

        entry.station = station.name
        entry.status = "WAITING"

        # IMPORTANT:
        # Capture source operands before
        # updating the destination tag.

        if instruction.writes_register:

            self.registers.set_tag(
                instruction.destination,
                station.name
            )

        self.log(
            f"I{entry.uid}: Issued to {station.name}"
        )

        # ------------------------------
        # BRANCH PREDICTION
        # ------------------------------

        if instruction.is_branch:

            prediction = self.predictor.predict()

            entry.predicted_taken = prediction

            next_pc = (
                self.labels[instruction.target]
                if prediction
                else self.pc + 1
            )

            entry.predicted_pc = next_pc

            self.pending_branch = entry.uid

            self.branch_checkpoint = (
                self._save_register_status()
            )

            self.pc = next_pc

            self.predicted_fetch = (
                next_pc
                if 0 <= next_pc < len(self.program)
                else None
            )

            self.log(
                f"I{entry.uid}: Branch predicted "
                f"{'Taken' if prediction else 'Not Taken'}"
            )

        else:

            self.pc += 1

    # =====================================
    # BRANCH RESOLUTION
    # =====================================

    def _resolve_branch(self, station):

        entry = self.entries_by_id[
            station.instruction_id
        ]

        actual_taken = bool(station.result)

        entry.actual_taken = actual_taken

        actual_pc = (
            self.labels[entry.instruction.target]
            if actual_taken
            else entry.pc + 1
        )

        self.predictor.update(
            actual_taken,
            entry.predicted_taken
        )

        self.log(
            f"I{entry.uid}: Branch resolved "
            f"{'Taken' if actual_taken else 'Not Taken'}"
        )

        if actual_taken != entry.predicted_taken:

            self.flush_count += 1

            self.log(
                f"I{entry.uid}: Branch misprediction, "
                f"fetching from PC {actual_pc}"
            )

            self._flush_after(entry)

            self.pc = actual_pc

            self.redirected_this_cycle = True

        else:

            # Correct prediction: the instructions
            # issued on the predicted path may now run.
            released = [
                younger.uid
                for younger in self.entries
                if younger.speculative
            ]

            for younger in self.entries:
                younger.speculative = False

            if released:

                self.log(
                    f"I{entry.uid}: Prediction correct, "
                    "released "
                    + ", ".join(
                        f"I{uid}" for uid in released
                    )
                )

        self.pending_branch = None
        self.predicted_fetch = None
        self.branch_checkpoint = None

        entry.result = actual_taken

        self._finish(entry)

        station.release()

    # =====================================
    # MISPREDICTION RECOVERY
    # =====================================

    def _freed_note(self, units):

        names = [
            unit.name
            for unit in units
            if unit.name in self.freed_this_cycle
        ]

        if not names:
            return ""

        return (
            f" ({', '.join(names)} freed this cycle, "
            "reusable next cycle)"
        )

    def _tag_owner(self, tag):

        # The unfinished instruction that currently
        # holds a reservation station or buffer.
        for entry in reversed(self.entries):

            if (
                entry.station == tag
                and entry.status
                not in ("DONE", "FLUSHED")
            ):
                return entry.uid

        return None

    def _save_register_status(self):

        return {
            register: self._tag_owner(tag)
            for register, tag
            in self.registers.tags.items()
            if tag is not None
        }

    def _flush_after(self, branch):

        flushed = [
            entry
            for entry in self.entries
            if entry.uid > branch.uid
            and entry.status not in ("DONE", "FLUSHED")
        ]

        if not flushed:

            self.log(
                f"I{branch.uid}: Nothing to flush"
            )

            return

        flushed_ids = {entry.uid for entry in flushed}

        flushed_tags = {
            entry.station
            for entry in flushed
            if entry.station is not None
        }

        # Free every station and buffer they hold.
        for station in self.station_bank.stations:

            if (
                station.busy
                and station.instruction_id in flushed_ids
            ):
                station.release()

        for buffer in (
            self.load_bank.buffers
            + self.store_bank.buffers
        ):

            if (
                buffer.busy
                and buffer.instruction_id in flushed_ids
            ):
                buffer.release()

        self.address_unit.cancel(flushed_ids)

        self.cdb.cancel(flushed_ids)

        # Undo register renaming done by the
        # flushed instructions.
        checkpoint = self.branch_checkpoint or {}

        for register, tag in list(
            self.registers.tags.items()
        ):

            if tag not in flushed_tags:
                continue

            owner_id = checkpoint.get(register)

            owner = (
                self.entries_by_id.get(owner_id)
                if owner_id is not None
                else None
            )

            if owner is None:

                self.registers.clear_tag(register)

            elif owner.status == "DONE":

                # The older producer broadcast while the
                # register was renamed; keep its value.
                self.registers.write(
                    register,
                    owner.result
                )

                self.registers.clear_tag(register)

            else:

                self.registers.set_tag(
                    register,
                    owner.station
                )

        for entry in flushed:

            entry.status = "FLUSHED"

            entry.speculative = False

            self.mark(entry.uid, "FL")

            self.flushed_instructions += 1

        self.log(
            f"I{branch.uid}: Flushed "
            + ", ".join(
                f"I{entry.uid}" for entry in flushed
            )
        )

    # =====================================
    # COMMON DATA BUS
    # =====================================

    def _write_results(self):

        receivers = (
            self.station_bank.stations
            + self.load_bank.buffers
            + self.store_bank.buffers
            + [self.address_unit]
        )

        results = self.cdb.tick(
            self.cycle,
            self.registers,
            receivers
        )

        for result in results:

            entry = self.entries_by_id[
                result.instruction_id
            ]

            entry.result = result.value

            entry.write_result = self.cycle

            self.mark(
                entry.uid,
                "WB"
            )

            if result.tag.startswith("L"):

                buffer = self.load_bank.get_buffer(
                    result.tag
                )

                buffer.release()

            else:

                station = (
                    self.station_bank.get_station(
                        result.tag
                    )
                )

                station.release()

            self._finish(entry)

            self.log(
                f"I{entry.uid}: CDB broadcast "
                f"{result.tag} = {result.value}"
            )

        # Completed results that did not
        # receive access to the CDB must wait.

        for pending in self.cdb.pending:

            if pending.ready_cycle <= self.cycle:

                self.stall(
                    pending.instruction_id,
                    "Structural hazard: CDB busy"
                )

    # =====================================
    # FUNCTIONAL UNIT EXECUTION
    # =====================================

    def _advance_station(self, station):

        entry = self.entries_by_id[
            station.instruction_id
        ]

        stage_number = (
            station.total_latency
            - station.remaining_cycles
            + 1
        )

        self.mark(
            entry.uid,
            f"EX{stage_number}"
        )

        finished = station.advance_execution(
            self.cycle
        )

        if not finished:

            return

        result = TomasuloFunctionalUnit.execute(
            station
        )

        entry.result = result

        entry.execution_end = self.cycle

        self.log(
            f"I{entry.uid}: Execution completed, "
            f"result={result}"
        )

        if entry.instruction.is_branch:

            self._resolve_branch(station)

            return

        if not entry.instruction.writes_register:

            self._finish(entry)

            station.release()

            return

        entry.status = "CDB_WAIT"

        self.cdb.submit(
            station.name,
            result,
            entry.uid,
            self.cycle + 1
        )

    def _execute(self, ready_ids, held_ids=frozenset()):

        # Existing operations occupy their
        # functional units for this cycle.
        executing = [
            station
            for station in self.station_bank.stations
            if station.busy and station.executing
        ]

        for station in executing:

            self._advance_station(station)

        # Each reservation station has its own
        # execution unit (as in the lecture), so every
        # ready station starts executing this cycle.

        candidates = (
            self.station_bank.get_ready_stations()
        )

        for station in candidates:

            # A branch resolved earlier in this loop
            # may have flushed this station.
            if not station.busy:

                continue

            if station.instruction_id not in ready_ids:

                continue

            if station.issue_cycle >= self.cycle:

                continue

            if station.instruction_id in held_ids:

                self.mark(
                    station.instruction_id,
                    "WAIT"
                )

                self.entries_by_id[
                    station.instruction_id
                ].stall_reasons[self.cycle] = (
                    "Issued after an unresolved branch"
                )

                continue

            entry = self.entries_by_id[
                station.instruction_id
            ]

            station.start_execution(
                self.cycle
            )

            entry.execution_start = self.cycle

            entry.status = "EXECUTING"

            self.log(
                f"I{entry.uid}: Execution started "
                f"in {station.name}"
            )

            self._advance_station(station)

        # Record stations waiting for operands.

        for station in (
            self.station_bank.get_busy_stations()
        ):

            if (
                not station.executing
                and not station.completed
                and not station.operands_ready
            ):

                self.mark(
                    station.instruction_id,
                    "WAIT"
                )

    # =====================================
    # MEMORY EXECUTION
    # =====================================

    def _find_address_clash(self, entry, buffer):

        # Lecture 13 rule, checked only against OLDER
        # memory instructions still in a buffer:
        #   load  waits for an older store to the
        #         same address;
        #   store waits for an older load or store
        #         to the same address.
        # Addresses are computed in program order, so
        # every older buffer already has its address.
        candidates = list(self.store_bank.buffers)

        if entry.instruction.is_store:

            candidates += self.load_bank.buffers

        for other in candidates:

            if (
                other.busy
                and other is not buffer
                and other.instruction_id < entry.uid
                and not other.completed
                and other.A is not None
                # Same address, or overlapping bytes
                # (e.g. a 4-byte SW inside an 8-byte S.D).
                and other.A < buffer.A
                + entry.instruction.memory_size
                and buffer.A < other.A
                + other.instruction.memory_size
            ):
                return other.name

        return None

    def _execute_memory(self, ready_ids, held_ids=frozenset()):

        buffers = (
            self.load_bank.get_busy_buffers()
            + self.store_bank.get_busy_buffers()
        )

        buffers.sort(
            key=lambda buffer: buffer.instruction_id
        )

        for buffer in buffers:

            entry = self.entries_by_id[
                buffer.instruction_id
            ]

            if buffer.completed:

                continue

            if buffer.memory_request_id is None:

                if buffer.issue_cycle >= self.cycle:

                    continue

                if not buffer.ready_to_execute:

                    self.mark(
                        entry.uid,
                        "WAIT"
                    )

                    continue

                # An operand received on the
                # CDB this cycle is used next cycle.
                if entry.uid not in ready_ids:

                    continue

                if entry.uid in held_ids:

                    self.mark(entry.uid, "WAIT")

                    continue

                conflict = self._find_address_clash(
                    entry,
                    buffer
                )

                if conflict is not None:

                    self.stall(
                        entry.uid,
                        f"Address conflict: address "
                        f"{buffer.A} matches {conflict}"
                    )

                    continue

                started = buffer.start_memory(
                    self.cache,
                    self.cycle
                )

                if not started:

                    self.stall(
                        entry.uid,
                        "Memory port or cache block busy"
                    )

                    continue

                entry.execution_start = (
                    self.cycle
                )

                entry.status = "MEMORY"

                self.log(
                    f"I{entry.uid}: {buffer.name} "
                    f"memory access, "
                    f"{'hit' if buffer.cache_hit else 'miss'}, "
                    f"latency={buffer.memory_latency}"
                )

            self.mark(
                entry.uid,
                "MEM"
            )

        # Advance shared cache exactly once
        # during each simulated clock cycle.

        self.cache.tick()

        for buffer in buffers:

            if not buffer.check_completion(
                self.cache,
                self.cycle
            ):

                continue

            entry = self.entries_by_id[
                buffer.instruction_id
            ]

            entry.execution_end = self.cycle

            # LOAD must broadcast on CDB.
            if entry.instruction.is_load:

                entry.result = buffer.result

                entry.status = "CDB_WAIT"

                self.cdb.submit(
                    buffer.name,
                    buffer.result,
                    entry.uid,
                    self.cycle + 1
                )

                self.log(
                    f"I{entry.uid}: Load completed, "
                    f"value={buffer.result}"
                )

            # STORE completes without CDB.
            else:

                entry.result = buffer.V

                self.log(
                    f"I{entry.uid}: Stored "
                    f"{buffer.V} at address {buffer.A}"
                )

                self._finish(entry)

                buffer.release()

    # =====================================
    # ADDRESS UNIT
    # =====================================

    def _process_address_unit(
        self,
        address_ready_before_cdb,
        held_ids=frozenset()
    ):

        if not self.address_unit.queue:

            return

        request = self.address_unit.queue[0]

        entry = self.entries_by_id[
            request.instruction_id
        ]

        # A load/store issued after an unresolved
        # branch must not touch memory yet.
        if entry.uid in held_ids:

            self.mark(entry.uid, "WAIT")

            entry.stall_reasons[self.cycle] = (
                "Issued after an unresolved branch"
            )

            return

        # Do not calculate an address using a
        # base value broadcast in this cycle.

        if not address_ready_before_cdb:

            self.mark(
                entry.uid,
                "WAIT"
            )

            return

        previous_remaining = (
            request.remaining_cycles
        )

        self.address_unit.advance(
            self.cycle
        )

        if (
            request.remaining_cycles
            < previous_remaining
        ):

            self.mark(
                entry.uid,
                "ADDR"
            )

            entry.address_start = (
                request.start_cycle
            )

        if request.calculated:

            entry.address_end = (
                request.end_cycle
            )

            entry.status = "BUFFER_WAIT"

            # Write the effective address into the
            # buffer's A field; memory access may
            # start from the next cycle.
            bank = (
                self.load_bank
                if entry.instruction.is_load
                else self.store_bank
            )

            bank.get_buffer(entry.station).A = (
                request.address
            )

            entry.address = request.address

            self.address_unit.queue.popleft()

            self.log(
                f"I{entry.uid}: "
                f"Effective address = {request.address}"
            )

    # =====================================
    # CLOCK CONTROL
    # =====================================

    def step(self):

        if self.is_finished():

            return self.get_state()

        if (
            self.cycle
            >= self.simulator_config.max_cycles
        ):

            raise RuntimeError(
                "Maximum cycle limit reached. "
                "Possible infinite loop."
            )

        self.cycle += 1

        self.events = []

        self.redirected_this_cycle = False

        # Capture which operands were ready
        # at the beginning of this cycle.

        ready_station_ids = {
            station.instruction_id
            for station in self.station_bank.stations
            if station.ready_to_execute
        }

        ready_memory_ids = {
            buffer.instruction_id
            for buffer in (
                self.load_bank.buffers
                + self.store_bank.buffers
            )
            if buffer.ready_to_execute
        }

        address_ready_before_cdb = (
            bool(self.address_unit.queue)
            and self.address_unit.queue[0].base_tag
            is None
        )

        # Instructions on the predicted path stay
        # held for the whole cycle in which their
        # branch resolves; they start next cycle.
        held_ids = frozenset(
            entry.uid
            for entry in self.entries
            if entry.speculative
        )

        # A station or buffer freed during this cycle
        # (write-back, store completion, branch end)
        # can only be reused from the next cycle.
        busy_at_start = {
            unit.name
            for unit in (
                self.station_bank.stations
                + self.load_bank.buffers
                + self.store_bank.buffers
            )
            if unit.busy
        }

        # 1. Broadcast completed results.
        self._write_results()

        # 2. Advance arithmetic execution.
        self._execute(
            ready_station_ids,
            held_ids
        )

        # 3. Advance memory operations.
        self._execute_memory(
            ready_memory_ids,
            held_ids
        )

        # 4. Calculate addresses and dispatch.
        self._process_address_unit(
            address_ready_before_cdb,
            held_ids
        )

        # 5. Issue the next instruction.
        self.freed_this_cycle = {
            unit.name
            for unit in (
                self.station_bank.stations
                + self.load_bank.buffers
                + self.store_bank.buffers
            )
            if unit.name in busy_at_start
            and not unit.busy
        }

        self._issue()

        self.freed_this_cycle = set()

        return self.get_state()

    def run(self, max_cycles=None):

        limit = (
            max_cycles
            if max_cycles is not None
            else self.simulator_config.max_cycles
        )

        executed = 0

        while not self.is_finished():

            if executed >= limit:

                raise RuntimeError(
                    "Simulation exceeded cycle limit"
                )

            self.step()

            executed += 1

        return self.get_state()

    def is_finished(self):

        return (
            self.pc >= len(self.program)

            and self.pending_branch is None

            and not self.address_unit.queue

            and not self.station_bank.get_busy_stations()

            and not self.load_bank.get_busy_buffers()

            and not self.store_bank.get_busy_buffers()

            and not self.cache.pending_requests

            and not self.cdb.pending

            and all(
                entry.status in ("DONE", "FLUSHED")
                for entry in self.entries
            )
        )

    # =====================================
    # GUI AND TIMING TABLE
    # =====================================

    def get_timing_table(self):

        return [
            {
                "id": entry.uid,

                "pc": entry.pc,

                "instruction": entry.instruction.raw,

                "station": entry.station,

                "issue": entry.issue_cycle,

                "address_start": entry.address_start,

                "address_end": entry.address_end,

                "address": entry.address,

                "buffer_cycle": entry.buffer_cycle,

                "execution_start": (
                    entry.execution_start
                ),

                "execution_end": (
                    entry.execution_end
                ),

                "write_result": entry.write_result,

                "result": entry.result,

                "status": entry.status,

                "speculative": entry.speculative,

                "timing": entry.timing.copy(),

                "stall_reasons": (
                    entry.stall_reasons.copy()
                )
            }
            for entry in self.entries
        ]

    def get_instruction_queue(self):

        # Instructions not yet issued, in fetch order
        # from the current PC (the predicted path when
        # a branch is unresolved).
        queue = []

        for pc in range(self.pc, len(self.program)):

            instruction = self.program[pc]

            queue.append({
                "pc": pc,
                "label": instruction.label,
                "instruction": instruction.raw,
                "next": pc == self.pc
            })

        return queue

    def get_state(self):

        return {
            "architecture": "Tomasulo",

            "cycle": self.cycle,

            "pc": self.pc,

            "instruction_status": (
                self.get_timing_table()
            ),

            "reservation_stations": (
                self.station_bank.get_state()
            ),

            "load_buffers": (
                self.load_bank.get_state()
            ),

            "store_buffers": (
                self.store_bank.get_state()
            ),

            "address_unit": (
                self.address_unit.get_state()
            ),

            "common_data_bus": (
                self.cdb.get_state()
            ),

            "registers": (
                self.registers.get_state()
            ),

            "register_status": (
                self.registers.tags.copy()
            ),

            "memory": (
                self.memory.get_state()
            ),

            "cache": (
                self.cache.get_state()
            ),

            "branch_predictor": (
                self.predictor.get_state()
            ),

            "pending_branch": (
                self.pending_branch
            ),

            "instruction_queue": (
                self.get_instruction_queue()
            ),

            "predicted_fetch": (
                self.predicted_fetch
            ),

            "stall_count": self.stall_count,

            "flush_count": self.flush_count,

            "flushed_instructions": (
                self.flushed_instructions
            ),

            "completed_instructions": (
                self.completed_instructions
            ),

            "events": [
                event.copy()
                for event in self.events
            ],

            "finished": self.is_finished()
        }

    def print_timing_table(self):

        print(
            f"{'Instruction':<32}"
            f"{'RS':<7}"
            f"{'Issue':>7}"
            f"{'EX Start':>11}"
            f"{'EX End':>9}"
            f"{'Write':>8}"
        )

        print("-" * 74)

        for entry in self.entries:

            name = (
                f"I{entry.uid}: "
                f"{entry.instruction.raw}"
            )

            print(
                f"{name:<32}"
                f"{entry.station or '-':<7}"
                f"{entry.issue_cycle or '-':>7}"
                f"{entry.execution_start or '-':>11}"
                f"{entry.execution_end or '-':>9}"
                f"{entry.write_result or '-':>8}"
            )
