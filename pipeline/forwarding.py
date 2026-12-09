
from dataclasses import dataclass


@dataclass
class OperandResult:

    ready: bool

    value: int | float | None = None

    forwarded: bool = False

    producer_id: int | None = None

    reason: str = ""


class ForwardingUnit:

    @staticmethod
    def resolve(
        register,
        consumer,
        entries,
        registers,
        cycle,
        enabled=True
    ):

        if register is None:
            return OperandResult(ready=True)

        if register == "R0":
            return OperandResult(
                ready=True,
                value=0
            )

        # Find older instructions that write this register
        producers = [
            entry
            for entry in entries
            if entry.uid < consumer.uid
            and entry.instruction.destination == register
            and entry.stage != "FLUSHED"
        ]

        if not producers:

            return OperandResult(
                ready=True,
                value=registers.read(register)
            )

        # Use the youngest older producer
        producer = max(
            producers,
            key=lambda entry: entry.uid
        )

        # Already written into the register file
        if producer.stage == "DONE":

            return OperandResult(
                ready=True,
                value=registers.read(register)
            )

        # Result is available through forwarding
        if (
            enabled
            and producer.ready_cycle is not None
            and producer.ready_cycle <= cycle
        ):

            return OperandResult(
                ready=True,
                value=producer.result,
                forwarded=True,
                producer_id=producer.uid
            )

        return OperandResult(
            ready=False,
            producer_id=producer.uid,
            reason=(
                f"RAW hazard: waiting for {register} "
                f"from instruction {producer.uid}"
            )
        )
