
import pytest

from core.config import TomasuloConfig
from core.parser import InstructionParser

from hardware.registers import RegisterFile

from tomasulo.reservation_station import (
    ReservationStation,
    ReservationStationBank
)

from tomasulo.functional_unit import (
    TomasuloFunctionalUnit
)

from tomasulo.cdb import CommonDataBus


def parse_instruction(text):

    return InstructionParser().parse(text)[0]


# =====================================
# RESERVATION STATION TESTS
# =====================================


def test_station_initialization():

    station = ReservationStation(
        "A1",
        "ADD"
    )

    assert station.busy is False
    assert station.Qj is None
    assert station.Qk is None
    assert station.ready_to_execute is False


def test_station_bank():

    bank = ReservationStationBank(
        TomasuloConfig()
    )

    assert len(bank.stations) == 10

    assert bank.find_free("INTEGER").name == "I1"
    assert bank.find_free("ADD").name == "A1"
    assert bank.find_free("MUL").name == "M1"
    assert bank.find_free("DIV").name == "D1"


def test_issue_ready_operands():

    registers = RegisterFile()

    registers.write("F2", 5)
    registers.write("F4", 7)

    station = ReservationStation(
        "A1",
        "ADD"
    )

    instruction = parse_instruction(
        "ADD.D F0, F2, F4"
    )

    station.issue(
        instruction,
        1,
        registers,
        4,
        1
    )

    assert station.busy is True

    assert station.Vj == 5
    assert station.Vk == 7

    assert station.Qj is None
    assert station.Qk is None

    assert station.ready_to_execute is True


def test_issue_waiting_operand():

    registers = RegisterFile()

    registers.set_tag("F2", "M1")
    registers.write("F4", 3)

    station = ReservationStation(
        "A1",
        "ADD"
    )

    instruction = parse_instruction(
        "ADD.D F0, F2, F4"
    )

    station.issue(
        instruction,
        2,
        registers,
        4,
        2
    )

    assert station.Qj == "M1"
    assert station.Qk is None

    assert station.Vk == 3

    assert station.ready_to_execute is False


def test_busy_station_rejected():

    registers = RegisterFile()

    station = ReservationStation(
        "A1",
        "ADD"
    )

    instruction = parse_instruction(
        "ADD.D F0, F2, F4"
    )

    station.issue(
        instruction,
        1,
        registers,
        4,
        1
    )

    with pytest.raises(RuntimeError):

        station.issue(
            instruction,
            2,
            registers,
            4,
            2
        )


def test_dirty_fields_after_release():

    registers = RegisterFile()

    registers.write("F2", 8)
    registers.write("F4", 5)

    station = ReservationStation(
        "M1",
        "MUL"
    )

    station.issue(
        parse_instruction(
            "MUL.D F0, F2, F4"
        ),
        1,
        registers,
        7,
        1
    )

    station.release()

    assert station.busy is False

    # Dirty fields remain.
    assert station.op == "MUL.D"
    assert station.Vj == 8
    assert station.Vk == 5

    assert station.ready_to_execute is False


def test_dirty_field_on_reissue():

    registers = RegisterFile()

    registers.write("F2", 8)
    registers.write("F4", 5)

    station = ReservationStation(
        "M1",
        "MUL"
    )

    station.issue(
        parse_instruction(
            "MUL.D F0, F2, F4"
        ),
        1,
        registers,
        7,
        1
    )

    station.release()

    registers.set_tag("F6", "A1")
    registers.write("F8", 3)

    station.issue(
        parse_instruction(
            "MUL.D F10, F6, F8"
        ),
        2,
        registers,
        7,
        10
    )

    # Old Vj remains dirty.
    assert station.Vj == 8

    # Qj identifies the actual producer.
    assert station.Qj == "A1"

    assert station.Vk == 3
    assert station.Qk is None

    assert not station.ready_to_execute

    station.receive_broadcast(
        "A1",
        10
    )

    assert station.Vj == 10
    assert station.Qj is None

    assert station.ready_to_execute


def test_old_tag_cleared_on_reissue():

    registers = RegisterFile()

    registers.set_tag("F2", "M2")

    station = ReservationStation(
        "A1",
        "ADD"
    )

    instruction = parse_instruction(
        "ADD.D F0, F2, F4"
    )

    station.issue(
        instruction,
        1,
        registers,
        4,
        1
    )

    assert station.Qj == "M2"

    station.release()

    registers.clear_tag("F2")
    registers.write("F2", 12)

    station.issue(
        instruction,
        2,
        registers,
        4,
        10
    )

    assert station.Vj == 12
    assert station.Qj is None


def test_inactive_station_ignores_broadcast():

    station = ReservationStation(
        "M1",
        "MUL"
    )

    station.Vj = 8
    station.Qj = "A1"

    updated = station.receive_broadcast(
        "A1",
        20
    )

    assert updated == []

    assert station.Vj == 8
    assert station.Qj == "A1"


def test_broadcast_updates_both_operands():

    registers = RegisterFile()

    registers.set_tag("F2", "M1")

    station = ReservationStation(
        "A1",
        "ADD"
    )

    station.issue(
        parse_instruction(
            "ADD.D F0, F2, F2"
        ),
        2,
        registers,
        4,
        2
    )

    assert station.Qj == "M1"
    assert station.Qk == "M1"

    updated = station.receive_broadcast(
        "M1",
        9
    )

    assert updated == ["Vj", "Vk"]

    assert station.Vj == 9
    assert station.Vk == 9

    assert station.operands_ready


# =====================================
# FUNCTIONAL UNIT TESTS
# =====================================


def test_functional_unit_selection():

    instruction = parse_instruction(
        "MUL.D F0, F2, F4"
    )

    assert (
        TomasuloFunctionalUnit.get_unit_type(
            instruction
        ) == "MUL"
    )

    assert (
        TomasuloFunctionalUnit.get_latency(
            instruction,
            TomasuloConfig()
        ) == 7
    )


def test_execution_latency():

    registers = RegisterFile()

    registers.write("F2", 5)
    registers.write("F4", 3)

    station = ReservationStation(
        "A1",
        "ADD"
    )

    station.issue(
        parse_instruction(
            "ADD.D F0, F2, F4"
        ),
        1,
        registers,
        4,
        1
    )

    station.start_execution(2)

    for cycle in range(2, 5):

        assert not (
            station.advance_execution(cycle)
        )

    assert station.remaining_cycles == 1

    assert station.advance_execution(5)

    assert station.completed

    assert station.end_cycle == 5

    result = TomasuloFunctionalUnit.execute(
        station
    )

    assert result == 8.0


def test_branch_uses_integer_station():

    parser = InstructionParser()

    instructions = parser.parse("""
        LOOP: DADDI R1, R1, -1
        BNEZ R1, LOOP
    """)

    branch = instructions[1]

    assert (
        TomasuloFunctionalUnit.get_unit_type(
            branch
        ) == "INTEGER"
    )

    registers = RegisterFile()

    registers.write("R1", 3)

    station = ReservationStation(
        "I1",
        "INTEGER"
    )

    station.issue(
        branch,
        2,
        registers,
        1,
        2
    )

    station.start_execution(3)
    station.advance_execution(3)

    result = TomasuloFunctionalUnit.execute(
        station
    )

    assert result is True


def test_cannot_execute_waiting_station():

    registers = RegisterFile()

    registers.set_tag("F2", "M1")

    station = ReservationStation(
        "A1",
        "ADD"
    )

    station.issue(
        parse_instruction(
            "ADD.D F0, F2, F4"
        ),
        2,
        registers,
        4,
        2
    )

    with pytest.raises(RuntimeError):

        station.start_execution(3)


# =====================================
# COMMON DATA BUS TESTS
# =====================================


def test_cdb_updates_register():

    registers = RegisterFile()

    registers.set_tag("F0", "M1")

    cdb = CommonDataBus()

    cdb.submit(
        "M1",
        20,
        1,
        5
    )

    cdb.tick(
        5,
        registers,
        []
    )

    assert registers.read("F0") == 20

    assert registers.get_tag("F0") is None


def test_cdb_updates_waiting_station():

    registers = RegisterFile()

    registers.set_tag("F0", "M1")

    registers.write("F4", 3)

    station = ReservationStation(
        "A1",
        "ADD"
    )

    station.issue(
        parse_instruction(
            "ADD.D F2, F0, F4"
        ),
        2,
        registers,
        4,
        2
    )

    assert station.Qj == "M1"

    cdb = CommonDataBus()

    cdb.submit(
        "M1",
        20,
        1,
        5
    )

    cdb.tick(
        5,
        registers,
        [station]
    )

    assert station.Vj == 20
    assert station.Qj is None

    assert station.ready_to_execute


def test_cdb_register_renaming():

    registers = RegisterFile()

    registers.set_tag("F0", "M1")

    # Younger instruction writes F0.
    registers.set_tag("F0", "A1")

    cdb = CommonDataBus()

    cdb.submit(
        "M1",
        20,
        1,
        5
    )

    cdb.tick(
        5,
        registers,
        []
    )

    # Older result must not overwrite F0.
    assert registers.read("F0") == 0

    assert registers.get_tag("F0") == "A1"

    cdb.submit(
        "A1",
        12,
        2,
        6
    )

    cdb.tick(
        6,
        registers,
        []
    )

    assert registers.read("F0") == 12

    assert registers.get_tag("F0") is None


def test_cdb_single_bus_conflict():

    registers = RegisterFile()

    registers.set_tag("F0", "A1")
    registers.set_tag("F2", "M1")

    cdb = CommonDataBus(
        bus_count=1
    )

    # Submit younger instruction first.
    cdb.submit("M1", 20, 2, 8)
    cdb.submit("A1", 10, 1, 8)

    results = cdb.tick(
        8,
        registers,
        []
    )

    assert len(results) == 1

    assert results[0].tag == "A1"

    assert registers.read("F0") == 10

    assert registers.get_tag("F2") == "M1"

    results = cdb.tick(
        9,
        registers,
        []
    )

    assert results[0].tag == "M1"

    assert registers.read("F2") == 20


def test_cdb_ready_cycle():

    registers = RegisterFile()

    registers.set_tag("F0", "M1")

    cdb = CommonDataBus()

    cdb.submit(
        "M1",
        20,
        1,
        9
    )

    results = cdb.tick(
        8,
        registers,
        []
    )

    assert results == []

    assert registers.read("F0") == 0

    cdb.tick(
        9,
        registers,
        []
    )

    assert registers.read("F0") == 20


def test_cdb_cancel():

    registers = RegisterFile()

    cdb = CommonDataBus()

    cdb.submit("M1", 20, 1, 5)
    cdb.submit("A1", 10, 2, 5)

    cdb.cancel([2])

    assert len(cdb.pending) == 1

    assert cdb.pending[0].tag == "M1"
