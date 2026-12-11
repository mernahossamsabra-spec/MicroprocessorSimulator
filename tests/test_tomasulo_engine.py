
import pytest

from core.config import (
    TomasuloConfig,
    CacheConfig,
    SimulatorConfig
)

from tomasulo.tomasulo import Tomasulo


def create_tomasulo(miss_penalty=0, **settings):

    return Tomasulo(

        tomasulo_config=TomasuloConfig(
            **settings
        ),

        cache_config=CacheConfig(
            hit_latency=1,
            miss_penalty=miss_penalty
        ),

        simulator_config=SimulatorConfig(
            
        )
    )


# =====================================
# BASIC EXECUTION
# =====================================


def test_initial_state():

    simulator = create_tomasulo()

    assert simulator.cycle == 0
    assert simulator.pc == 0

    assert simulator.entries == []

    assert simulator.predictor.bits == "11"


def test_integer_instruction():

    simulator = create_tomasulo()

    simulator.load_program(
        "DADDI R1, R0, 5"
    )

    simulator.run()

    assert simulator.registers.read("R1") == 5

    assert simulator.entries[0].station == "I1"

    assert simulator.cycle == 3

    assert simulator.is_finished()


def test_integer_dependency():

    simulator = create_tomasulo()

    simulator.load_program("""
        DADDI R1, R0, 5
        DADD R2, R1, R1
    """)

    simulator.run()

    assert simulator.registers.read("R1") == 5

    assert simulator.registers.read("R2") == 10

    first, second = simulator.entries

    assert first.write_result == 3

    assert second.execution_start == 4

    assert second.write_result == 5


# =====================================
# FLOATING POINT AND OUT-OF-ORDER
# =====================================


def test_floating_point_arithmetic():

    simulator = create_tomasulo()

    simulator.load_program("""
        ADD.D F0, F2, F4
        SUB.D F6, F2, F4
        MUL.D F8, F2, F4
        DIV.D F10, F2, F4
    """)

    simulator.registers.write("F2", 12)
    simulator.registers.write("F4", 4)

    simulator.run()

    assert simulator.registers.read("F0") == 16

    assert simulator.registers.read("F6") == 8

    assert simulator.registers.read("F8") == 48

    assert simulator.registers.read("F10") == 3


def test_out_of_order_execution():

    simulator = create_tomasulo()

    simulator.load_program("""
        MUL.D F0, F2, F4
        ADD.D F6, F0, F8
        ADD.D F10, F12, F14
    """)

    simulator.registers.write("F2", 5)
    simulator.registers.write("F4", 4)

    simulator.registers.write("F8", 3)

    simulator.registers.write("F12", 2)
    simulator.registers.write("F14", 6)

    simulator.run()

    first, second, third = simulator.entries

    assert first.issue_cycle < second.issue_cycle
    assert second.issue_cycle < third.issue_cycle

    assert (
        third.execution_start
        < second.execution_start
    )

    assert (
        third.write_result
        < second.write_result
    )

    assert simulator.registers.read("F0") == 20

    assert simulator.registers.read("F6") == 23

    assert simulator.registers.read("F10") == 8


def test_waw_register_renaming():

    simulator = create_tomasulo()

    simulator.load_program("""
        MUL.D F0, F2, F4
        ADD.D F0, F6, F8
    """)

    simulator.registers.write("F2", 5)
    simulator.registers.write("F4", 4)

    simulator.registers.write("F6", 2)
    simulator.registers.write("F8", 3)

    simulator.run()

    first, second = simulator.entries

    assert (
        second.write_result
        < first.write_result
    )

    # Older MUL must not overwrite
    # the newer ADD result.

    assert simulator.registers.read("F0") == 5


def test_war_hazard_prevention():

    simulator = create_tomasulo()

    simulator.load_program("""
        MUL.D F0, F2, F4
        ADD.D F2, F6, F8
    """)

    simulator.registers.write("F2", 5)
    simulator.registers.write("F4", 4)

    simulator.registers.write("F6", 2)
    simulator.registers.write("F8", 6)

    simulator.run()

    assert simulator.registers.read("F0") == 20

    assert simulator.registers.read("F2") == 8


def test_reservation_station_reuse():

    simulator = create_tomasulo(
        add_stations=1
    )

    simulator.load_program("""
        ADD.D F0, F2, F4
        ADD.D F6, F0, F8
        ADD.D F10, F6, F8
    """)

    simulator.registers.write("F2", 5)
    simulator.registers.write("F4", 3)
    simulator.registers.write("F8", 2)

    simulator.run()

    assert simulator.registers.read("F0") == 8

    assert simulator.registers.read("F6") == 10

    assert simulator.registers.read("F10") == 12

    assert all(
        entry.station == "A1"
        for entry in simulator.entries
    )

    station = simulator.station_bank.get_station(
        "A1"
    )

    assert not station.busy

    # Dirty fields are preserved.
    assert station.op == "ADD.D"
    assert station.Vj == 10
    assert station.Vk == 2


# =====================================
# CDB ARBITRATION
# =====================================


def test_cdb_structural_hazard():

    simulator = create_tomasulo(
        add_latency=2,
        multiply_latency=3
    )

    simulator.load_program("""
        MUL.D F0, F2, F4
        ADD.D F6, F8, F10
    """)

    simulator.registers.write("F2", 5)
    simulator.registers.write("F4", 4)

    simulator.registers.write("F8", 2)
    simulator.registers.write("F10", 3)

    simulator.run()

    first, second = simulator.entries

    assert (
        first.execution_end
        == second.execution_end
    )

    assert (
        second.write_result
        == first.write_result + 1
    )

    assert any(
        "CDB busy" in event["message"]
        for event in simulator.event_history
    )


# =====================================
# MEMORY OPERATIONS
# =====================================


def test_load_instruction():

    simulator = create_tomasulo()

    simulator.load_program(
        "LD R1, 20(R0)"
    )

    simulator.memory.write(20, 8)

    simulator.run()

    assert simulator.registers.read("R1") == 8

    entry = simulator.entries[0]

    assert entry.station == "L1"

    assert entry.address_start == 2
    assert entry.address_end == 2

    # Issued straight into the load buffer.
    assert entry.buffer_cycle == 1

    assert entry.execution_start == 3
    assert entry.execution_end == 3

    assert entry.write_result == 4


def test_store_instruction():

    simulator = create_tomasulo()

    simulator.load_program(
        "SD R1, 20(R0)"
    )

    simulator.registers.write("R1", 50)

    simulator.run()

    assert simulator.memory.read(20) == 50

    entry = simulator.entries[0]

    assert entry.station == "S1"

    # A store does not publish on CDB.
    assert entry.write_result is None

    assert simulator.completed_instructions == 1


def test_load_dependency():

    simulator = create_tomasulo()

    simulator.load_program("""
        LD R1, 0(R0)
        DADD R2, R1, R1
    """)

    simulator.memory.write(0, 7)

    simulator.run()

    assert simulator.registers.read("R1") == 7

    assert simulator.registers.read("R2") == 14


def test_store_waits_for_value():

    simulator = create_tomasulo()

    simulator.load_program("""
        MUL.D F0, F2, F4
        S.D F0, 32(R0)
    """)

    simulator.registers.write("F2", 5)
    simulator.registers.write("F4", 4)

    simulator.run()

    first, second = simulator.entries

    assert simulator.memory.read(32) == 20

    assert (
        second.execution_start
        > first.write_result
    )


def test_address_waits_for_base():

    simulator = create_tomasulo()

    simulator.load_program("""
        DADDI R1, R0, 100
        LD R2, 8(R1)
    """)

    simulator.memory.write(108, 9)

    simulator.run()

    assert simulator.registers.read("R2") == 9

    first, second = simulator.entries

    assert (
        second.address_start
        > first.write_result
    )


def test_load_store_address_conflict():

    simulator = create_tomasulo(
        miss_penalty=5
    )

    simulator.load_program("""
        SD R1, 100(R0)
        LD R2, 100(R0)
    """)

    simulator.registers.write("R1", 75)

    simulator.run()

    store, load = simulator.entries

    assert simulator.memory.read(100) == 75

    assert simulator.registers.read("R2") == 75

    # The load issues at once but may not read
    # memory until the older store has finished.
    assert load.issue_cycle == 2
    assert (
        load.execution_start
        > store.execution_end
    )

    assert any(
        "Address conflict" in event["message"]
        for event in simulator.event_history
    )


def test_store_load_address_conflict():

    simulator = create_tomasulo(
        miss_penalty=5
    )

    simulator.load_program("""
        LD R1, 100(R0)
        SD R2, 100(R0)
    """)

    simulator.memory.write(100, 7)

    simulator.registers.write("R2", 90)

    simulator.run()

    load, store = simulator.entries

    assert simulator.registers.read("R1") == 7

    assert simulator.memory.read(100) == 90

    assert store.issue_cycle == 2
    assert (
        store.execution_start
        > load.execution_end
    )

    assert any(
        "Address conflict" in event["message"]
        for event in simulator.event_history
    )


def test_store_store_address_conflict():

    simulator = create_tomasulo(
        miss_penalty=5
    )

    simulator.load_program("""
        SD R1, 100(R0)
        SD R2, 100(R0)
    """)

    simulator.registers.write("R1", 25)
    simulator.registers.write("R2", 50)

    simulator.run()

    first, second = simulator.entries

    assert simulator.memory.read(100) == 50

    assert second.issue_cycle == 2
    assert (
        second.execution_start
        > first.execution_end
    )

    assert any(
        "Address conflict" in event["message"]
        for event in simulator.event_history
    )


# =====================================
# PARALLEL MEMORY AND CACHE
# =====================================


def test_parallel_memory_operations():

    simulator = create_tomasulo(
        miss_penalty=10
    )

    simulator.load_program("""
        LD R1, 0(R0)
        LD R2, 32(R0)
    """)

    simulator.memory.write(0, 5)

    simulator.memory.write(32, 8)

    simulator.run()

    first, second = simulator.entries

    # Second load starts before
    # the first memory operation ends.

    assert (
        second.execution_start
        < first.execution_end
    )

    assert simulator.registers.read("R1") == 5

    assert simulator.registers.read("R2") == 8


def test_same_cache_block_overlaps():

    simulator = create_tomasulo(
        miss_penalty=10
    )

    simulator.load_program("""
        LD R1, 0(R0)
        LD R2, 4(R0)
    """)

    simulator.run()

    first, second = simulator.entries

    # Two memory operations run together; the spec says
    # to assume they touch different blocks.
    assert (
        second.execution_start
        <= first.execution_end
    )


def test_cache_miss_latency():

    simulator = create_tomasulo(
        miss_penalty=10
    )

    simulator.load_program(
        "LD R1, 0(R0)"
    )

    simulator.run()

    entry = simulator.entries[0]

    memory_cycles = (
        entry.execution_end
        - entry.execution_start
        + 1
    )

    assert memory_cycles == 11

    assert simulator.cache.misses == 1


# =====================================
# BRANCH PREDICTION
# =====================================


def test_branch_uses_integer_station():

    simulator = create_tomasulo()

    simulator.load_program("""
        LOOP: DADDI R1, R1, -1
        BNEZ R1, LOOP
    """)

    simulator.registers.write("R1", 1)

    simulator.run()

    branch = simulator.entries[1]

    assert branch.station.startswith("I")

    assert branch.actual_taken is False

    assert simulator.registers.read("R1") == 0


def test_loop_execution():

    simulator = create_tomasulo()

    simulator.load_program("""
        LOOP: DADDI R1, R1, -1
        BNEZ R1, LOOP
    """)

    simulator.registers.write("R1", 3)

    simulator.run()

    assert simulator.registers.read("R1") == 0

    assert simulator.predictor.total_predictions == 3

    assert simulator.predictor.correct_predictions == 2

    assert simulator.predictor.incorrect_predictions == 1

    assert simulator.predictor.bits == "10"

    assert simulator.flush_count == 1

    assert simulator.completed_instructions == 6


def test_wrong_path_does_not_modify_memory():

    simulator = create_tomasulo()

    simulator.load_program("""
        DADDI R1, R0, 1
        BNEZ R1, TARGET
        SD R2, 0(R0)
        TARGET: DADDI R3, R0, 9
    """)

    simulator.registers.write("R2", 99)

    simulator.memory.write(0, 7)

    # Force an initially incorrect prediction.
    simulator.predictor.counter = 0

    simulator.run()

    assert simulator.memory.read(0) == 7

    assert simulator.registers.read("R3") == 9

    assert simulator.flush_count == 1


# =====================================
# TUTORIAL 2 VALIDATION
# =====================================


def test_tutorial_2_exercise_1():

    simulator = create_tomasulo()

    simulator.load_program("""
        LOOP: LD R1, 0(R2)
        DADDI R1, R1, 1
        SD R1, 0(R2)
        DADDI R2, R2, 8
        DSUB R4, R3, R2
        BNEZ R4, LOOP
    """)

    simulator.registers.write("R2", 0)

    simulator.registers.write("R3", 792)

    # Each element is an 8-byte double, so the
    # array stride is 8 bytes (99 elements).
    original_memory = {
        address: simulator.memory.read(address)
        for address in range(0, 792, 8)
    }

    simulator.run()

    assert simulator.registers.read("R2") == 792

    assert simulator.registers.read("R4") == 0

    for address in range(0, 792, 8):

        assert (
            simulator.memory.read(address)
            == original_memory[address] + 1
        )

    assert simulator.predictor.total_predictions == 99

    assert simulator.completed_instructions == 594


# =====================================
# SIMULATION CONTROL
# =====================================


def test_cycle_by_cycle():

    simulator = create_tomasulo()

    simulator.load_program(
        "DADDI R1, R0, 5"
    )

    simulator.step()

    assert simulator.cycle == 1

    assert simulator.registers.read("R1") == 0

    simulator.step()

    assert simulator.cycle == 2

    assert simulator.registers.read("R1") == 0

    simulator.step()

    assert simulator.cycle == 3

    assert simulator.registers.read("R1") == 5

    assert simulator.is_finished()


def test_reset():

    simulator = create_tomasulo()

    simulator.load_program(
        "DADDI R1, R0, 50"
    )

    simulator.run()

    simulator.reset()

    assert simulator.cycle == 0

    assert simulator.pc == 0

    assert simulator.entries == []

    assert simulator.registers.read("R1") == 0

    assert simulator.predictor.bits == "11"

    assert not (
        simulator.station_bank.get_busy_stations()
    )

    assert not simulator.cache.pending_requests

    assert not simulator.cdb.pending


def test_infinite_loop_protection():

    simulator = create_tomasulo()

    simulator.load_program("""
        LOOP: NOP
        BEQZ R0, LOOP
    """)

    with pytest.raises(RuntimeError):

        simulator.run(max_cycles=30)


def test_gui_state():

    simulator = create_tomasulo()

    simulator.load_program(
        "DADDI R1, R0, 5"
    )

    state = simulator.step()

    assert state["architecture"] == "Tomasulo"

    assert state["cycle"] == 1

    assert "reservation_stations" in state
    assert "load_buffers" in state
    assert "store_buffers" in state
    assert "register_status" in state
    assert "common_data_bus" in state
    assert "address_unit" in state
    assert "cache" in state
    assert "memory" in state


# =====================================
# BRANCH PREDICTION AND FLUSHING
# =====================================


def test_predicted_path_issues_but_waits():

    simulator = create_tomasulo()

    simulator.load_program("""
        DADDI R1, R0, 1
        BNEZ R1, TARGET
        DADDI R4, R0, 4
        TARGET: DADDI R3, R0, 9
    """)

    # Predicted taken (11): TARGET issues right after
    # the branch, before the branch has resolved.
    simulator.run()

    entries = simulator.entries

    branch = entries[1]
    target = entries[2]

    assert target.instruction.raw == "DADDI R3, R0, 9"

    assert target.issue_cycle == branch.issue_cycle + 1

    # It may not execute before the branch resolves.
    assert target.execution_start > branch.execution_end

    assert target.status == "DONE"
    assert simulator.flush_count == 0
    assert simulator.registers.read("R3") == 9
    assert simulator.registers.read("R4") == 0


def test_misprediction_flushes_issued_instructions():

    simulator = create_tomasulo()

    simulator.load_program("""
        DADDI R1, R0, 0
        BNEZ R1, SKIP
        DADDI R4, R0, 4
        SKIP: DADDI R3, R0, 9
    """)

    # Predicted taken, actually not taken.
    simulator.run()

    statuses = [
        (entry.instruction.raw, entry.status)
        for entry in simulator.entries
    ]

    # The wrongly issued SKIP instruction is flushed,
    # then the correct path (R4, then SKIP) runs.
    assert statuses == [
        ("DADDI R1, R0, 0", "DONE"),
        ("BNEZ R1, SKIP", "DONE"),
        ("DADDI R3, R0, 9", "FLUSHED"),
        ("DADDI R4, R0, 4", "DONE"),
        ("DADDI R3, R0, 9", "DONE"),
    ]

    flushed = simulator.entries[2]

    assert flushed.execution_start is None
    assert "FL" in flushed.timing.values()

    assert simulator.flush_count == 1
    assert simulator.flushed_instructions == 1
    assert simulator.completed_instructions == 4

    assert simulator.registers.read("R4") == 4
    assert simulator.registers.read("R3") == 9

    # Every station is free and no tag is left over.
    assert not simulator.station_bank.get_busy_stations()
    assert all(
        tag is None
        for tag in simulator.registers.tags.values()
    )


def test_flush_restores_pending_register_tag():

    simulator = create_tomasulo()

    simulator.load_program("""
        DADDI R1, R0, 0
        DIV.D F2, F4, F6
        BNEZ R1, SKIP
        ADD.D F8, F2, F0
        SKIP: ADD.D F2, F10, F10
    """)

    simulator.registers.write("F4", 9.0)
    simulator.registers.write("F6", 3.0)
    simulator.registers.write("F10", 1.0)

    simulator.run()

    # ADD.D F8 must read the DIV.D result, so the
    # flush must hand F2 back to the DIV station.
    assert simulator.registers.read("F8") == 3.0
    assert simulator.registers.read("F2") == 2.0
    assert simulator.flush_count == 1


def test_flush_keeps_value_written_during_speculation():

    simulator = create_tomasulo(miss_penalty=10)

    # LD misses in the cache, so the branch resolves
    # long after ADD.D F2 has broadcast its result.
    simulator.load_program("""
        LD R1, 0(R0)
        ADD.D F2, F4, F6
        BEQZ R1, SKIP
        ADD.D F8, F2, F0
        SKIP: SUB.D F2, F10, F10
    """)

    simulator.registers.write("F4", 1.5)
    simulator.registers.write("F6", 2.5)

    simulator.run()

    add = simulator.entries[1]
    branch = simulator.entries[2]

    assert add.write_result < branch.execution_end

    # R1 = 4 (memory holds 4.0), so BEQZ is not taken.
    assert simulator.registers.read("R1") == 4
    assert simulator.flush_count == 1

    assert simulator.registers.read("F8") == 4.0
    assert simulator.registers.read("F2") == 0.0


def test_spec_loop_flushes_final_wrong_path():

    simulator = create_tomasulo()

    simulator.load_program("""
        ADDI R1, R0, #0
        ADDI R2, R0, #32
        LOOP:
        L.D F0, 0(R1)
        MUL.D F2, F0, F4
        ADD.D F2, F2, F6
        S.D F2, 0(R1)
        ADDI R1, R1, #8
        BNE R1, R2, LOOP
    """)

    simulator.registers.write("F4", 2.0)
    simulator.registers.write("F6", 1.0)

    simulator.run()

    flushed = [
        entry
        for entry in simulator.entries
        if entry.status == "FLUSHED"
    ]

    # The loop body issued after the last BNE is
    # flushed and never executes or touches memory.
    assert flushed
    assert flushed[0].instruction.raw == "L.D F0, 0(R1)"

    assert all(
        entry.execution_start is None
        for entry in flushed
    )

    assert [
        simulator.memory.read(address)
        for address in (0, 8, 16, 24, 32)
    ] == [9.0, 5.0, 7.0, 13.0, 5.0]

    assert simulator.predictor.bits == "10"



# =====================================
# MEMORY INSTRUCTIONS DO NOT BLOCK ISSUE
# =====================================


def test_memory_instruction_does_not_block_issue():

    simulator = create_tomasulo(miss_penalty=10)

    simulator.load_program("""
        L.D F0, 0(R0)
        ADD.D F2, F4, F6
        SUB.D F8, F4, F6
    """)

    simulator.run()

    load, add, sub = simulator.entries

    assert [load.issue_cycle, add.issue_cycle, sub.issue_cycle] == [1, 2, 3]


def test_address_clash_only_stalls_the_clashing_load():

    simulator = create_tomasulo(miss_penalty=10)

    simulator.load_program("""
        ADD.D F2, F4, F6
        S.D F2, 16(R0)
        L.D F8, 16(R0)
        ADD.D F10, F12, F14
    """)

    simulator.registers.write("F4", 1.0)
    simulator.registers.write("F6", 3.0)

    simulator.run()

    add, store, load, independent = simulator.entries

    # Everything issues on consecutive cycles.
    assert [e.issue_cycle for e in simulator.entries] == [1, 2, 3, 4]

    # The independent ADD.D is not held up.
    assert independent.write_result < store.execution_end

    # The load reads memory only after the store.
    assert load.execution_start > store.execution_end

    assert simulator.registers.read("F8") == 4.0
    assert simulator.memory.read(16) == 4.0


def test_load_to_different_address_passes_store():

    simulator = create_tomasulo(miss_penalty=10)

    simulator.load_program("""
        ADD.D F2, F4, F6
        S.D F2, 16(R0)
        L.D F8, 40(R0)
    """)

    simulator.run()

    add, store, load = simulator.entries

    # The store waits for F2, the load does not wait.
    assert load.execution_start < store.execution_start

    assert simulator.registers.read("F8") == 10.0


def test_full_load_buffers_stall_issue():

    simulator = create_tomasulo(
        miss_penalty=10,
        load_buffers=1
    )

    simulator.load_program("""
        L.D F0, 0(R0)
        L.D F2, 32(R0)
    """)

    simulator.run()

    first, second = simulator.entries

    # The buffer freed by write-back is reused next cycle.
    assert second.issue_cycle == first.write_result + 1

    assert any(
        "L1 freed this cycle, reusable next cycle"
        in event["message"]
        for event in simulator.event_history
    )

    assert any(
        "No free load buffer" in event["message"]
        for event in simulator.event_history
    )


# =====================================
# EVERY READY STATION EXECUTES
# =====================================


def test_independent_stations_execute_in_parallel():

    simulator = create_tomasulo()

    simulator.load_program("""
        ADD.D F0, F2, F4
        SUB.D F6, F2, F4
        MUL.D F8, F2, F4
        MUL.D F10, F2, F4
    """)

    simulator.registers.write("F2", 6.0)
    simulator.registers.write("F4", 2.0)

    simulator.run()

    add, sub, mul1, mul2 = simulator.entries

    # SUB.D starts the cycle after it issues, while
    # ADD.D is still executing in another station.
    assert sub.execution_start == sub.issue_cycle + 1
    assert sub.execution_start <= add.execution_end

    # Both MUL.D run at the same time in M1 and M2.
    assert mul2.execution_start == mul2.issue_cycle + 1
    assert mul2.execution_start <= mul1.execution_end

    assert not any(
        "functional unit busy" in event["message"]
        for event in simulator.event_history
    )

    assert simulator.registers.read("F0") == 8.0
    assert simulator.registers.read("F6") == 4.0
    assert simulator.registers.read("F8") == 12.0
    assert simulator.registers.read("F10") == 12.0

