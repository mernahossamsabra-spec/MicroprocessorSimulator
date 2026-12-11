"""
Click-to-trace: everything one instruction touches at the shown cycle.

trace_instruction(state, uid) looks up instruction I<uid> in a state
snapshot (from an engine's get_state) and lists its reservation
station or buffer, the producers it waits for, its destination and
source registers, its address-unit entry, its CDB entry, and the
memory bytes, cache line and cache request it uses. Each item names
the GUI table and row it lives in (see core.changes.Change).
"""

import re

from core.changes import Change, _fmt


REGISTER = re.compile(r"\b([RF]\d+)\b", re.IGNORECASE)

STORES = {"SD", "SW", "S.D", "S.S"}
LOADS = {"LD", "LW", "L.D", "L.S"}
BRANCHES = {"BEQ", "BNE", "BEQZ", "BNEZ"}
FOUR_BYTES = {"LW", "SW", "L.S", "S.S"}


def split_instruction(text):
    """Opcode, destination register and source registers of one line."""

    text = text.split(":", 1)[1] if ":" in text.split()[0] else text
    parts = text.strip().split(None, 1)
    opcode = parts[0].upper()
    registers = [r.upper() for r in REGISTER.findall(parts[1] if len(parts) > 1 else "")]

    if opcode in STORES or opcode in BRANCHES or not registers:
        return opcode, None, registers

    return opcode, registers[0], registers[1:]


def _register_row(state, name):

    group = "floating" if name.startswith("F") else "integer"
    names = list(state.get("registers", {}).get(group, {}))

    target = f"registers_{group}"

    return target, (names.index(name) if name in names else None)


def _find_unit(state, name):
    """(target, row, unit) of a station or buffer by name."""

    for key in ("reservation_stations", "load_buffers", "store_buffers"):

        for row, unit in enumerate(state.get(key, [])):

            if unit.get("name") == name:
                return key, row, unit

    return None, None, None


def trace_instruction(state, uid):

    entries = state.get("instruction_status", [])

    found = [
        (row, entry) for row, entry in enumerate(entries)
        if entry.get("id") == uid
    ]

    if not found:
        return []

    row, entry = found[0]

    cycle = state.get("cycle", 0)
    pipeline = state.get("architecture") == "Regular Pipeline"

    opcode, destination, sources = split_instruction(entry["instruction"])

    items = []

    name = f"I{uid} {entry['instruction']}"

    # 1. The instruction itself.
    if pipeline:

        stage = entry.get("timing", {}).get(cycle)
        where = (
            "stalled this cycle" if stage == "s"
            else f"stage {stage} this cycle" if stage
            else entry.get("status", "")
        )

        items.append(Change(
            f"{name}: {where}", "pipeline_timing", row,
            cycle if stage else None
        ))

    else:

        items.append(Change(
            f"{name}: {entry.get('status', '')}", "instruction_status", row
        ))

    # 2. Its reservation station or buffer, and what it waits for.
    station = entry.get("station")
    tags = state.get("registers", {}).get("tags", {})
    busy = False

    if not pipeline and station:

        key, unit_row, unit = _find_unit(state, station)

        if unit is not None:

            busy = unit.get("busy") and unit.get("instruction_id") == uid

            if busy:
                note = ""
            elif unit.get("busy"):
                note = f" (now used by I{unit.get('instruction_id')})"
            else:
                note = " (now free)"

            items.append(Change(
                f"{'Held in' if busy else 'Was in'} {station}{note}",
                key,
                unit_row
            ))

            if busy:

                for field in ("Qj", "Qk", "Q"):

                    producer = unit.get(field)

                    if not producer:
                        continue

                    p_key, p_row, _ = _find_unit(state, producer)

                    items.append(Change(
                        f"Waits for {field} = {producer}",
                        p_key or key,
                        p_row
                    ))

    # 3. Registers.
    if destination:

        target, reg_row = _register_row(state, destination)
        tag = tags.get(destination)
        registers = state.get("registers", {})
        group = "floating" if destination.startswith("F") else "integer"
        value = registers.get(group, {}).get(destination)

        if tag and tag == station and busy:
            text = f"Destination {destination}: Qi = {tag} (waits for this instruction)"
        elif tag:
            text = f"Destination {destination}: Qi = {tag} (a later instruction renamed it)"
        else:
            text = f"Destination {destination}: register now {_fmt(value)}"

        items.append(Change(text, target, reg_row))

    for source in dict.fromkeys(sources):

        if source == "R0":
            continue

        target, reg_row = _register_row(state, source)
        group = "floating" if source.startswith("F") else "integer"
        value = state.get("registers", {}).get(group, {}).get(source)
        tag = tags.get(source)

        # The register's value now; the instruction may already have
        # read (or been renamed past) an older value.
        items.append(Change(
            f"Source {source}: register now {_fmt(value)}"
            + (f" (Qi = {tag})" if tag else ""),
            target,
            reg_row
        ))

    # 4. Address unit (Tomasulo).
    unit = state.get("address_unit") or {}

    for queue_row, request in enumerate(unit.get("queue", [])):

        if request.get("instruction_id") == uid:

            items.append(Change(
                "Address calculation in progress"
                + (f": {request.get('address')}"
                   if request.get("address") is not None else ""),
                "address",
                queue_row
            ))

    # 5. Common data bus (Tomasulo).
    bus = state.get("common_data_bus") or {}
    broadcasts = bus.get("broadcasts", [])

    for bus_row, broadcast in enumerate(broadcasts):

        if broadcast.get("instruction_id") == uid:

            items.append(Change(
                f"On the CDB this cycle: {broadcast.get('tag')} = "
                f"{_fmt(broadcast.get('value'))}",
                "cdb",
                bus_row
            ))

    for offset, pending in enumerate(bus.get("pending", [])):

        if pending.get("instruction_id") == uid:

            items.append(Change(
                "Result ready, waiting for the CDB",
                "cdb",
                len(broadcasts) + offset
            ))

    # 6. Memory, cache line and cache request.
    address = entry.get("address")

    if (opcode in LOADS or opcode in STORES) and address is not None:

        size = 4 if opcode in FOUR_BYTES else 8

        items.append(Change(
            f"Memory bytes {address}-{address + size - 1}",
            "memory",
            address,
            span=size
        ))

        cache = state.get("cache", {})

        for line_row, line in enumerate(cache.get("lines", [])):

            data = line.get("data", [])

            if not line.get("valid") or not data:
                continue

            first = line.get("block_number") * len(data)

            if first <= address + size - 1 and address < first + len(data):

                items.append(Change(
                    f"Cache line {line_row} (bytes {first}-{first + len(data) - 1})",
                    "cache_lines",
                    line_row
                ))

        # The cache request is this instruction's only while it is in
        # its memory step (Tomasulo MEMORY status, pipeline MEM stage).
        in_memory = (
            entry.get("timing", {}).get(cycle) == "MEM" if pipeline
            else entry.get("status") == "MEMORY"
        )
        operation = "LOAD" if opcode in LOADS else "STORE"

        for request_row, request in enumerate(cache.get("pending_requests", [])):

            if (
                in_memory
                and request.get("address") == address
                and request.get("operation") == operation
            ):

                items.append(Change(
                    f"Cache {'hit' if request.get('hit') else 'miss'} in progress, "
                    f"{request.get('remaining_cycles')} cycle(s) left",
                    "cache_requests",
                    request_row
                ))

    return items
