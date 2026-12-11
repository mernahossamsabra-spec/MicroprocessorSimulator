
import pytest

from core.config import CacheConfig, TomasuloConfig
from core.parser import InstructionParser
from core.instruction import Opcode
from core.simulator import SimulationController
from hardware.memory import Memory


# =====================================
# LW / SW / L.S / S.S (problem 14)
# =====================================


@pytest.mark.parametrize(
    "line, opcode, size",
    [
        ("LW R1, 0(R2)", Opcode.LW, 4),
        ("SW R1, 8(R2)", Opcode.SW, 4),
        ("L.S F1, 0(R2)", Opcode.L_S, 4),
        ("S.S F1, 4(R2)", Opcode.S_S, 4),
        ("L.D F1, 0(R2)", Opcode.L_D, 8),
        ("LD R1, 0(R2)", Opcode.LD, 8),
    ]
)
def test_memory_opcodes_parse(line, opcode, size):

    instruction = InstructionParser().parse(line)[0]

    assert instruction.opcode == opcode
    assert instruction.is_memory
    assert instruction.memory_size == size


def test_lw_requires_integer_register():

    with pytest.raises(ValueError):
        InstructionParser().parse("LW F1, 0(R2)")

    with pytest.raises(ValueError):
        InstructionParser().parse("L.S R1, 0(R2)")


def test_memory_word_and_single_formats():

    memory = Memory()

    memory.write(100, -5, ">i")

    assert memory.read_bytes(100, 4) == bytes.fromhex("FFFFFFFB")
    assert memory.read(100, ">i") == -5

    memory.write(200, 1.5, ">f")

    assert memory.read_bytes(200, 4) == bytes.fromhex("3FC00000")
    assert memory.read(200, ">f") == 1.5


@pytest.mark.parametrize(
    "architecture",
    ["Tomasulo", "Regular Pipeline"]
)
def test_word_and_single_programs(architecture):

    controller = SimulationController(
        architecture=architecture
    )

    controller.load_program(
        """
        ADDI R1, R0, #-7
        SW R1, 96(R0)
        LW R2, 96(R0)
        S.S F2, 104(R0)
        L.S F4, 104(R0)
        """,
        initial_registers={"F2": 2.5}
    )

    state = controller.run()

    memory = controller.engine.memory

    assert state["registers"]["integer"]["R2"] == -7
    assert state["registers"]["floating"]["F4"] == 2.5

    assert memory.read_bytes(96, 4) == bytes.fromhex("FFFFFFF9")
    assert memory.read_bytes(104, 4) == bytes.fromhex("40200000")

    # The 4-byte accesses leave the next bytes alone.
    assert memory.read_bytes(100, 4) == bytes(4)


def test_partial_overlap_is_an_address_clash():

    controller = SimulationController(
        architecture="Tomasulo",
        cache_config=CacheConfig(miss_penalty=10)
    )

    # SW writes bytes 20-23, inside the double at 16-23.
    controller.load_program(
        """
        ADDI R1, R0, #1
        SW R1, 20(R0)
        L.D F0, 16(R0)
        """
    )

    controller.run()

    store, load = controller.engine.entries[1:]

    assert load.execution_start > store.execution_end

    assert any(
        "Address conflict" in event["message"]
        for event in controller.engine.event_history
    )


# =====================================
# INSTRUCTION QUEUE (problem 10)
# =====================================


def test_instruction_queue_state():

    controller = SimulationController(
        architecture="Tomasulo"
    )

    state = controller.load_program(
        "ADDI R1, R0, #1\nADDI R2, R0, #2\nADDI R3, R0, #3"
    )

    queue = state["instruction_queue"]

    assert [e["pc"] for e in queue] == [0, 1, 2]
    assert queue[0]["next"] is True

    state = controller.step()

    assert [e["instruction"] for e in state["instruction_queue"]] == [
        "ADDI R2, R0, #2",
        "ADDI R3, R0, #3",
    ]

    state = controller.run()

    assert state["instruction_queue"] == []


# =====================================
# INTEGER LATENCY (problem 11)
# =====================================


def test_integer_latency_is_used():

    controller = SimulationController(
        architecture="Tomasulo",
        tomasulo_config=TomasuloConfig(integer_latency=3)
    )

    controller.load_program("ADDI R1, R0, #5")

    controller.run()

    entry = controller.engine.entries[0]

    assert entry.execution_end - entry.execution_start == 2


# =====================================
# STATISTICS (problem 18)
# =====================================


def test_branch_prediction_count_in_statistics():

    controller = SimulationController()

    state = controller.load_program("ADDI R1, R0, #1")

    assert state["statistics"]["branch_predictions"] == 0
