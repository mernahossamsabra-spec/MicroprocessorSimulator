
from dataclasses import dataclass

from core.instruction import Instruction


@dataclass
class ReservationStation:

    name: str
    unit_type: str

    busy: bool = False

    instruction: Instruction | None = None
    instruction_id: int | None = None

    op: str | None = None

    Vj: int | float | None = None
    Vk: int | float | None = None

    Qj: str | None = None
    Qk: str | None = None

    A: int | None = None

    remaining_cycles: int = 0
    total_latency: int = 0

    executing: bool = False
    completed: bool = False

    result: int | float | bool | None = None

    issue_cycle: int | None = None
    start_cycle: int | None = None
    end_cycle: int | None = None

    # =====================================
    # ISSUE
    # =====================================

    def issue(
        self,
        instruction,
        instruction_id,
        registers,
        latency,
        cycle
    ):

        if self.busy:
            raise RuntimeError(
                f"Station {self.name} is busy"
            )

        if latency <= 0:
            raise ValueError(
                "Latency must be positive"
            )

        self.busy = True

        self.instruction = instruction
        self.instruction_id = instruction_id

        self.op = instruction.opcode.value

        self.total_latency = latency
        self.remaining_cycles = latency

        self.executing = False
        self.completed = False

        self.result = None

        self.issue_cycle = cycle
        self.start_cycle = None
        self.end_cycle = None

        self.A = instruction.immediate

        self._capture_operand(
            instruction.source1,
            registers,
            "j"
        )

        self._capture_operand(
            instruction.source2,
            registers,
            "k"
        )

    def _capture_operand(
        self,
        register,
        registers,
        operand
    ):

        value_field = f"V{operand}"
        tag_field = f"Q{operand}"

        if register is None:

            setattr(self, tag_field, None)
            setattr(self, value_field, None)

            return

        tag = registers.get_tag(register)

        if tag is None:

            # Operand is available.
            setattr(
                self,
                value_field,
                registers.read(register)
            )

            setattr(
                self,
                tag_field,
                None
            )

        else:

            # Operand is unavailable.
            # Preserve the old V field.
            # It remains dirty until the CDB updates it.
            setattr(
                self,
                tag_field,
                tag
            )

    # =====================================
    # OPERAND READINESS
    # =====================================

    @property
    def operands_ready(self):

        return (
            self.busy
            and self.Qj is None
            and self.Qk is None
        )

    @property
    def ready_to_execute(self):

        return (
            self.operands_ready
            and not self.executing
            and not self.completed
        )

    # =====================================
    # EXECUTION
    # =====================================

    def start_execution(self, cycle):

        if not self.ready_to_execute:

            raise RuntimeError(
                f"Station {self.name} cannot execute"
            )

        self.executing = True
        self.start_cycle = cycle

    def advance_execution(self, cycle):

        if not self.busy or not self.executing:
            return False

        if self.completed:
            return False

        self.remaining_cycles -= 1

        if self.remaining_cycles == 0:

            self.executing = False
            self.completed = True
            self.end_cycle = cycle

            return True

        return False

    # =====================================
    # CDB BROADCAST RECEPTION
    # =====================================

    def receive_broadcast(self, tag, value):

        # Inactive stations ignore broadcasts.
        if not self.busy:
            return []

        updated_operands = []

        if self.Qj == tag:

            self.Vj = value
            self.Qj = None

            updated_operands.append("Vj")

        if self.Qk == tag:

            self.Vk = value
            self.Qk = None

            updated_operands.append("Vk")

        return updated_operands

    # =====================================
    # RELEASE
    # =====================================

    def release(self):

        self.busy = False

        self.executing = False
        self.completed = False

        # Do not erase Op, Vj, Vk, Qj, Qk or A.
        # They are invalid because Busy = 0.

    # =====================================
    # VISUALIZATION
    # =====================================

    def get_state(self):

        return {
            "name": self.name,
            "unit_type": self.unit_type,
            "busy": int(self.busy),
            "op": self.op,

            "Vj": self.Vj,
            "Vk": self.Vk,
            "Qj": self.Qj,
            "Qk": self.Qk,
            "A": self.A,

            "instruction_id": self.instruction_id,

            "remaining_cycles": self.remaining_cycles,

            "executing": self.executing,
            "completed": self.completed,

            "result": self.result,

            "issue_cycle": self.issue_cycle,
            "start_cycle": self.start_cycle,
            "end_cycle": self.end_cycle
        }


class ReservationStationBank:

    def __init__(self, config):

        self.config = config

        self.stations = []

        self.reset()

    def reset(self):

        self.stations = []

        groups = [
            (
                "I",
                "INTEGER",
                self.config.integer_stations
            ),
            (
                "A",
                "ADD",
                self.config.add_stations
            ),
            (
                "M",
                "MUL",
                self.config.multiply_stations
            ),
            (
                "D",
                "DIV",
                self.config.divide_stations
            )
        ]

        for prefix, unit_type, count in groups:

            for index in range(1, count + 1):

                station = ReservationStation(
                    name=f"{prefix}{index}",
                    unit_type=unit_type
                )

                self.stations.append(station)

    def find_free(self, unit_type, exclude=()):

        # exclude: stations freed this cycle, which can
        # only be reused from the next cycle.
        for station in self.stations:

            if (
                station.unit_type == unit_type
                and not station.busy
                and station.name not in exclude
            ):

                return station

        return None

    def get_station(self, name):

        for station in self.stations:

            if station.name == name:

                return station

        raise ValueError(
            f"Unknown station: {name}"
        )

    def get_busy_stations(self):

        return [
            station
            for station in self.stations
            if station.busy
        ]

    def get_ready_stations(self):

        ready = [
            station
            for station in self.stations
            if station.ready_to_execute
        ]

        return sorted(
            ready,
            key=lambda station: station.instruction_id
        )

    def get_state(self):

        return [
            station.get_state()
            for station in self.stations
        ]
