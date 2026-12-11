"""
What changed between two consecutive cycles.

compute_changes(previous, current) compares two state snapshots
(as returned by an engine's get_state) and lists every change in
the current cycle. Each change names the GUI table it belongs to
(target) and the row in that table, so the GUI can jump to it.
"""

import re
import struct
from dataclasses import dataclass


@dataclass
class Change:

    text: str

    # Which table the change belongs to, e.g. "registers_floating".
    target: str

    # Row in that table (for "memory": the first changed address).
    row: int | None = None

    # Optional column (the pipeline timing table uses the cycle).
    column: int | None = None

    # How many memory bytes the item covers (only for "memory").
    span: int = 1


def _fmt(value):

    if isinstance(value, float):
        return f"{value:g}"

    return "-" if value is None else str(value)


def _instruction_changes(previous, current, cycle, pipeline):

    changes = []

    before = {
        entry["id"]: entry
        for entry in previous.get("instruction_status", [])
    }

    target = "pipeline_timing" if pipeline else "instruction_status"

    for row, entry in enumerate(current.get("instruction_status", [])):

        uid = entry["id"]
        name = f"I{uid} {entry.get('instruction', '')}"
        column = cycle if pipeline else None

        def add(text):
            changes.append(Change(text, target, row, column))

        old = before.get(uid, {})

        if entry.get("status") == "FLUSHED" and old.get("status") != "FLUSHED":
            add(f"{name}: flushed (wrong path)")
            continue

        if pipeline:

            stage = entry.get("timing", {}).get(cycle)

            if stage == "WB":
                add(f"{name}: write-back")

            continue

        if entry.get("issue") == cycle:
            add(f"{name}: issued to {entry.get('station') or '-'}")

        if (
            entry.get("execution_start") == cycle
            and entry.get("execution_end") != cycle
        ):
            add(f"{name}: started executing")

        if (
            entry.get("execution_end") == cycle
            and entry.get("execution_start") != cycle
        ):
            add(f"{name}: finished executing")

        elif (
            entry.get("execution_end") == cycle
            and entry.get("execution_start") == cycle
        ):
            add(f"{name}: executed (1 cycle)")

        if entry.get("write_result") == cycle:
            add(f"{name}: wrote result {_fmt(entry.get('result'))}")

    return changes


def _register_changes(previous, current):

    changes = []

    old = previous.get("registers", {})
    new = current.get("registers", {})

    old_tags = old.get("tags", {})
    new_tags = new.get("tags", {})

    for group, target in (
        ("integer", "registers_integer"),
        ("floating", "registers_floating"),
    ):

        old_values = old.get(group, {})

        for row, (name, value) in enumerate(new.get(group, {}).items()):

            if old_values.get(name) != value:
                changes.append(Change(
                    f"{name} = {_fmt(value)} (was {_fmt(old_values.get(name))})",
                    target,
                    row
                ))

            old_tag = old_tags.get(name)
            new_tag = new_tags.get(name)

            if old_tag != new_tag:

                text = (
                    f"{name}: Qi = {new_tag} (waits for {new_tag})"
                    if new_tag
                    else f"{name}: Qi cleared ({old_tag} wrote it)"
                )

                changes.append(Change(text, target, row))

    return changes


def _unit_changes(previous, current, key, target, kind):

    changes = []

    old = {
        unit["name"]: unit
        for unit in previous.get(key, [])
    }

    for row, unit in enumerate(current.get(key, [])):

        before = old.get(unit["name"], {})

        if unit.get("busy") and not before.get("busy"):

            what = unit.get("op") or unit.get("instruction") or ""

            changes.append(Change(
                f"{kind} {unit['name']} filled: {what} "
                f"(I{unit.get('instruction_id')})",
                target,
                row
            ))

        elif before.get("busy") and not unit.get("busy"):

            changes.append(Change(
                f"{kind} {unit['name']} freed",
                target,
                row
            ))

    return changes


def _cdb_changes(current, cycle):

    changes = []

    bus = current.get("common_data_bus") or {}

    for row, broadcast in enumerate(bus.get("broadcasts", [])):

        if broadcast.get("cycle") != cycle:
            continue

        receivers = ", ".join(
            f"{r['name']}.{'/'.join(r.get('operands', []))}"
            for r in broadcast.get("updated_receivers", [])
        )

        text = (
            f"CDB: {broadcast.get('tag')} = {_fmt(broadcast.get('value'))}"
            + (f" to {receivers}" if receivers else "")
        )

        changes.append(Change(text, "cdb", row))

    return changes


STORE_EVENT = re.compile(r"I(\d+): Stored (\S+) at address (\d+)")

STORE_FORMATS = {
    "SW": (">i", 4),
    "S.S": (">f", 4),
}


def _memory_runs(addresses):

    runs = []

    for address in sorted(addresses):

        if runs and address == runs[-1][1] + 1:
            runs[-1][1] = address
        else:
            runs.append([address, address])

    return runs


def _memory_changes(previous, current):

    old = previous.get("memory", {})
    new = current.get("memory", {})

    changed = {
        address
        for address, value in new.items()
        if address in old and old[address] != value
    }

    instructions = {
        entry["id"]: entry.get("instruction", "")
        for entry in current.get("instruction_status", [])
    }

    changes = []

    # Stores completed this cycle, with their size and format.
    for event in current.get("events", []):

        match = STORE_EVENT.search(event.get("message", ""))

        if not match:
            continue

        uid = int(match.group(1))
        address = int(match.group(3))
        text = instructions.get(uid, "")
        opcode = text.split()[0].upper() if text else ""
        fmt, size = STORE_FORMATS.get(opcode, (">d", 8))

        span = range(address, address + size)

        if not all(a in new and a in old for a in span):
            continue

        value = struct.unpack(fmt, bytes(new[a] for a in span))[0]
        was = struct.unpack(fmt, bytes(old[a] for a in span))[0]

        hex_bytes = " ".join(f"{new[a]:02X}" for a in span)

        changes.append(Change(
            f"Memory {address}-{address + size - 1} = {_fmt(value)} "
            f"(was {_fmt(was)}) by I{uid}: {hex_bytes}",
            "memory",
            address
        ))

        changed -= set(span)

    # Any other bytes that changed (none in normal runs).
    for start, end in _memory_runs(changed):

        changes.append(Change(
            f"Memory {start}-{end} written: "
            + " ".join(f"{new[a]:02X}" for a in range(start, end + 1)),
            "memory",
            start
        ))

    return changes


def _cache_changes(previous, current):

    changes = []

    old = previous.get("cache", {})
    new = current.get("cache", {})

    old_ids = {
        request["request_id"]
        for request in old.get("pending_requests", [])
    }

    for row, request in enumerate(new.get("pending_requests", [])):

        if request["request_id"] in old_ids:
            continue

        changes.append(Change(
            f"Cache {'hit' if request.get('hit') else 'miss'}: "
            f"{request.get('operation', '').lower()} at address "
            f"{request.get('address')} (block {request.get('block_number')})",
            "cache_requests",
            row
        ))

    old_lines = old.get("lines", [])

    for row, line in enumerate(new.get("lines", [])):

        before = old_lines[row] if row < len(old_lines) else {}

        if not line.get("valid"):
            continue

        if (
            not before.get("valid")
            or before.get("block_number") != line.get("block_number")
        ):

            size = len(line.get("data", []))
            first = line.get("block_number") * size

            replaced = (
                f", replacing block {before.get('block_number')}"
                if before.get("valid") else ""
            )

            changes.append(Change(
                f"Cache line {row} filled with bytes "
                f"{first}-{first + size - 1}{replaced}",
                "cache_lines",
                row
            ))

        elif before.get("data") != line.get("data"):

            changes.append(Change(
                f"Cache line {row} updated by a store",
                "cache_lines",
                row
            ))

    return changes


def _predictor_changes(previous, current):

    old = previous.get("branch_predictor", {})
    new = current.get("branch_predictor", {})

    if old.get("bits") != new.get("bits"):

        return [Change(
            f"Branch predictor {old.get('bits')} to {new.get('bits')} "
            f"({new.get('state')})",
            "predictor"
        )]

    return []


def compute_changes(previous, current):
    """List the changes made in current's cycle (previous = cycle - 1)."""

    if not previous or not current:
        return []

    cycle = current.get("cycle", 0)

    pipeline = current.get("architecture") == "Regular Pipeline"

    changes = []

    changes += _instruction_changes(previous, current, cycle, pipeline)

    if not pipeline:

        changes += _cdb_changes(current, cycle)

        changes += _unit_changes(
            previous, current,
            "reservation_stations", "reservation_stations", "Station"
        )
        changes += _unit_changes(
            previous, current, "load_buffers", "load_buffers", "Load buffer"
        )
        changes += _unit_changes(
            previous, current, "store_buffers", "store_buffers", "Store buffer"
        )

    changes += _register_changes(previous, current)
    changes += _cache_changes(previous, current)
    changes += _memory_changes(previous, current)
    changes += _predictor_changes(previous, current)

    return changes
