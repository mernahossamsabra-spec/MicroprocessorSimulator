
from dataclasses import dataclass

from pipeline.forwarding import ForwardingUnit


@dataclass
class HazardResult:

    stalled: bool

    reason: str = ""

    operand1: int | float | None = None

    operand2: int | float | None = None

    forwarding_events: tuple = ()

    # Store whose data is not ready in ID: the
    # older instruction that will produce it.
    store_producer: int | None = None


class HazardDetector:

    @staticmethod
    def check_waw(entry, entries):

        destination = entry.instruction.destination

        if destination is None or destination == "R0":
            return None

        for older in entries:

            if older.uid >= entry.uid:
                continue

            if older.stage in ("DONE", "FLUSHED"):
                continue

            if older.instruction.destination == destination:

                return (
                    f"WAW hazard: {destination} "
                    f"is still reserved by "
                    f"instruction {older.uid}"
                )

        return None

    @staticmethod
    def check_operands(
        entry,
        entries,
        registers,
        cycle,
        forwarding_enabled=True
    ):

        instruction = entry.instruction

        store_producer = None

        # A store needs only its base register to
        # compute the address in EX. If its data is
        # not ready yet, it is picked up in MEM.
        if instruction.is_store:

            source1 = ForwardingUnit.resolve(
                instruction.source1,
                entry,
                entries,
                registers,
                cycle,
                forwarding_enabled
            )

            if not source1.ready:

                store_producer = source1.producer_id

                source1 = ForwardingUnit.resolve(
                    None, entry, entries, registers, cycle
                )

        else:

            source1 = ForwardingUnit.resolve(
                instruction.source1,
                entry,
                entries,
                registers,
                cycle,
                forwarding_enabled
            )

        source2 = ForwardingUnit.resolve(
            instruction.source2,
            entry,
            entries,
            registers,
            cycle,
            forwarding_enabled
        )

        if not source1.ready:
            return HazardResult(
                stalled=True,
                reason=source1.reason
            )

        if not source2.ready:
            return HazardResult(
                stalled=True,
                reason=source2.reason
            )

        forwarding_events = []

        if source1.forwarded:

            forwarding_events.append(
                f"{instruction.source1} forwarded "
                f"from instruction {source1.producer_id}"
            )

        if source2.forwarded:

            forwarding_events.append(
                f"{instruction.source2} forwarded "
                f"from instruction {source2.producer_id}"
            )

        return HazardResult(
            stalled=False,
            operand1=source1.value,
            operand2=source2.value,
            forwarding_events=tuple(forwarding_events),
            store_producer=store_producer
        )
