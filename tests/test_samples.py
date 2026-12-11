"""
Runs every program in samples/ exactly as written (the project
description's syntax: ADDI, #immediates, labels on their own line,
; comments) on both architectures and checks the final state.
"""

import re
from pathlib import Path

import pytest

from core.simulator import SimulationController


SAMPLES = Path(__file__).resolve().parent.parent / "samples"

ARCHITECTURES = ["Tomasulo", "Regular Pipeline"]


def initial_registers(text):

    match = re.search(r"; registers:(.*)", text)

    registers = {}

    for part in match.group(1).split(","):

        if "=" not in part:
            continue

        name, value = part.strip().split("=")

        registers[name] = (
            float(value) if name.startswith("F") else int(value)
        )

    return registers


def run_sample(name, architecture):

    text = (SAMPLES / name).read_text(encoding="utf-8")

    controller = SimulationController(architecture=architecture)

    controller.load_program(
        text,
        initial_registers=initial_registers(text)
    )

    state = controller.run()

    return controller.engine, state


def register(state, name):

    group = "floating" if name.startswith("F") else "integer"

    return state["registers"][group][name]


def test_every_sample_is_covered():

    assert sorted(path.name for path in SAMPLES.glob("*.txt")) == [
        "01_spec_example.txt",
        "02_raw_war_waw.txt",
        "03_address_clash.txt",
        "04_branch_mispredict.txt",
        "05_word_and_single.txt",
        "06_cache_lru.txt",
        "07_store_forwarding.txt",
    ]


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_spec_example(architecture):

    engine, state = run_sample("01_spec_example.txt", architecture)

    assert [
        engine.memory.read(address) for address in (0, 8, 16, 24, 32)
    ] == [9.0, 5.0, 7.0, 13.0, 5.0]

    assert register(state, "R1") == 32

    # Taken three times (predicted), mispredicted once on exit.
    assert state["statistics"]["flushes"] == 1
    assert state["statistics"]["branch_accuracy"] == 75.0


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_raw_war_waw(architecture):

    engine, state = run_sample("02_raw_war_waw.txt", architecture)

    expected = {
        "F6": 5.0, "F2": 10.0, "F0": 20.0, "F8": -5.0, "F10": 4.0
    }

    for name, value in expected.items():
        assert register(state, name) == value


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_address_clash(architecture):

    engine, state = run_sample("03_address_clash.txt", architecture)

    assert register(state, "F8") == 7.5
    assert register(state, "F10") == 3.0
    assert engine.memory.read(0) == 7.5

    store, load, add = engine.entries

    if architecture == "Tomasulo":

        # The load starts only after the store has finished,
        # while ADD.D is not held back by the clash.
        assert load.execution_start > store.execution_end
        assert add.execution_start < store.execution_end


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_branch_mispredict(architecture):

    engine, state = run_sample("04_branch_mispredict.txt", architecture)

    assert register(state, "R4") == 4
    assert register(state, "R3") == 9

    assert state["statistics"]["flushes"] == 1
    assert state["statistics"]["branch_accuracy"] == 0.0


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_word_and_single(architecture):

    engine, state = run_sample("05_word_and_single.txt", architecture)

    assert register(state, "R2") == -7
    assert register(state, "F4") == 2.5

    assert engine.memory.read_bytes(96, 8) == bytes.fromhex(
        "FFFFFFF900000000"
    )
    assert engine.memory.read_bytes(104, 4) == bytes.fromhex("40200000")


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_cache_lru(architecture):

    engine, state = run_sample("06_cache_lru.txt", architecture)

    assert engine.cache.hits == 2
    assert engine.cache.misses == 2

    assert register(state, "F0") == 4.0
    assert register(state, "F4") == 4.0


@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_store_forwarding(architecture):

    engine, state = run_sample("07_store_forwarding.txt", architecture)

    assert engine.memory.read(8) == 4.0

    if architecture == "Regular Pipeline":

        store = engine.entries[2]

        assert store.timing[16] == "EX"
        assert store.timing[19] == "MEM"
