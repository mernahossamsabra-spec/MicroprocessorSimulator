
from dataclasses import dataclass


@dataclass
class BroadcastResult:

    tag: str
    value: int | float
    instruction_id: int
    ready_cycle: int


class CommonDataBus:

    def __init__(self, bus_count=1):

        if bus_count <= 0:

            raise ValueError(
                "CDB count must be positive"
            )

        self.bus_count = bus_count

        self.reset()

    def reset(self):

        self.pending = []

        self.broadcasts = []

        self.history = []

    # =====================================
    # SUBMIT COMPLETED RESULT
    # =====================================

    def submit(
        self,
        tag,
        value,
        instruction_id,
        ready_cycle
    ):

        if any(
            item.tag == tag
            for item in self.pending
        ):

            raise RuntimeError(
                f"Result from {tag} is already pending"
            )

        result = BroadcastResult(
            tag=tag,
            value=value,
            instruction_id=instruction_id,
            ready_cycle=ready_cycle
        )

        self.pending.append(result)

    # =====================================
    # BROADCAST RESULTS
    # =====================================

    def tick(
        self,
        cycle,
        registers,
        receivers
    ):

        self.broadcasts = []

        eligible = [
            result
            for result in self.pending
            if result.ready_cycle <= cycle
        ]

        # Oldest instruction receives priority.
        eligible.sort(
            key=lambda result: (
                result.instruction_id
            )
        )

        selected = eligible[:self.bus_count]

        for result in selected:

            self.pending.remove(result)

            updated_registers = registers.publish(
                result.tag,
                result.value
            )

            updated_receivers = []

            for receiver in receivers:

                updated_operands = (
                    receiver.receive_broadcast(
                        result.tag,
                        result.value
                    )
                )

                if updated_operands:

                    updated_receivers.append({
                        "name": receiver.name,
                        "operands": updated_operands
                    })

            event = {
                "cycle": cycle,
                "tag": result.tag,
                "value": result.value,
                "instruction_id": (
                    result.instruction_id
                ),
                "updated_registers": (
                    updated_registers
                ),
                "updated_receivers": (
                    updated_receivers
                )
            }

            self.broadcasts.append(event)
            self.history.append(event)

        return selected

    def cancel(self, instruction_ids):

        ids = set(instruction_ids)

        self.pending = [
            result
            for result in self.pending
            if result.instruction_id not in ids
        ]

    # =====================================
    # VISUALIZATION
    # =====================================

    def get_state(self):

        return {
            "bus_count": self.bus_count,

            "broadcasts": [
                event.copy()
                for event in self.broadcasts
            ],

            "pending": [
                {
                    "tag": result.tag,
                    "value": result.value,
                    "instruction_id": (
                        result.instruction_id
                    ),
                    "ready_cycle": (
                        result.ready_cycle
                    )
                }
                for result in self.pending
            ]
        }
