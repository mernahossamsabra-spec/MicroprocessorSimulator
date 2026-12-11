
from dataclasses import dataclass, field

from core.instruction import Instruction
from core.config import (
    PipelineConfig,
    CacheConfig,
    SimulatorConfig
)
from core.parser import InstructionParser

from hardware.registers import RegisterFile
from hardware.memory import Memory
from hardware.cache import Cache
from hardware.branch_predictor import BranchPredictor

from pipeline.functional_unit import FunctionalUnit
from pipeline.hazard_detection import HazardDetector


@dataclass
class PipelineEntry:

    uid: int
    pc: int
    instruction: Instruction

    stage: str = "IF"

    operand1: int | float | None = None
    operand2: int | float | None = None

    result: int | float | None = None

    execution_cycle: int = 0
    execution_latency: int = 1

    ready_cycle: int | None = None

    address: int | None = None

    # Store data not ready in ID: uid of the older
    # instruction that produces it (read in MEM).
    store_producer: int | None = None

    memory_request_id: int | None = None

    predicted_taken: bool | None = None
    predicted_pc: int | None = None

    actual_taken: bool | None = None
    branch_resolved: bool = False

    timing: dict = field(default_factory=dict)
    stall_reasons: dict = field(default_factory=dict)


class RegularPipeline:

    def __init__(
        self,
        pipeline_config=None,
        cache_config=None,
        simulator_config=None
    ):

        self.config = (
            pipeline_config or PipelineConfig()
        )

        self.cache_config = (
            cache_config or CacheConfig()
        )

        self.simulator_config = (
            simulator_config or SimulatorConfig()
        )

        sc = self.simulator_config
        cc = self.cache_config

        self.registers = RegisterFile(
            integer_count=sc.integer_register_count,
            floating_count=sc.floating_register_count
        )

        self.memory = Memory(
            size=sc.memory_size
        )

        # Regular pipeline has one memory port
        self.cache = Cache(
            memory=self.memory,
            number_of_blocks=cc.number_of_blocks,
            block_size=cc.block_size,
            hit_latency=cc.hit_latency,
            miss_penalty=cc.miss_penalty,
            max_concurrent_requests=1
        )

        self.predictor = BranchPredictor(
            initial_state=sc.initial_branch_prediction
        )

        self.program = []
        self.labels = {}

        self.reset()


    # =====================================
    # SIMULATION INITIALIZATION
    # =====================================

    def reset(self):

        self.cycle = 0
        self.pc = 0

        self.next_uid = 1

        self.entries = []

        self.fetch_entry = None
        self.decode_entry = None

        self.events = []
        self.event_history = []

        self.flush_count = 0
        self.stall_count = 0

        self.completed_instructions = 0

        self.redirected_this_cycle = False

        self.registers.reset()
        self.memory.reset()
        self.cache.reset()
        self.predictor.reset()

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
    # EVENT AND TIMING RECORDING
    # =====================================

    def log(self, message):

        event = {
            "cycle": self.cycle,
            "message": message
        }

        self.events.append(event)
        self.event_history.append(event)

    def mark(self, entry, stage_name):

        entry.timing[self.cycle] = stage_name

    def stall(self, entry, reason):

        self.mark(entry, "s")

        entry.stall_reasons[self.cycle] = reason

        self.stall_count += 1

        self.log(
            f"I{entry.uid}: Stall - {reason}"
        )


    # =====================================
    # FETCH STAGE
    # =====================================

    def _fetch(self):

        if self.fetch_entry is not None:
            return

        if not 0 <= self.pc < len(self.program):
            return

        instruction = self.program[self.pc]

        entry = PipelineEntry(
            uid=self.next_uid,
            pc=self.pc,
            instruction=instruction
        )

        self.next_uid += 1

        next_pc = self.pc + 1

        if instruction.is_branch:

            prediction = self.predictor.predict()

            entry.predicted_taken = prediction

            if prediction:

                next_pc = self.labels[
                    instruction.target
                ]

            entry.predicted_pc = next_pc

            self.log(
                f"I{entry.uid}: Branch predicted "
                f"{'Taken' if prediction else 'Not Taken'}"
            )

        self.pc = next_pc

        self.entries.append(entry)

        self.fetch_entry = entry

        self.mark(entry, "F")

        self.log(
            f"I{entry.uid}: Fetched {instruction.raw}"
        )


    # =====================================
    # BRANCH RESOLUTION
    # =====================================

    def _resolve_branch(self, entry):

        hazard = HazardDetector.check_operands(
            entry,
            self.entries,
            self.registers,
            self.cycle,
            self.config.forwarding_enabled
        )

        if hazard.stalled:

            self.stall(entry, hazard.reason)

            return False

        entry.operand1 = hazard.operand1
        entry.operand2 = hazard.operand2

        for event in hazard.forwarding_events:

            self.log(
                f"I{entry.uid}: {event}"
            )

        actual_taken = bool(
            FunctionalUnit.execute(
                entry.instruction,
                entry.operand1,
                entry.operand2
            )
        )

        entry.actual_taken = actual_taken
        entry.branch_resolved = True

        actual_pc = (
            self.labels[entry.instruction.target]
            if actual_taken
            else entry.pc + 1
        )

        self.predictor.update(
            actual_taken,
            entry.predicted_taken
        )

        self.mark(entry, "D")

        self.log(
            f"I{entry.uid}: Branch resolved "
            f"{'Taken' if actual_taken else 'Not Taken'}"
        )

        if actual_pc != entry.predicted_pc:

            self.flush_count += 1

            self.log(
                f"I{entry.uid}: Misprediction"
            )

            # Fetch and discard the wrong-path
            # instruction if no younger fetch exists.
            if self.fetch_entry is None:

                self._fetch()

            # Flush only younger instructions.
            if self.fetch_entry is not None:

                wrong_entry = self.fetch_entry

                if wrong_entry.uid > entry.uid:

                    wrong_entry.stage = "FLUSHED"

                    if (
                        self.cycle
                        not in wrong_entry.timing
                    ):
                        self.mark(wrong_entry, "FL")

                    self.log(
                        f"I{wrong_entry.uid}: Flushed"
                    )

                    self.fetch_entry = None

            self.pc = actual_pc

            self.redirected_this_cycle = True

        return True


    # =====================================
    # DECODE STAGE
    # =====================================

    def _decode(self):

        if self.decode_entry is not None:
            return

        if self.fetch_entry is None:
            return

        entry = self.fetch_entry

        self.fetch_entry = None

        entry.stage = "ID"

        self.decode_entry = entry

        if entry.instruction.is_branch:

            self._resolve_branch(entry)

        else:

            self.mark(entry, "D")


    # =====================================
    # EXECUTION ISSUE
    # =====================================

    def _issue_execution(self):

        entry = self.decode_entry

        if entry is None:
            return

        instruction = entry.instruction

        # Branches resolve in decode.
        if instruction.is_branch:

            if not entry.branch_resolved:

                self._resolve_branch(entry)

                # Do not enter EX during
                # the same cycle as resolution.
                return

        # Check WAW hazards
        waw_reason = HazardDetector.check_waw(
            entry,
            self.entries
        )

        if waw_reason is not None:

            self.stall(entry, waw_reason)

            return

        # Check operand availability
        if not instruction.is_branch:

            hazard = HazardDetector.check_operands(
                entry,
                self.entries,
                self.registers,
                self.cycle,
                self.config.forwarding_enabled
            )

            if hazard.stalled:

                self.stall(
                    entry,
                    hazard.reason
                )

                return

            entry.operand1 = hazard.operand1
            entry.operand2 = hazard.operand2

            entry.store_producer = hazard.store_producer

            for event in hazard.forwarding_events:

                self.log(
                    f"I{entry.uid}: {event}"
                )

        unit_name = FunctionalUnit.get_name(
            instruction
        )

        # The integer unit is non-pipelined.
        # FP units allow one new operation per cycle.
        if unit_name == "INTEGER":

            integer_busy = any(
                older.uid != entry.uid
                and older.stage == "EX"
                and FunctionalUnit.get_name(
                    older.instruction
                ) == "INTEGER"
                for older in self.entries
            )

            if integer_busy:

                self.stall(
                    entry,
                    "Structural hazard: integer unit busy"
                )

                return

        entry.execution_latency = (
            FunctionalUnit.get_latency(
                instruction,
                self.config
            )
        )

        if entry.execution_latency <= 0:

            raise ValueError(
                "Execution latency must be positive"
            )

        entry.execution_cycle = 0
        entry.stage = "EX"

        self.decode_entry = None

        # First EX cycle starts now.
        self._advance_execution_entry(entry)


    # =====================================
    # EXECUTE STAGE
    # =====================================

    def _advance_execution_entry(self, entry):

        entry.execution_cycle += 1

        stage_name = FunctionalUnit.get_stage_name(
            entry.instruction,
            entry.execution_cycle
        )

        self.mark(
            entry,
            stage_name
        )

        if (
            entry.execution_cycle
            < entry.execution_latency
        ):
            return

        instruction = entry.instruction

        if instruction.is_branch:

            entry.result = None

        elif instruction.is_memory:

            entry.address = FunctionalUnit.execute(
                instruction,
                entry.operand1,
                entry.operand2
            )

            self.log(
                f"I{entry.uid}: Effective address "
                f"= {entry.address}"
            )

        else:

            entry.result = FunctionalUnit.execute(
                instruction,
                entry.operand1,
                entry.operand2
            )

            if instruction.writes_register:

                # Result available starting next cycle
                entry.ready_cycle = self.cycle + 1

                self.log(
                    f"I{entry.uid}: EX result "
                    f"= {entry.result}"
                )

        entry.stage = "MEM"

    def _execute(self):

        executing = [
            entry
            for entry in self.entries
            if entry.stage == "EX"
        ]

        for entry in executing:

            self._advance_execution_entry(entry)


    # =====================================
    # MEMORY STAGE
    # =====================================

    def _memory(self):

        memory_entries = [
            entry
            for entry in self.entries
            if entry.stage == "MEM"
        ]

        for entry in memory_entries:

            # Arithmetic and branch instructions
            # pass through MEM without accessing cache.
            if not entry.instruction.is_memory:

                self.mark(entry, "MEM")

                entry.stage = "WB"

                continue

            # Start memory request if not started.
            if entry.memory_request_id is None:

                clash = self._memory_clash(
                    entry,
                    memory_entries
                )

                if clash is not None:

                    self.stall(entry, clash)

                    continue

                if (
                    entry.instruction.is_store
                    and entry.store_producer is not None
                ):

                    # The stored value is needed only now,
                    # in MEM, so it can be forwarded here.
                    if not self._take_store_data(entry):

                        continue

                if entry.instruction.is_load:

                    request_id = (
                        self.cache.request_read(
                            entry.address,
                            entry.instruction.memory_format
                        )
                    )

                else:

                    request_id = (
                        self.cache.request_write(
                            entry.address,
                            entry.operand1,
                            entry.instruction.memory_format
                        )
                    )

                if request_id is None:

                    self.stall(
                        entry,
                        "Structural hazard: memory port busy"
                    )

                    continue

                entry.memory_request_id = request_id

                request = (
                    self.cache.pending_requests[
                        request_id
                    ]
                )

                self.log(
                    f"I{entry.uid}: Cache "
                    f"{'hit' if request.hit else 'miss'}, "
                    f"latency={request.total_latency}"
                )

            # MEM means the operation is accessing
            # memory, including cache miss wait cycles.
            self.mark(entry, "MEM")

        # Advance the memory hardware exactly once.
        # The request's first tick represents its
        # first MEM cycle.
        self.cache.tick()

        for entry in memory_entries:

            if not entry.instruction.is_memory:
                continue

            request_id = entry.memory_request_id

            if request_id is None:
                continue

            if not self.cache.is_complete(request_id):
                continue

            result = self.cache.get_result(
                request_id
            )

            if entry.instruction.is_load:

                entry.result = result["value"]

                # Match the destination register type
                if entry.instruction.destination.startswith("R"):

                    entry.result = int(entry.result)

                else:

                    entry.result = float(entry.result)

                # Load forwarding begins next cycle
                entry.ready_cycle = self.cycle + 1

                self.log(
                    f"I{entry.uid}: Loaded "
                    f"{entry.result}"
                )

            else:

                self.log(
                    f"I{entry.uid}: Stored "
                    f"{result['value']} at "
                    f"address {entry.address}"
                )

            entry.stage = "WB"


    def _take_store_data(self, entry):

        producer = next(
            older
            for older in self.entries
            if older.uid == entry.store_producer
        )

        register = entry.instruction.source1

        if producer.stage == "DONE":

            # Take the producer's own result, not the
            # register file, which a younger instruction
            # may already have overwritten.
            entry.operand1 = producer.result

        elif (
            self.config.forwarding_enabled
            and producer.ready_cycle is not None
            and producer.ready_cycle <= self.cycle
        ):

            entry.operand1 = producer.result

            self.log(
                f"I{entry.uid}: {register} forwarded "
                f"into MEM from instruction {producer.uid}"
            )

        else:

            self.stall(
                entry,
                f"RAW hazard: waiting for {register} "
                f"from instruction {producer.uid} "
                "(store data, needed in MEM)"
            )

            return False

        entry.store_producer = None

        return True

    def _memory_clash(self, entry, memory_entries):
        """
        An older load/store still in MEM whose bytes
        overlap this access (and at least one is a
        store) must finish first.
        """

        start = entry.address
        end = start + entry.instruction.memory_size

        for older in memory_entries:

            if older.uid >= entry.uid:
                continue

            if not older.instruction.is_memory:
                continue

            if older.stage != "MEM":
                continue

            if not (
                older.instruction.is_store
                or entry.instruction.is_store
            ):
                continue

            older_start = older.address
            older_end = (
                older_start
                + older.instruction.memory_size
            )

            if start < older_end and older_start < end:

                return (
                    f"Address conflict: waiting for "
                    f"I{older.uid} at address {older_start}"
                )

        return None

    # =====================================
    # WRITE-BACK STAGE
    # =====================================

    def _write_back(self):

        candidates = [
            entry
            for entry in self.entries
            if entry.stage == "WB"
        ]

        candidates.sort(
            key=lambda entry: entry.uid
        )

        register_write_used = False

        for entry in candidates:

            instruction = entry.instruction

            writes_register = (
                instruction.writes_register
                and instruction.destination != "R0"
            )

            if writes_register:

                # Single register write-back port
                if register_write_used:

                    self.stall(
                        entry,
                        "Structural hazard: "
                        "write-back port busy"
                    )

                    continue

                self.registers.write(
                    instruction.destination,
                    entry.result
                )

                register_write_used = True

                self.log(
                    f"I{entry.uid}: WB "
                    f"{instruction.destination} "
                    f"= {entry.result}"
                )

            self.mark(entry, "WB")

            entry.stage = "DONE"

            self.completed_instructions += 1


    # =====================================
    # CLOCK CONTROL
    # =====================================

    def step(self):

        if self.is_finished():
            return self.get_state()

        if self.cycle >= self.simulator_config.max_cycles:

            raise RuntimeError(
                "Maximum cycle limit reached. "
                "Possible infinite loop."
            )

        self.cycle += 1

        self.events = []

        self.redirected_this_cycle = False

        # Reverse stage processing prevents an
        # instruction from advancing twice per cycle.

        self._write_back()

        self._memory()

        self._execute()

        self._issue_execution()

        self._decode()

        # Keep fetched instruction waiting when
        # decode is occupied.
        if self.fetch_entry is not None:

            if (
                self.cycle
                not in self.fetch_entry.timing
            ):

                self.stall(
                    self.fetch_entry,
                    "Front-end stall: decode busy"
                )

        if not self.redirected_this_cycle:

            self._fetch()

        return self.get_state()

    def run(self, max_cycles=None):

        limit = (
            max_cycles
            if max_cycles is not None
            else self.simulator_config.max_cycles
        )

        cycles_executed = 0

        while not self.is_finished():

            if cycles_executed >= limit:

                raise RuntimeError(
                    "Simulation exceeded cycle limit"
                )

            self.step()

            cycles_executed += 1

        return self.get_state()

    def is_finished(self):

        no_more_fetches = (
            self.pc >= len(self.program)
        )

        all_entries_finished = all(
            entry.stage in ("DONE", "FLUSHED")
            for entry in self.entries
        )

        return (
            no_more_fetches
            and all_entries_finished
            and self.fetch_entry is None
            and self.decode_entry is None
            and not self.cache.pending_requests
        )


    # =====================================
    # TIMING TABLE AND GUI STATE
    # =====================================

    def get_timing_table(self):

        return [
            {
                "id": entry.uid,
                "pc": entry.pc,
                "instruction": entry.instruction.raw,
                "address": entry.address,
                "timing": entry.timing.copy(),
                "stall_reasons": (
                    entry.stall_reasons.copy()
                ),
                "status": entry.stage
            }
            for entry in self.entries
        ]

    def get_state(self):

        return {
            "architecture": "Regular Pipeline",

            "cycle": self.cycle,

            "pc": self.pc,

            "instruction_status": (
                self.get_timing_table()
            ),

            "pipeline_stages": [
                {
                    "id": entry.uid,
                    "instruction": (
                        entry.instruction.raw
                    ),
                    "stage": entry.stage,
                    "current_cycle_stage": (
                        entry.timing.get(self.cycle, "")
                    )
                }
                for entry in self.entries
                if entry.stage not in (
                    "DONE",
                    "FLUSHED"
                )
            ],

            "registers": self.registers.get_state(),

            "memory": self.memory.get_state(),

            "cache": self.cache.get_state(),

            "branch_predictor": (
                self.predictor.get_state()
            ),

            "stall_count": self.stall_count,

            "flush_count": self.flush_count,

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

        header = f"{'Instruction':<32}"

        for cycle in range(1, self.cycle + 1):

            header += f"{cycle:>5}"

        print(header)
        print("-" * len(header))

        for entry in self.entries:

            name = (
                f"I{entry.uid}: "
                f"{entry.instruction.raw}"
            )

            row = f"{name:<32}"

            for cycle in range(
                1,
                self.cycle + 1
            ):

                stage = entry.timing.get(
                    cycle,
                    ""
                )

                row += f"{stage:>5}"

            if entry.stage == "FLUSHED":

                row += " [FLUSHED]"

            print(row)
