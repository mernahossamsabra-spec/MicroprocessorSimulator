
from dataclasses import dataclass
from collections import deque

from core.instruction import Instruction


@dataclass
class AddressRequest:

    instruction: Instruction

    instruction_id: int

    issue_cycle: int

    base_value: int | None = None

    base_tag: str | None = None

    store_value: int | float | None = None

    store_tag: str | None = None

    address: int | None = None

    remaining_cycles: int = 1

    calculated: bool = False

    start_cycle: int | None = None

    end_cycle: int | None = None


class AddressUnit:

    name = "ADDRESS_UNIT"

    def __init__(self, latency=1):

        if latency <= 0:
            raise ValueError(
                "Address latency must be positive"
            )

        self.latency = latency

        self.reset()

    def reset(self):

        self.queue = deque()

        self.last_stall_reason = None

    # =====================================
    # CAPTURE OPERANDS
    # =====================================

    @staticmethod
    def capture_operand(register, registers):

        tag = registers.get_tag(register)

        if tag is None:

            return (
                registers.read(register),
                None
            )

        return None, tag

    # =====================================
    # ADD MEMORY INSTRUCTION
    # =====================================

    def enqueue(
        self,
        instruction,
        instruction_id,
        registers,
        cycle
    ):

        if not instruction.is_memory:
            raise ValueError(
                "Address unit expects load/store"
            )

        if self.queue:

            if (
                instruction_id
                <= self.queue[-1].instruction_id
            ):

                raise ValueError(
                    "Memory instructions must enter "
                    "in program order"
                )

        if instruction.is_load:

            base_register = instruction.source1

        else:

            base_register = instruction.source2

        base_value, base_tag = (
            self.capture_operand(
                base_register,
                registers
            )
        )

        store_value = None
        store_tag = None

        if instruction.is_store:

            store_value, store_tag = (
                self.capture_operand(
                    instruction.source1,
                    registers
                )
            )

        request = AddressRequest(
            instruction=instruction,

            instruction_id=instruction_id,

            issue_cycle=cycle,

            base_value=base_value,

            base_tag=base_tag,

            store_value=store_value,

            store_tag=store_tag,

            remaining_cycles=self.latency
        )

        self.queue.append(request)

        return request

    # =====================================
    # CDB RECEPTION
    # =====================================

    def receive_broadcast(self, tag, value):

        updated = []

        for request in self.queue:

            if (
                tag is not None
                and request.base_tag == tag
            ):

                request.base_value = int(value)

                request.base_tag = None

                updated.append(
                    f"I{request.instruction_id}:base"
                )

            if (
                tag is not None
                and request.store_tag == tag
            ):

                request.store_value = value

                request.store_tag = None

                updated.append(
                    f"I{request.instruction_id}:store"
                )

        return updated

    # =====================================
    # EFFECTIVE ADDRESS CONFLICTS
    # =====================================

    @staticmethod
    def find_conflict(
        instruction,
        address,
        load_buffers,
        store_buffers
    ):

        # Both LOAD and STORE check
        # every active store buffer.

        for buffer in store_buffers:

            if (
                buffer.busy
                and buffer.A == address
            ):

                return buffer.name

        # Only STORE also checks
        # every active load buffer.

        if instruction.is_store:

            for buffer in load_buffers:

                if (
                    buffer.busy
                    and buffer.A == address
                ):

                    return buffer.name

        return None

    # =====================================
    # ADDRESS CALCULATION
    # =====================================

    def advance(self, cycle):

        self.last_stall_reason = None

        if not self.queue:
            return None

        # Only the oldest request may calculate
        # its effective address.

        request = self.queue[0]

        if request.calculated:
            return request

        if request.issue_cycle >= cycle:
            return None

        if request.base_tag is not None:

            self.last_stall_reason = (
                f"Waiting for base register "
                f"from {request.base_tag}"
            )

            return None

        if request.start_cycle is None:

            request.start_cycle = cycle

        request.remaining_cycles -= 1

        if request.remaining_cycles > 0:
            return None

        request.address = (
            request.base_value
            + request.instruction.offset
        )

        request.calculated = True

        request.end_cycle = cycle

        return request

    # =====================================
    # BUFFER ADMISSION
    # =====================================

    def try_dispatch(
        self,
        load_bank,
        store_bank,
        cycle
    ):

        self.last_stall_reason = None

        if not self.queue:
            return None

        request = self.queue[0]

        if not request.calculated:
            return None

        # Buffer admission occurs after the
        # address calculation has completed.

        if request.end_cycle >= cycle:
            return None

        instruction = request.instruction

        conflict = self.find_conflict(
            instruction,
            request.address,
            load_bank.buffers,
            store_bank.buffers
        )

        if conflict is not None:

            self.last_stall_reason = (
                f"Address conflict: "
                f"address {request.address} "
                f"matches {conflict}"
            )

            return None

        if instruction.is_load:

            buffer = load_bank.find_free()

            if buffer is None:

                self.last_stall_reason = (
                    "No free load buffer"
                )

                return None

            buffer.issue(
                instruction,
                request.instruction_id,
                request.address,
                cycle
            )

        else:

            buffer = store_bank.find_free()

            if buffer is None:

                self.last_stall_reason = (
                    "No free store buffer"
                )

                return None

            buffer.issue_captured(
                instruction,
                request.instruction_id,
                request.address,
                request.store_value,
                request.store_tag,
                cycle
            )

        self.queue.popleft()

        return buffer

    # =====================================
    # SIMULATION SUPPORT
    # =====================================

    def cancel(self, instruction_ids):

        ids = set(instruction_ids)

        self.queue = deque(
            request
            for request in self.queue
            if request.instruction_id not in ids
        )

    def get_state(self):

        return {
            "latency": self.latency,

            "stall_reason": (
                self.last_stall_reason
            ),

            "queue": [
                {
                    "instruction_id": (
                        request.instruction_id
                    ),

                    "instruction": (
                        request.instruction.raw
                    ),

                    "base_value": (
                        request.base_value
                    ),

                    "base_tag": (
                        request.base_tag
                    ),

                    "store_value": (
                        request.store_value
                    ),

                    "store_tag": (
                        request.store_tag
                    ),

                    "address": request.address,

                    "remaining_cycles": (
                        request.remaining_cycles
                    ),

                    "calculated": (
                        request.calculated
                    ),

                    "issue_cycle": (
                        request.issue_cycle
                    ),

                    "start_cycle": (
                        request.start_cycle
                    ),

                    "end_cycle": (
                        request.end_cycle
                    )
                }
                for request in self.queue
            ]
        }
