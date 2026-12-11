
import pytest

from core.config import (
    PipelineConfig,
    TomasuloConfig,
    CacheConfig,
    SimulatorConfig
)

from core.simulator import (
    Architecture,
    SimulationController
)

from pipeline.pipeline import RegularPipeline
from tomasulo.tomasulo import Tomasulo


def create_controller(
    architecture=Architecture.PIPELINE
):

    return SimulationController(

        architecture=architecture,

        cache_config=CacheConfig(
            hit_latency=1,
            miss_penalty=0
        ),

        simulator_config=SimulatorConfig(
            
        )
    )


# =====================================
# INITIALIZATION
# =====================================


def test_controller_initialization():

    controller = create_controller()

    assert controller.engine is None

    assert controller.loaded is False

    assert controller.cycle == 0

    assert (
        controller.architecture
        == Architecture.PIPELINE
    )

    assert not controller.can_go_next


def test_load_pipeline_program():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    assert isinstance(
        controller.engine,
        RegularPipeline
    )

    assert controller.loaded

    assert controller.cycle == 0


def test_load_tomasulo_program():

    controller = create_controller(
        Architecture.TOMASULO
    )

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    assert isinstance(
        controller.engine,
        Tomasulo
    )


def test_initial_register_values():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R2, 5",

        initial_registers={
            "R2": 10,
            "F2": 3.5
        }
    )

    assert controller.engine.registers.read(
        "R2"
    ) == 10

    assert controller.engine.registers.read(
        "F2"
    ) == 3.5


def test_initial_memory_values():

    controller = create_controller()

    controller.load_program(
        "LD R1, 100(R0)",

        initial_memory={
            100: 75
        }
    )

    assert controller.engine.memory.read(
        100
    ) == 75

    controller.run()

    assert controller.engine.registers.read(
        "R1"
    ) == 75


# =====================================
# ARCHITECTURE SWITCHING
# =====================================


def test_switch_architecture():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    old_engine = controller.engine

    controller.select_architecture(
        Architecture.TOMASULO
    )

    assert isinstance(
        controller.engine,
        Tomasulo
    )

    assert controller.engine is not old_engine

    assert controller.cycle == 0

    assert len(controller.history) == 1


def test_switch_preserves_initial_values():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R2, 5",

        initial_registers={
            "R2": 10
        },

        initial_memory={
            100: 50
        }
    )

    controller.run()

    controller.select_architecture(
        Architecture.TOMASULO
    )

    assert controller.cycle == 0

    assert controller.engine.registers.read(
        "R2"
    ) == 10

    assert controller.engine.memory.read(
        100
    ) == 50

    # Previous execution results
    # must not carry into the new engine.

    assert controller.engine.registers.read(
        "R1"
    ) == 0


def test_only_selected_engine_executes():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    previous_engine = controller.engine

    controller.select_architecture(
        Architecture.TOMASULO
    )

    controller.run()

    assert previous_engine.cycle == 0

    assert controller.engine.cycle == 3


# =====================================
# STEP AND HISTORY
# =====================================


def test_next_cycle():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.step()

    assert controller.cycle == 1

    assert len(controller.history) == 2

    assert controller.can_go_previous


def test_previous_cycle():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.step()
    controller.step()
    controller.step()

    controller.previous_cycle()

    assert controller.cycle == 2

    assert controller.history_index == 2


def test_restore_register_state():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.run()

    assert controller.engine.registers.read(
        "R1"
    ) == 5

    controller.previous_cycle()

    assert controller.cycle == 4

    assert controller.engine.registers.read(
        "R1"
    ) == 0

    controller.step()

    assert controller.engine.registers.read(
        "R1"
    ) == 5


def test_restore_memory_state():

    controller = create_controller()

    controller.load_program(
        "SD R1, 100(R0)",

        initial_registers={
            "R1": 99
        },

        initial_memory={
            100: 5
        }
    )

    controller.run()

    assert controller.engine.memory.read(
        100
    ) == 99

    controller.go_to_cycle(0)

    assert controller.engine.memory.read(
        100
    ) == 5


def test_restore_cache_state():

    controller = create_controller()

    controller.load_program(
        "LD R1, 0(R0)"
    )

    controller.run()

    assert controller.engine.cache.misses == 1

    controller.go_to_cycle(0)

    assert controller.engine.cache.misses == 0

    assert not any(
        line.valid
        for line in controller.engine.cache.lines
    )


def test_restore_tomasulo_station():

    controller = create_controller(
        Architecture.TOMASULO
    )

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.run()

    assert controller.cycle == 3

    controller.previous_cycle()

    assert controller.cycle == 2

    station = (
        controller.engine.station_bank
        .get_station("I1")
    )

    assert station.busy

    assert station.completed

    assert len(
        controller.engine.cdb.pending
    ) == 1

    controller.step()

    assert controller.engine.registers.read(
        "R1"
    ) == 5


def test_previous_at_cycle_zero():

    controller = create_controller()

    controller.load_program(
        "NOP"
    )

    controller.previous_cycle()

    assert controller.cycle == 0

    assert not controller.can_go_previous


def test_go_to_saved_cycle():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.run()

    controller.go_to_cycle(2)

    assert controller.cycle == 2

    controller.go_to_cycle(5)

    assert controller.cycle == 5

    assert controller.is_finished()


def test_replay_preserves_history():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.run()

    history_length = len(
        controller.history
    )

    controller.previous_cycle()

    controller.step()

    assert len(
        controller.history
    ) == history_length

    assert controller.cycle == 5


# =====================================
# RESET
# =====================================


def test_reset_preserves_initial_values():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R1, 1",

        initial_registers={
            "R1": 10
        }
    )

    controller.run()

    assert controller.engine.registers.read(
        "R1"
    ) == 11

    controller.reset()

    assert controller.cycle == 0

    assert controller.engine.registers.read(
        "R1"
    ) == 10

    assert len(controller.history) == 1


def test_reset_restores_initial_memory():

    controller = SimulationController()

    controller.load_program(
        "SD R1, 0(R0)"
    )

    original = (
        controller.engine.memory.data.copy()
    )

    controller.run()

    controller.reset()

    assert (
        controller.engine.memory.data
        == original
    )


# =====================================
# CONFIGURATION
# =====================================


def test_cache_configuration():

    controller = create_controller()

    controller.configure(

        cache_config=CacheConfig(
            number_of_blocks=4,
            block_size=8,
            hit_latency=2,
            miss_penalty=5
        )
    )

    controller.load_program(
        "LD R1, 0(R0)"
    )

    assert (
        controller.engine.cache.number_of_blocks
        == 4
    )

    assert controller.engine.cache.block_size == 8

    controller.run()

    assert controller.cycle == 11


def test_pipeline_latency_configuration():

    controller = create_controller()

    controller.configure(

        pipeline_config=PipelineConfig(
            add_latency=2
        )
    )

    controller.load_program(
        "ADD.D F0, F2, F4"
    )

    controller.run()

    assert controller.cycle == 6


def test_tomasulo_configuration():

    controller = create_controller(
        Architecture.TOMASULO
    )

    controller.configure(

        tomasulo_config=TomasuloConfig(
            add_stations=2
        )
    )

    controller.load_program(
        "ADD.D F0, F2, F4"
    )

    stations = [
        station

        for station in (
            controller.engine.station_bank.stations
        )

        if station.unit_type == "ADD"
    ]

    assert len(stations) == 2


# =====================================
# STATISTICS AND GUI STATE
# =====================================


def test_performance_statistics():

    controller = create_controller()

    controller.load_program(
        "DADDI R1, R0, 5"
    )

    controller.run()

    statistics = (
        controller.get_statistics()
    )

    assert statistics["cycles"] == 5

    assert statistics["instructions"] == 1

    assert statistics["cpi"] == 5.0

    assert statistics["ipc"] == 0.2


def test_common_gui_state():

    controller = create_controller()

    controller.load_program(
        "NOP"
    )

    state = controller.get_state()

    required_fields = [
        "architecture",
        "cycle",
        "statistics",
        "registers",
        "memory",
        "cache",
        "branch_predictor",
        "instruction_status",
        "reservation_stations",
        "load_buffers",
        "store_buffers",
        "common_data_bus",
        "pipeline_stages",
        "can_go_previous",
        "can_go_next"
    ]

    for field in required_fields:

        assert field in state

    controller.select_architecture(
        Architecture.TOMASULO
    )

    state = controller.get_state()

    for field in required_fields:

        assert field in state


def test_returned_state_is_independent():

    controller = create_controller()

    controller.load_program(
        "NOP"
    )

    state = controller.get_state()

    state["registers"]["integer"]["R1"] = 999

    assert controller.engine.registers.read(
        "R1"
    ) == 0


# =====================================
# ERROR HANDLING
# =====================================


def test_step_without_program():

    controller = create_controller()

    with pytest.raises(RuntimeError):

        controller.step()


def test_invalid_program():

    controller = create_controller()

    with pytest.raises(ValueError):

        controller.load_program(
            "INVALID R1, R2"
        )


def test_empty_program():

    controller = create_controller()

    with pytest.raises(ValueError):

        controller.load_program("")


def test_invalid_history_cycle():

    controller = create_controller()

    controller.load_program(
        "NOP"
    )

    with pytest.raises(ValueError):

        controller.go_to_cycle(100)


def test_step_after_completion():

    controller = create_controller()

    controller.load_program(
        "NOP"
    )

    controller.run()

    cycle = controller.cycle

    controller.step()

    assert controller.cycle == cycle

    assert not controller.can_go_next


# =====================================
# PROJECT DESCRIPTION EXAMPLE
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


@pytest.mark.parametrize(
    "architecture",
    ["Tomasulo", "Regular Pipeline"]
)
def test_spec_example_updates_memory_bytes(architecture):

    controller = SimulationController(
        architecture=architecture
    )

    controller.load_program(
        SPEC_EXAMPLE,
        initial_registers={"F4": 2.0, "F6": 1.0}
    )

    state = controller.run()

    memory = controller.engine.memory

    # x[i] = x[i] * 2 + 1 for the first four doubles.
    assert [
        memory.read(address)
        for address in (0, 8, 16, 24)
    ] == [9.0, 5.0, 7.0, 13.0]

    # The fifth double is untouched.
    assert memory.read(32) == 5.0

    # 7.00 is stored as 0x401C000000000000.
    assert [
        state["memory"][address]
        for address in range(16, 24)
    ] == list(bytes.fromhex("401C000000000000"))

    # FP registers keep decimal values.
    assert state["registers"]["floating"]["F2"] == 13.0


def test_initial_memory_override_writes_a_double():

    controller = SimulationController()

    controller.load_program(
        "L.D F0, 16(R0)",
        initial_memory={16: 6.0}
    )

    controller.run()

    assert controller.engine.registers.read("F0") == 6.0
    assert controller.engine.memory.read_bytes(
        16, 8
    ) == bytes.fromhex("4018000000000000")

