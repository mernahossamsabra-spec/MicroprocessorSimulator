
import pytest

from core.config import (
    PipelineConfig,
    CacheConfig,
    SimulatorConfig
)

from pipeline.pipeline import RegularPipeline


def create_pipeline(
    forwarding=True,
    miss_penalty=0
):

    return RegularPipeline(

        pipeline_config=PipelineConfig(
            forwarding_enabled=forwarding
        ),

        cache_config=CacheConfig(
            hit_latency=1,
            miss_penalty=miss_penalty
        ),

        simulator_config=SimulatorConfig(
            
        )
    )


# =====================================
# BASIC PIPELINE TESTS
# =====================================


def test_initial_state():

    pipeline = create_pipeline()

    assert pipeline.cycle == 0
    assert pipeline.pc == 0
    assert pipeline.entries == []
    assert pipeline.predictor.bits == "11"


def test_single_instruction():

    pipeline = create_pipeline()

    pipeline.load_program(
        "DADDI R1, R0, 5"
    )

    pipeline.run()

    assert pipeline.registers.read("R1") == 5
    assert pipeline.cycle == 5
    assert pipeline.is_finished()


def test_single_instruction_timing():

    pipeline = create_pipeline()

    pipeline.load_program(
        "DADDI R1, R0, 5"
    )

    pipeline.run()

    timing = pipeline.entries[0].timing

    assert timing == {
        1: "F",
        2: "D",
        3: "EX",
        4: "MEM",
        5: "WB"
    }


def test_independent_instructions():

    pipeline = create_pipeline()

    pipeline.load_program("""
        DADDI R1, R0, 5
        DADDI R2, R0, 10
        DADDI R3, R0, 15
    """)

    pipeline.run()

    assert pipeline.registers.read("R1") == 5
    assert pipeline.registers.read("R2") == 10
    assert pipeline.registers.read("R3") == 15

    assert pipeline.cycle == 7
    assert pipeline.stall_count == 0


# =====================================
# FORWARDING AND HAZARD TESTS
# =====================================


def test_integer_forwarding():

    pipeline = create_pipeline()

    pipeline.load_program("""
        DADDI R1, R0, 5
        DADD R2, R1, R1
    """)

    pipeline.run()

    assert pipeline.registers.read("R1") == 5
    assert pipeline.registers.read("R2") == 10

    assert pipeline.stall_count == 0
    assert pipeline.cycle == 6

    assert any(
        "forwarded" in event["message"]
        for event in pipeline.event_history
    )


def test_forwarding_disabled():

    pipeline = create_pipeline(
        forwarding=False
    )

    pipeline.load_program("""
        DADDI R1, R0, 5
        DADD R2, R1, R1
    """)

    pipeline.run()

    assert pipeline.registers.read("R2") == 10
    assert pipeline.stall_count > 0

    assert pipeline.cycle == 7


def test_load_use_hazard():

    pipeline = create_pipeline()

    pipeline.load_program("""
        LD R1, 0(R0)
        DADD R2, R1, R1
    """)

    pipeline.memory.write(0, 7)

    pipeline.run()

    assert pipeline.registers.read("R1") == 7
    assert pipeline.registers.read("R2") == 14

    second = pipeline.entries[1]

    assert second.timing[4] == "s"
    assert second.timing[5] == "EX"

    assert pipeline.cycle == 7


def test_waw_hazard():

    pipeline = create_pipeline()

    pipeline.load_program("""
        MUL.D F0, F2, F4
        ADD.D F0, F6, F8
    """)

    pipeline.registers.write("F2", 5)
    pipeline.registers.write("F4", 4)

    pipeline.registers.write("F6", 2)
    pipeline.registers.write("F8", 3)

    pipeline.run()

    # The younger ADD must determine final F0.
    assert pipeline.registers.read("F0") == 5.0

    assert any(
        "WAW" in event["message"]
        for event in pipeline.event_history
    )


def test_latest_register_producer():

    pipeline = create_pipeline()

    pipeline.load_program("""
        DADDI R1, R0, 5
        DADDI R1, R0, 9
        DADD R2, R1, R0
    """)

    pipeline.run()

    assert pipeline.registers.read("R1") == 9
    assert pipeline.registers.read("R2") == 9


# =====================================
# FLOATING-POINT TESTS
# =====================================


def test_floating_point_addition():

    pipeline = create_pipeline()

    pipeline.load_program(
        "ADD.D F0, F2, F4"
    )

    pipeline.registers.write("F2", 2.5)
    pipeline.registers.write("F4", 3.5)

    pipeline.run()

    assert pipeline.registers.read("F0") == 6.0

    timing = pipeline.entries[0].timing

    assert timing[3] == "A1"
    assert timing[4] == "A2"
    assert timing[5] == "A3"
    assert timing[6] == "A4"

    assert pipeline.cycle == 8


def test_floating_point_multiplication():

    pipeline = create_pipeline()

    pipeline.load_program(
        "MUL.D F0, F2, F4"
    )

    pipeline.registers.write("F2", 4.0)
    pipeline.registers.write("F4", 5.0)

    pipeline.run()

    assert pipeline.registers.read("F0") == 20.0

    timing = pipeline.entries[0].timing

    assert timing[3] == "M1"
    assert timing[9] == "M7"

    assert pipeline.cycle == 11


def test_floating_point_division():

    pipeline = create_pipeline()

    pipeline.load_program(
        "DIV.D F0, F2, F4"
    )

    pipeline.registers.write("F2", 20.0)
    pipeline.registers.write("F4", 4.0)

    pipeline.run()

    assert pipeline.registers.read("F0") == 5.0
    assert pipeline.cycle == 16


def test_pipelined_multiplication():

    pipeline = create_pipeline()

    pipeline.load_program("""
        MUL.D F0, F2, F4
        MUL.D F6, F8, F10
    """)

    pipeline.registers.write("F2", 2)
    pipeline.registers.write("F4", 3)

    pipeline.registers.write("F8", 4)
    pipeline.registers.write("F10", 5)

    pipeline.run()

    first = pipeline.entries[0].timing
    second = pipeline.entries[1].timing

    assert first[4] == "M2"
    assert second[4] == "M1"

    assert pipeline.registers.read("F0") == 6.0
    assert pipeline.registers.read("F6") == 20.0

    assert pipeline.cycle == 12


def test_pipelined_division():

    pipeline = create_pipeline()

    pipeline.load_program("""
        DIV.D F0, F2, F4
        DIV.D F6, F8, F10
    """)

    pipeline.registers.write("F2", 20)
    pipeline.registers.write("F4", 4)

    pipeline.registers.write("F8", 30)
    pipeline.registers.write("F10", 5)

    pipeline.run()

    first = pipeline.entries[0].timing
    second = pipeline.entries[1].timing

    assert first[4] == "D2"
    assert second[4] == "D1"

    assert pipeline.registers.read("F0") == 5.0
    assert pipeline.registers.read("F6") == 6.0

    assert pipeline.cycle == 17


def test_floating_point_dependency():

    pipeline = create_pipeline()

    pipeline.load_program("""
        MUL.D F0, F2, F4
        ADD.D F6, F0, F8
    """)

    pipeline.registers.write("F2", 2)
    pipeline.registers.write("F4", 3)
    pipeline.registers.write("F8", 4)

    pipeline.run()

    assert pipeline.registers.read("F0") == 6.0
    assert pipeline.registers.read("F6") == 10.0

    second = pipeline.entries[1].timing

    assert second[9] == "s"
    assert second[10] == "A1"


# =====================================
# STRUCTURAL HAZARD TESTS
# =====================================


def test_simultaneous_write_back():

    pipeline = create_pipeline()

    pipeline.load_program("""
        MUL.D F0, F4, F6
        NOP
        NOP
        ADD.D F2, F4, F6
    """)

    pipeline.registers.write("F4", 3)
    pipeline.registers.write("F6", 2)

    pipeline.run()

    assert pipeline.registers.read("F0") == 6.0
    assert pipeline.registers.read("F2") == 5.0

    assert any(
        "write-back port busy" in event["message"]
        for event in pipeline.event_history
    )

    assert pipeline.entries[0].timing[11] == "WB"
    assert pipeline.entries[3].timing[11] == "s"
    assert pipeline.entries[3].timing[12] == "WB"


# =====================================
# MEMORY AND CACHE TESTS
# =====================================


def test_load_and_store():

    pipeline = create_pipeline()

    pipeline.load_program("""
        DADDI R1, R0, 42
        SD R1, 8(R0)
        LD R2, 8(R0)
    """)

    pipeline.run()

    assert pipeline.memory.read(8) == 42
    assert pipeline.registers.read("R2") == 42


def test_floating_point_load_store():

    pipeline = create_pipeline()

    pipeline.load_program("""
        S.D F2, 16(R0)
        L.D F4, 16(R0)
    """)

    pipeline.registers.write("F2", 7.25)

    pipeline.run()

    assert pipeline.memory.read(16) == 7.25
    assert pipeline.registers.read("F4") == 7.25


def test_cache_miss_pipeline_latency():

    pipeline = create_pipeline(
        miss_penalty=10
    )

    pipeline.load_program(
        "LD R1, 0(R0)"
    )

    pipeline.memory.write(0, 8)

    pipeline.run()

    timing = pipeline.entries[0].timing

    memory_cycles = sum(
        stage == "MEM"
        for stage in timing.values()
    )

    assert memory_cycles == 11

    assert pipeline.cycle == 15
    assert pipeline.registers.read("R1") == 8
    assert pipeline.cache.misses == 1


def test_cache_hit_pipeline_latency():

    pipeline = create_pipeline(
        miss_penalty=10
    )

    pipeline.load_program("""
        LD R1, 0(R0)
        LD R2, 4(R0)
    """)

    pipeline.run()

    assert pipeline.cache.misses == 1
    assert pipeline.cache.hits == 1

    first = pipeline.entries[0].timing
    second = pipeline.entries[1].timing

    assert sum(
        stage == "MEM"
        for stage in first.values()
    ) == 11

    assert sum(
        stage == "MEM"
        for stage in second.values()
    ) == 1


# =====================================
# BRANCH PREDICTION TESTS
# =====================================


def test_loop_execution():

    pipeline = create_pipeline()

    pipeline.load_program("""
        LOOP: DADDI R1, R1, -1
        BNEZ R1, LOOP
    """)

    pipeline.registers.write("R1", 3)

    pipeline.run()

    assert pipeline.registers.read("R1") == 0

    assert pipeline.predictor.total_predictions == 3
    assert pipeline.predictor.correct_predictions == 2
    assert pipeline.predictor.incorrect_predictions == 1

    assert pipeline.predictor.bits == "10"
    assert pipeline.flush_count == 1


def test_branch_misprediction_flush():

    pipeline = create_pipeline()

    pipeline.load_program("""
        LOOP: DADDI R1, R1, -1
        BNEZ R1, LOOP
        DADDI R2, R0, 7
    """)

    pipeline.registers.write("R1", 1)

    pipeline.run()

    assert pipeline.registers.read("R1") == 0
    assert pipeline.registers.read("R2") == 7

    assert pipeline.flush_count == 1

    assert any(
        entry.stage == "FLUSHED"
        for entry in pipeline.entries
    )


# =====================================
# TUTORIAL 2 VALIDATION
# =====================================


def test_tutorial_2_exercise_1():

    pipeline = create_pipeline()

    pipeline.load_program("""
        LOOP: LD R1, 0(R2)
        DADDI R1, R1, 1
        SD R1, 0(R2)
        DADDI R2, R2, 8
        DSUB R4, R3, R2
        BNEZ R4, LOOP
    """)

    pipeline.registers.write("R2", 0)
    pipeline.registers.write("R3", 792)

    # Each element is an 8-byte double, so the
    # array stride is 8 bytes (99 elements).
    original_memory = {
        address: pipeline.memory.read(address)
        for address in range(0, 792, 8)
    }

    pipeline.run()

    assert pipeline.registers.read("R2") == 792
    assert pipeline.registers.read("R4") == 0

    # Every accessed memory value increases by one.
    for address in range(0, 792, 8):

        assert (
            pipeline.memory.read(address)
            == original_memory[address] + 1
        )

    assert (
        pipeline.predictor.total_predictions
        == 99
    )

    assert pipeline.predictor.correct_predictions == 98
    assert pipeline.predictor.incorrect_predictions == 1


# =====================================
# SIMULATION CONTROL TESTS
# =====================================


def test_step_by_step():

    pipeline = create_pipeline()

    pipeline.load_program(
        "DADDI R1, R0, 5"
    )

    state = pipeline.step()

    assert state["cycle"] == 1
    assert pipeline.registers.read("R1") == 0

    pipeline.step()
    pipeline.step()
    pipeline.step()

    assert pipeline.registers.read("R1") == 0

    pipeline.step()

    assert pipeline.registers.read("R1") == 5
    assert pipeline.is_finished()


def test_pipeline_reset():

    pipeline = create_pipeline()

    pipeline.load_program(
        "DADDI R1, R0, 100"
    )

    pipeline.run()

    assert pipeline.registers.read("R1") == 100

    pipeline.reset()

    assert pipeline.cycle == 0
    assert pipeline.pc == 0

    assert pipeline.registers.read("R1") == 0

    assert pipeline.entries == []
    assert pipeline.predictor.bits == "11"

    assert not any(
        line.valid
        for line in pipeline.cache.lines
    )


def test_infinite_loop_protection():

    pipeline = create_pipeline()

    pipeline.load_program("""
        LOOP: NOP
        BEQZ R0, LOOP
    """)

    with pytest.raises(RuntimeError):

        pipeline.run(max_cycles=30)
