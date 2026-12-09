
import pytest

from hardware.registers import RegisterFile
from hardware.memory import Memory
from hardware.cache import Cache
from hardware.branch_predictor import BranchPredictor


# =====================================
# REGISTER FILE TESTS
# =====================================


def test_register_initialization():

    registers = RegisterFile()

    assert len(registers.integer_registers) == 32
    assert len(registers.floating_registers) == 32

    assert registers.read("R1") == 0
    assert registers.read("F1") == 0.0


def test_integer_register_write():

    registers = RegisterFile()

    registers.write("R1", 25)

    assert registers.read("R1") == 25


def test_floating_register_write():

    registers = RegisterFile()

    registers.write("F2", 3.75)

    assert registers.read("F2") == 3.75


def test_zero_register():

    registers = RegisterFile()

    registers.write("R0", 100)

    assert registers.read("R0") == 0


def test_register_tag():

    registers = RegisterFile()

    registers.set_tag("F0", "M1")

    assert registers.get_tag("F0") == "M1"

    registers.clear_tag("F0")

    assert registers.get_tag("F0") is None


def test_tomasulo_register_renaming():

    registers = RegisterFile()

    registers.set_tag("F0", "M1")

    # Newer instruction targets F0
    registers.set_tag("F0", "A1")

    # Older instruction publishes
    registers.publish("M1", 20)

    assert registers.read("F0") == 0.0
    assert registers.get_tag("F0") == "A1"

    # Newer instruction publishes
    registers.publish("A1", 12)

    assert registers.read("F0") == 12.0
    assert registers.get_tag("F0") is None


# =====================================
# MEMORY TESTS
# =====================================


def test_memory_initialization():

    memory = Memory(size=100, seed=42)

    assert len(memory.data) == 100

    assert all(
        1 <= value <= 10
        for value in memory.data
    )


def test_memory_read_write():

    memory = Memory(seed=42)

    memory.write(20, 99)

    assert memory.read(20) == 99


def test_invalid_memory_address():

    memory = Memory(size=100)

    with pytest.raises(ValueError):
        memory.read(100)

    with pytest.raises(ValueError):
        memory.read(-1)


def test_memory_seed():

    memory1 = Memory(seed=42)
    memory2 = Memory(seed=42)

    assert memory1.data == memory2.data


# =====================================
# BRANCH PREDICTOR TESTS
# =====================================


def test_branch_initial_state():

    predictor = BranchPredictor()

    assert predictor.bits == "11"
    assert predictor.predict() is True


def test_branch_not_taken():

    predictor = BranchPredictor()

    predictor.update(False)

    assert predictor.bits == "10"
    assert predictor.predict() is True

    predictor.update(False)

    assert predictor.bits == "01"
    assert predictor.predict() is False

    predictor.update(False)

    assert predictor.bits == "00"


def test_branch_saturation():

    predictor = BranchPredictor()

    for _ in range(10):
        predictor.update(True)

    assert predictor.bits == "11"

    for _ in range(10):
        predictor.update(False)

    assert predictor.bits == "00"


def test_branch_accuracy():

    predictor = BranchPredictor()

    predictor.update(True)
    predictor.update(False)

    assert predictor.total_predictions == 2
    assert predictor.correct_predictions == 1
    assert predictor.incorrect_predictions == 1
    assert predictor.accuracy == 50.0


# =====================================
# CACHE TESTS
# =====================================


def test_cache_initially_empty():

    memory = Memory()

    cache = Cache(memory)

    assert all(
        not line.valid
        for line in cache.lines
    )

    assert cache.hits == 0
    assert cache.misses == 0


def test_cache_miss_latency():

    memory = Memory(seed=42)

    cache = Cache(
        memory,
        hit_latency=1,
        miss_penalty=10
    )

    request_id = cache.request_read(20)

    assert cache.misses == 1

    for _ in range(10):
        cache.tick()

    assert not cache.is_complete(request_id)

    cache.tick()

    assert cache.is_complete(request_id)

    result = cache.get_result(request_id)

    assert result["latency"] == 11
    assert result["hit"] is False
    assert result["value"] == memory.read(20)


def test_cache_hit():

    memory = Memory(seed=42)

    cache = Cache(memory)

    first_request = cache.request_read(20)

    for _ in range(11):
        cache.tick()

    cache.get_result(first_request)

    second_request = cache.request_read(20)

    assert cache.hits == 1

    cache.tick()

    result = cache.get_result(second_request)

    assert result["latency"] == 1
    assert result["hit"] is True


def test_cache_spatial_locality():

    memory = Memory(seed=42)

    cache = Cache(memory, block_size=16)

    first_request = cache.request_read(4)

    for _ in range(11):
        cache.tick()

    cache.get_result(first_request)

    # Addresses 4 and 8 share a block
    second_request = cache.request_read(8)

    cache.tick()

    result = cache.get_result(second_request)

    assert result["hit"] is True


def test_cache_write_through():

    memory = Memory(seed=42)

    cache = Cache(memory)

    request = cache.request_write(20, 99)

    for _ in range(11):
        cache.tick()

    cache.get_result(request)

    assert memory.read(20) == 99

    index = cache.get_index(20)
    offset = cache.get_offset(20)

    assert cache.lines[index].data[offset] == 99


def test_cache_write_hit():

    memory = Memory(seed=42)

    cache = Cache(memory)

    request = cache.request_read(20)

    for _ in range(11):
        cache.tick()

    cache.get_result(request)

    write_request = cache.request_write(20, 75)

    cache.tick()

    result = cache.get_result(write_request)

    assert result["hit"] is True
    assert result["latency"] == 1
    assert memory.read(20) == 75


def test_cache_replacement():

    memory = Memory(size=1024, seed=42)

    cache = Cache(
        memory,
        number_of_blocks=8,
        block_size=16
    )

    first_request = cache.request_read(0)

    for _ in range(11):
        cache.tick()

    cache.get_result(first_request)

    assert cache.is_hit(0)

    # Addresses 0 and 128 map to line 0
    second_request = cache.request_read(128)

    for _ in range(11):
        cache.tick()

    cache.get_result(second_request)

    assert cache.is_hit(128)
    assert not cache.is_hit(0)


def test_two_parallel_memory_operations():

    memory = Memory(seed=42)

    cache = Cache(
        memory,
        block_size=16,
        max_concurrent_requests=2
    )

    first = cache.request_read(4)
    second = cache.request_read(20)

    assert first is not None
    assert second is not None

    assert len(cache.pending_requests) == 2

    for _ in range(11):
        cache.tick()

    assert cache.is_complete(first)
    assert cache.is_complete(second)


def test_same_block_conflict():

    memory = Memory()

    cache = Cache(
        memory,
        block_size=16
    )

    first = cache.request_read(4)
    second = cache.request_read(8)

    assert first is not None
    assert second is None


def test_memory_request_limit():

    memory = Memory()

    cache = Cache(
        memory,
        max_concurrent_requests=2
    )

    assert cache.request_read(0) is not None
    assert cache.request_read(16) is not None

    assert cache.request_read(32) is None


def test_single_memory_operation_mode():

    memory = Memory()

    cache = Cache(
        memory,
        max_concurrent_requests=1
    )

    assert cache.request_read(0) is not None
    assert cache.request_read(16) is None


def test_hardware_reset():

    memory = Memory(seed=42)
    registers = RegisterFile()
    predictor = BranchPredictor()
    cache = Cache(memory)

    original_memory = memory.data.copy()

    memory.write(0, 100)
    registers.write("R1", 50)

    predictor.update(False)

    cache.request_read(0)

    memory.reset()
    registers.reset()
    predictor.reset()
    cache.reset()

    assert memory.data == original_memory
    assert registers.read("R1") == 0
    assert predictor.bits == "11"

    assert cache.hits == 0
    assert cache.misses == 0
    assert len(cache.pending_requests) == 0

    assert all(
        not line.valid
        for line in cache.lines
    )
