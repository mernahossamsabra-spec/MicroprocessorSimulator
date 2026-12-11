
from dataclasses import dataclass

from core.instruction import Instruction


@dataclass
class StoreBuffer:

    name: str

    busy: bool = False

    instruction: Instruction | None = None
    instruction_id: int | None = None

    A: int | None = None

    V: int | float | None = None
    Q: str | None = None

    memory_request_id: int | None = None

    completed: bool = False

    issue_cycle: int | None = None
    start_cycle: int | None = None
    end_cycle: int | None = None

    cache_hit: bool | None = None
    memory_latency: int | None = None

    # =====================================
    # ISSUE
    # =====================================

    def issue(
        self,
        instruction,
        instruction_id,
        address,
        registers,
        cycle
    ):

        if not instruction.is_store:
            raise ValueError(
                "Expected a store instruction"
            )

        register = instruction.source1

        tag = registers.get_tag(register)

        value = (
            registers.read(register)
            if tag is None
            else None
        )

        self.issue_captured(
            instruction,
            instruction_id,
            address,
            value,
            tag,
            cycle
        )

    def issue_captured(
        self,
        instruction,
        instruction_id,
        address,
        value,
        tag,
        cycle
    ):

        if self.busy:
            raise RuntimeError(
                f"Store buffer {self.name} is busy"
            )

        if not instruction.is_store:
            raise ValueError(
                "Expected a store instruction"
            )

        self.busy = True

        self.instruction = instruction
        self.instruction_id = instruction_id

        self.A = address

        if tag is None:

            self.V = value
            self.Q = None

        else:

            # Old V may remain dirty.
            self.Q = tag

        self.memory_request_id = None

        self.completed = False

        self.issue_cycle = cycle
        self.start_cycle = None
        self.end_cycle = None

        self.cache_hit = None
        self.memory_latency = None

    # =====================================
    # OPERAND READINESS
    # =====================================

    @property
    def ready_to_execute(self):

        return (
            self.busy
            and self.A is not None
            and self.Q is None
            and self.V is not None
            and self.memory_request_id is None
            and not self.completed
        )

    # =====================================
    # CDB RECEPTION
    # =====================================

    def receive_broadcast(self, tag, value):

        if not self.busy:
            return []

        if tag is not None and self.Q == tag:

            self.V = value
            self.Q = None

            return ["V"]

        return []

    # =====================================
    # MEMORY EXECUTION
    # =====================================

    def start_memory(self, cache, cycle):

        if not self.ready_to_execute:
            return False

        request_id = cache.request_write(
            self.A,
            self.V,
            self.instruction.memory_format
        )

        if request_id is None:
            return False

        self.memory_request_id = request_id

        self.start_cycle = cycle

        request = cache.pending_requests[
            request_id
        ]

        self.cache_hit = request.hit

        self.memory_latency = (
            request.total_latency
        )

        return True

    def check_completion(self, cache, cycle):

        if not self.busy:
            return False

        if self.completed:
            return False

        if self.memory_request_id is None:
            return False

        if not cache.is_complete(
            self.memory_request_id
        ):
            return False

        cache.get_result(
            self.memory_request_id
        )

        self.completed = True
        self.end_cycle = cycle

        return True

    # =====================================
    # RELEASE
    # =====================================

    def release(self):

        self.busy = False
        self.completed = False

        # Preserve A, V and Q as dirty fields.

    # =====================================
    # VISUALIZATION
    # =====================================

    def get_state(self):

        return {
            "name": self.name,
            "busy": int(self.busy),

            "A": self.A,
            "V": self.V,
            "Q": self.Q,

            "instruction": (
                self.instruction.raw
                if self.instruction is not None
                else None
            ),

            "instruction_id": (
                self.instruction_id
            ),

            "memory_request_id": (
                self.memory_request_id
            ),

            "completed": self.completed,

            "issue_cycle": self.issue_cycle,

            "start_cycle": self.start_cycle,

            "end_cycle": self.end_cycle,

            "cache_hit": self.cache_hit,

            "memory_latency": (
                self.memory_latency
            )
        }


class StoreBufferBank:

    def __init__(self, count=3):

        if count <= 0:
            raise ValueError(
                "Store buffer count must be positive"
            )

        self.count = count

        self.reset()

    def reset(self):

        self.buffers = [
            StoreBuffer(f"S{i}")
            for i in range(1, self.count + 1)
        ]

    def find_free(self, exclude=()):

        # exclude: buffers freed this cycle, which can
        # only be reused from the next cycle.
        for buffer in self.buffers:

            if (
                not buffer.busy
                and buffer.name not in exclude
            ):
                return buffer

        return None

    def get_buffer(self, name):

        for buffer in self.buffers:

            if buffer.name == name:
                return buffer

        raise ValueError(
            f"Unknown store buffer: {name}"
        )

    def get_busy_buffers(self):

        return [
            buffer
            for buffer in self.buffers
            if buffer.busy
        ]

    def get_state(self):

        return [
            buffer.get_state()
            for buffer in self.buffers
        ]
