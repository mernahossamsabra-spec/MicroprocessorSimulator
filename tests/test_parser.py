
import pytest

from core.instruction import Opcode
from core.parser import InstructionParser


def test_integer_instruction():

    parser = InstructionParser()

    instruction = parser.parse(
        "DADD R1, R2, R3"
    )[0]

    assert instruction.opcode == Opcode.DADD
    assert instruction.destination == "R1"
    assert instruction.source1 == "R2"
    assert instruction.source2 == "R3"


def test_immediate_instruction():

    parser = InstructionParser()

    instruction = parser.parse(
        "DADDI R1, R2, 5"
    )[0]

    assert instruction.immediate == 5


def test_floating_point_instruction():

    parser = InstructionParser()

    instruction = parser.parse(
        "MUL.D F0, F2, F4"
    )[0]

    assert instruction.opcode == Opcode.MUL_D
    assert instruction.destination == "F0"
    assert instruction.source1 == "F2"
    assert instruction.source2 == "F4"
    assert instruction.is_floating_point


def test_load_instruction():

    parser = InstructionParser()

    instruction = parser.parse(
        "LD R1, 8(R2)"
    )[0]

    assert instruction.is_load
    assert instruction.destination == "R1"
    assert instruction.source1 == "R2"
    assert instruction.offset == 8


def test_store_instruction():

    parser = InstructionParser()

    instruction = parser.parse(
        "SD R1, 8(R2)"
    )[0]

    assert instruction.is_store
    assert instruction.destination is None
    assert instruction.source1 == "R1"
    assert instruction.source2 == "R2"
    assert instruction.offset == 8


def test_floating_point_load():

    parser = InstructionParser()

    instruction = parser.parse(
        "L.D F2, 0(R1)"
    )[0]

    assert instruction.is_load
    assert instruction.destination == "F2"


def test_branch_and_label():

    parser = InstructionParser()

    instructions = parser.parse("""
        Loop: DADDI R1, R1, -1
        BNEZ R1, Loop
    """)

    assert len(instructions) == 2
    assert parser.labels["LOOP"] == 0
    assert instructions[1].is_branch
    assert instructions[1].target == "LOOP"


def test_comments_and_empty_lines():

    parser = InstructionParser()

    instructions = parser.parse("""
        # This is a comment

        DADD R1, R2, R3 # Addition

        NOP
    """)

    assert len(instructions) == 2


def test_invalid_opcode():

    parser = InstructionParser()

    with pytest.raises(ValueError):
        parser.parse("INVALID R1, R2")


def test_invalid_register():

    parser = InstructionParser()

    with pytest.raises(ValueError):
        parser.parse("DADD R99, R2, R3")


def test_invalid_branch_target():

    parser = InstructionParser()

    with pytest.raises(ValueError):
        parser.parse("BNEZ R1, MissingLabel")


def test_invalid_operand_count():

    parser = InstructionParser()

    with pytest.raises(ValueError):
        parser.parse("ADD.D F0, F2")


def test_negative_offset():

    parser = InstructionParser()

    instruction = parser.parse(
        "LD R1, -8(R2)"
    )[0]

    assert instruction.offset == -8


def test_tutorial_2_exercise_1():

    parser = InstructionParser()

    instructions = parser.parse("""
        Loop: LD R1, 0(R2)
        DADDI R1, R1, 1
        SD R1, 0(R2)
        DADDI R2, R2, 4
        DSUB R4, R3, R2
        BNEZ R4, Loop
    """)

    assert len(instructions) == 6
    assert parser.labels["LOOP"] == 0
    assert instructions[0].is_load
    assert instructions[2].is_store
    assert instructions[5].is_branch


# =====================================
# PROJECT DESCRIPTION SYNTAX
# =====================================

SPEC_EXAMPLE = """ADDI R1, R0, #0
ADDI R2, R0, #32
LOOP:
L.D F0, 0(R1)
MUL.D F2, F0, F4
ADD.D F2, F2, F6
S.D F2, 0(R1)
ADDI R1, R1, #8
BNE R1, R2, LOOP
"""


def test_spec_example_parses():

    parser = InstructionParser()

    program = parser.parse(SPEC_EXAMPLE)

    assert len(program) == 8
    assert parser.labels == {"LOOP": 2}

    assert program[0].opcode == Opcode.ADDI
    assert program[0].immediate == 0
    assert program[1].immediate == 32
    assert program[6].immediate == 8


@pytest.mark.parametrize(
    "line, opcode, immediate",
    [
        ("ADDI R1, R0, #0", Opcode.ADDI, 0),
        ("ADDI R1,R1,#8", Opcode.ADDI, 8),
        ("ADDI R1, R1, # 8", Opcode.ADDI, 8),
        ("ADDI R1, R1, 8", Opcode.ADDI, 8),
        ("SUBI R1, R1, #8", Opcode.SUBI, 8),
        ("SUBI R1, R1, #-4", Opcode.SUBI, -4),
        ("ADDI R1, R1, #0x10", Opcode.ADDI, 16),
        ("DADDI R1, R1, #8", Opcode.DADDI, 8),
        ("addi r1, r0, #5", Opcode.ADDI, 5),
    ]
)
def test_immediate_forms(line, opcode, immediate):

    instruction = InstructionParser().parse(line)[0]

    assert instruction.opcode == opcode
    assert instruction.immediate == immediate


def test_hash_comments_still_work():

    program = InstructionParser().parse(
        "# loop counter setup\n"
        "ADDI R1, R0, #4   # four iterations\n"
        "ADDI R2, R0, 2 ; semicolon comment\n"
        "ADDI R3, R0, #1 // slash comment\n"
    )

    assert [i.immediate for i in program] == [4, 2, 1]


def test_spec_example_runs_on_both_architectures():

    from core.simulator import SimulationController

    for architecture in ("Tomasulo", "Regular Pipeline"):

        controller = SimulationController(
            architecture=architecture
        )

        controller.load_program(SPEC_EXAMPLE)

        state = controller.run()

        assert state["finished"]
        assert state["registers"]["integer"]["R1"] == 32
        assert state["registers"]["integer"]["R2"] == 32


def test_subi_executes():

    from core.simulator import SimulationController

    for architecture in ("Tomasulo", "Regular Pipeline"):

        controller = SimulationController(
            architecture=architecture
        )

        controller.load_program(
            "ADDI R1, R0, #10\nSUBI R2, R1, #3"
        )

        state = controller.run()

        assert state["registers"]["integer"]["R2"] == 7
