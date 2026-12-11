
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

    memory = Memory(size=100)

    assert len(memory.data) == 100

    expected = [
        4.0, 2.0, 3.0, 6.0, 5.0,
        10.0, 7.0, 8.0, 9.0, 9.0
    ]

    assert [
        memory.read(address)
        for address in range(0, 80, 8)
    ] == expected

    # Bytes after the initialized region are zero.
    assert all(
        value == 0
        for value in memory.data[80:]
    )


def test_memory_stores_ieee754_bytes():

    memory = Memory()

    # 3.00 = 0x4008000000000000 (big-endian)
    assert memory.read_bytes(16, 8) == bytes.fromhex(
        "4008000000000000"
    )

    memory.write(16, 6.0)

    # 6.00 = 0x4018000000000000
    assert memory.read_bytes(16, 8) == bytes.fromhex(
        "4018000000000000"
    )

    assert memory.read(16) == 6.0

    # Neighbouring values are untouched.
    assert memory.read(8) == 2.0
    assert memory.read(24) == 6.0


def test_memory_access_must_fit():

    memory = Memory(size=100)

    memory.read(92)

    with pytest.raises(ValueError):
        memory.read(93)


def test_memory_read_write():

    memory = Memory()

    memory.write(20, 99)

    assert memory.read(20) == 99


def test_invalid_memory_address():

    memory = Memory(size=100)

    with pytest.raises(ValueError):
        memory.read(100)

    with pytest.raises(ValueError):
        memory.read(-1)


def test_memory_is_deterministic():

    memory1 = Memory()
    memory2 = Memory()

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

    memory = Memory()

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

    memory = Memory()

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

    memory = Memory()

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

    memory = Memory()

    cache = Cache(memory)

    request = cache.request_write(20, 99)

    for _ in range(11):
        cache.tick()

    cache.get_result(request)

    assert memory.read(20) == 99

    # The cached bytes match the 8 bytes in memory.
    assert (
        cache._read_cached_bytes(20)
        == memory.read_bytes(20, 8)
    )


def test_cache_write_hit():

    memory = Memory()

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

    memory = Memory(size=1024)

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

    # Fully associative: 0 and 128 share no fixed line,
    # so both stay cached (no conflict miss).
    second_request = cache.request_read(128)

    for _ in range(11):
        cache.tick()

    cache.get_result(second_request)

    assert cache.is_hit(128)
    assert cache.is_hit(0)


def _load(cache, address):

    request = cache.request_read(address)

    while not cache.is_complete(request):
        cache.tick()

    return cache.get_result(request)


def test_cache_lru_replacement():

    memory = Memory(size=1024)

    cache = Cache(
        memory,
        number_of_blocks=2,
        block_size=16,
        miss_penalty=3
    )

    _load(cache, 0)      # block 0 -> line 0
    _load(cache, 16)     # block 1 -> line 1
    _load(cache, 0)      # hit: block 0 is now most recent

    _load(cache, 32)     # full: evicts LRU block 1

    assert cache.is_hit(0)
    assert cache.is_hit(32)
    assert not cache.is_hit(16)

    assert cache.hits == 1
    assert cache.misses == 3


def test_cache_fills_empty_line_first():

    memory = Memory(size=1024)

    cache = Cache(
        memory,
        number_of_blocks=4,
        block_size=16,
        miss_penalty=0
    )

    for address in (0, 64, 128, 192):
        _load(cache, address)

    # Only compulsory misses: all four blocks resident.
    assert [
        line.block_number for line in cache.lines
    ] == [0, 4, 8, 12]

    for address in (0, 64, 128, 192):
        assert cache.is_hit(address)


def test_two_parallel_memory_operations():

    memory = Memory()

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


def test_same_block_requests_run_together():

    memory = Memory()

    cache = Cache(
        memory,
        block_size=16
    )

    # The spec says to assume parallel memory operations
    # touch different blocks, so both are accepted.
    first = cache.request_read(4)
    second = cache.request_read(8)

    assert first is not None
    assert second is not None

    # A third request still waits: at most two in flight.
    assert cache.request_read(64) is None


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


def test_cache_load_returns_double():

    memory = Memory()

    cache = Cache(memory, block_size=16)

    request = cache.request_read(40)

    for _ in range(11):
        cache.tick()

    result = cache.get_result(request)

    assert result["value"] == 10.0

    # The whole 16-byte block (addresses 32-47) is cached.
    line = cache.lines[cache.get_index(40)]

    assert line.data == list(
        memory.read_bytes(32, 16)
    )


def test_access_spanning_two_blocks():

    memory = Memory()

    # A 4-byte block means each double spans two blocks.
    cache = Cache(memory, block_size=4)

    request = cache.request_read(8)

    for _ in range(11):
        cache.tick()

    assert cache.get_result(request)["value"] == 2.0

    assert cache.is_hit(8)
    assert cache.misses == 1

    store = cache.request_write(8, 5.5)

    cache.tick()

    assert cache.get_result(store)["hit"] is True
    assert memory.read(8) == 5.5
    assert cache._read_cached_value(8) == 5.5


def test_hardware_reset():

    memory = Memory()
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
