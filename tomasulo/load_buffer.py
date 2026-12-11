
from dataclasses import dataclass

from core.instruction import Instruction


@dataclass
class LoadBuffer:

    name: str

    busy: bool = False

    instruction: Instruction | None = None
    instruction_id: int | None = None

    A: int | None = None

    destination: str | None = None

    memory_request_id: int | None = None

    result: int | float | None = None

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
        cycle
    ):

        if self.busy:
            raise RuntimeError(
                f"Load buffer {self.name} is busy"
            )

        if not instruction.is_load:
            raise ValueError(
                "Expected a load instruction"
            )

        self.busy = True

        self.instruction = instruction
        self.instruction_id = instruction_id

        self.A = address

        self.destination = (
            instruction.destination
        )

        self.memory_request_id = None
        self.result = None

        self.completed = False

        self.issue_cycle = cycle
        self.start_cycle = None
        self.end_cycle = None

        self.cache_hit = None
        self.memory_latency = None

    # =====================================
    # MEMORY EXECUTION
    # =====================================

    @property
    def ready_to_execute(self):

        return (
            self.busy
            and self.A is not None
            and self.memory_request_id is None
            and not self.completed
        )

    def start_memory(self, cache, cycle):

        if not self.ready_to_execute:
            return False

        request_id = cache.request_read(
            self.A,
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

        response = cache.get_result(
            self.memory_request_id
        )

        value = response["value"]

        if self.destination.startswith("R"):
            value = int(value)

        else:
            value = float(value)

        self.result = value

        self.completed = True

        self.end_cycle = cycle

        return True

    # =====================================
    # CDB
    # =====================================

    def receive_broadcast(self, tag, value):

        # The address is already calculated.
        # A load buffer has no pending operands.
        return []

    # =====================================
    # RELEASE
    # =====================================

    def release(self):

        self.busy = False

        self.completed = False

        # Preserve old address and result fields.
        # They are invalid while Busy = 0.

    # =====================================
    # VISUALIZATION
    # =====================================

    def get_state(self):

        return {
            "name": self.name,
            "busy": int(self.busy),
            "A": self.A,

            "instruction": (
                self.instruction.raw
                if self.instruction is not None
                else None
            ),

            "instruction_id": (
                self.instruction_id
            ),

            "destination": self.destination,

            "memory_request_id": (
                self.memory_request_id
            ),

            "result": self.result,

            "completed": self.completed,

            "issue_cycle": self.issue_cycle,

            "start_cycle": self.start_cycle,

            "end_cycle": self.end_cycle,

            "cache_hit": self.cache_hit,

            "memory_latency": (
                self.memory_latency
            )
        }


class LoadBufferBank:

    def __init__(self, count=3):

        if count <= 0:
            raise ValueError(
                "Load buffer count must be positive"
            )

        self.count = count

        self.reset()

    def reset(self):

        self.buffers = [
            LoadBuffer(f"L{i}")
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
            f"Unknown load buffer: {name}"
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
