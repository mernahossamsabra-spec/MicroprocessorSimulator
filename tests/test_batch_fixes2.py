from core.config import (
    CacheConfig,
    PipelineConfig,
    SimulatorConfig,
    TomasuloConfig
)
from pipeline.pipeline import RegularPipeline
from tomasulo.tomasulo import Tomasulo


def create_tomasulo(miss_penalty=0, **settings):

    return Tomasulo(
        tomasulo_config=TomasuloConfig(**settings),
        cache_config=CacheConfig(
            hit_latency=1,
            miss_penalty=miss_penalty
        ),
        simulator_config=SimulatorConfig()
    )


def create_pipeline(forwarding=True, miss_penalty=0):

    return RegularPipeline(
        pipeline_config=PipelineConfig(
            forwarding_enabled=forwarding
        ),
        cache_config=CacheConfig(
            hit_latency=1,
            miss_penalty=miss_penalty
        ),
        simulator_config=SimulatorConfig()
    )


# =====================================
# 13: fully associative cache
# =====================================


def test_no_conflict_misses_in_loop():

    simulator = create_tomasulo(miss_penalty=5)

    # 0 and 128 shared a line in the old direct-mapped
    # cache (8 lines x 16 bytes); now both stay cached.
    simulator.load_program("""
        L.D F0, 0(R0)
        L.D F2, 128(R0)
        L.D F4, 0(R0)
        L.D F6, 128(R0)
    """)

    simulator.run()

    assert simulator.cache.misses == 2
    assert simulator.cache.hits == 2


# =====================================
# 15: station reuse rule
# =====================================


def test_station_freed_by_write_back_reused_next_cycle():

    simulator = create_tomasulo(add_stations=1)

    simulator.load_program("""
        ADD.D F0, F2, F4
        ADD.D F6, F2, F4
    """)

    simulator.run()

    first, second = simulator.entries

    assert second.issue_cycle == first.write_result + 1

    assert any(
        "A1 freed this cycle, reusable next cycle"
        in event["message"]
        for event in simulator.event_history
    )


# =====================================
# 17: pipeline store data forwarded into MEM
# =====================================


def test_store_leaves_decode_before_its_data_is_ready():

    simulator = create_pipeline()

    simulator.load_program("""
        L.D F0, 0(R0)
        ADD.D F4, F0, F2
        S.D F4, 8(R0)
    """)

    simulator.run()

    _, add, store = simulator.entries

    # S.D computes its address while ADD.D runs...
    assert store.timing[6] == "EX"

    # ...and waits only for the value, then stores it
    # in the cycle after ADD.D's last EX cycle.
    assert store.timing[9] == "MEM"
    assert add.timing[8] == "A4"

    assert simulator.memory.read(8) == 4.0


def test_store_data_not_taken_from_younger_writer():

    simulator = create_pipeline()

    # MUL.D produces F4 for the store; the younger
    # ADD.D overwrites F4 before the store reaches MEM.
    simulator.load_program("""
        MUL.D F4, F0, F0
        S.D F4, 8(R0)
        ADD.D F4, F2, F2
    """)

    simulator.registers.write("F0", 3.0)
    simulator.registers.write("F2", 1.0)

    simulator.run()

    assert simulator.memory.read(8) == 9.0
    assert simulator.registers.read("F4") == 2.0


def test_pipeline_load_waits_for_older_store_same_address():

    simulator = create_pipeline(miss_penalty=5)

    simulator.load_program("""
        S.D F2, 16(R0)
        L.D F6, 16(R0)
    """)

    simulator.registers.write("F2", 42.0)

    simulator.run()

    store, load = simulator.entries

    assert simulator.registers.read("F6") == 42.0

    store_mem_end = max(
        cycle
        for cycle, stage in store.timing.items()
        if stage == "MEM"
    )

    assert min(
        cycle
        for cycle, stage in load.timing.items()
        if stage == "MEM"
    ) > store_mem_end
