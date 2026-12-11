from pathlib import Path

import pytest

from core.changes import compute_changes
from core.simulator import SimulationController


SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def run_to(name, architecture, cycle, registers=None):

    controller = SimulationController(architecture=architecture)

    controller.load_program(
        (SAMPLES / name).read_text(encoding="utf-8"),
        initial_registers=registers or {}
    )

    for _ in range(cycle):
        state = controller.step()

    return controller, state


def texts(changes):

    return [change.text for change in changes]


def test_no_changes_at_cycle_zero():

    controller = SimulationController(architecture="Tomasulo")

    controller.load_program("ADDI R1, R0, #1")

    assert controller.get_previous_state() is None
    assert compute_changes(None, controller.get_state()) == []


def test_tomasulo_cycle_changes():

    controller, state = run_to(
        "01_spec_example.txt", "Tomasulo", 30, {"F4": 2.0, "F6": 1.0}
    )

    changes = compute_changes(controller.get_previous_state(), state)
    found = texts(changes)

    assert "I15 L.D F0, 0(R1): wrote result 3" in found
    assert "CDB: L3 = 3 to M1.Vj" in found
    assert "Load buffer L3 freed" in found
    assert "Store buffer S1 freed" in found
    assert (
        "Memory 0-7 = 9 (was 4) by I6: 40 22 00 00 00 00 00 00" in found
    )

    memory = next(c for c in changes if c.target == "memory")
    assert memory.row == 0

    register = next(c for c in changes if c.text.startswith("F0 ="))
    assert register.target == "registers_floating"
    assert register.row == 0


def test_one_cycle_execution_listed_once():

    controller, state = run_to(
        "01_spec_example.txt", "Tomasulo", 16, {"F4": 2.0, "F6": 1.0}
    )

    found = texts(compute_changes(controller.get_previous_state(), state))

    assert "I14 BNE R1, R2, LOOP: executed (1 cycle)" in found
    assert not any("I14" in t and "started" in t for t in found)


@pytest.mark.parametrize("architecture", ["Tomasulo", "Regular Pipeline"])
def test_flush_and_predictor_changes(architecture):

    controller, state = run_to(
        "04_branch_mispredict.txt", architecture, 4
    )

    found = texts(compute_changes(controller.get_previous_state(), state))

    assert "I3 ADDI R3, R0, #9: flushed (wrong path)" in found
    assert any(t.startswith("Branch predictor 11 to 10") for t in found)


@pytest.mark.parametrize(
    "architecture, cycle", [("Tomasulo", 14), ("Regular Pipeline", 15)]
)
def test_four_byte_store_shown_with_its_own_format(architecture, cycle):

    controller, state = run_to(
        "05_word_and_single.txt", architecture, cycle, {"F2": 2.5}
    )

    found = texts(compute_changes(controller.get_previous_state(), state))

    assert "Memory 96-99 = -7 (was 0) by I2: FF FF FF F9" in found


def test_changes_follow_previous_and_slider():

    controller, forward = run_to(
        "01_spec_example.txt", "Tomasulo", 30, {"F4": 2.0, "F6": 1.0}
    )

    expected = texts(compute_changes(
        controller.get_previous_state(), forward
    ))

    controller.go_to_cycle(10)
    back = controller.previous_cycle()
    assert back["cycle"] == 9

    controller.go_to_cycle(30)
    again = controller.get_state()

    assert texts(compute_changes(
        controller.get_previous_state(), again
    )) == expected
