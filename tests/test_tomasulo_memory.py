
import pytest

from core.parser import InstructionParser

from hardware.registers import RegisterFile
from hardware.memory import Memory
from hardware.cache import Cache

from tomasulo.load_buffer import (
    LoadBuffer,
    LoadBufferBank
)

from tomasulo.store_buffer import (
    StoreBuffer,
    StoreBufferBank
)

from tomasulo.address_unit import AddressUnit

from tomasulo.cdb import CommonDataBus


def parse(text):

    return InstructionParser().parse(text)[0]


def create_components():

    registers = RegisterFile()

    memory = Memory()

    cache = Cache(
        memory,
        hit_latency=1,
        miss_penalty=10
    )

    loads = LoadBufferBank(3)

    stores = StoreBufferBank(3)

    address_unit = AddressUnit(1)

    return (
        registers,
        memory,
        cache,
        loads,
        stores,
        address_unit
    )


# =====================================
# LOAD BUFFER TESTS
# =====================================


def test_load_buffer_initialization():

    buffer = LoadBuffer("L1")

    assert not buffer.busy
    assert buffer.A is None
    assert not buffer.ready_to_execute


def test_load_buffer_issue():

    buffer = LoadBuffer("L1")

    buffer.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        2
    )

    assert buffer.busy
    assert buffer.A == 100
    assert buffer.destination == "R1"
    assert buffer.ready_to_execute


def test_load_buffer_memory_access():

    memory = Memory()

    memory.write(100, 9)

    cache = Cache(memory)

    buffer = LoadBuffer("L1")

    buffer.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        1
    )

    assert buffer.start_memory(cache, 2)

    for cycle in range(2, 12):

        cache.tick()

        assert not buffer.check_completion(
            cache,
            cycle
        )

    cache.tick()

    assert buffer.check_completion(
        cache,
        12
    )

    assert buffer.result == 9

    assert buffer.completed

    assert buffer.busy

    assert buffer.memory_latency == 11


def test_load_cdb_broadcast():

    registers = RegisterFile()

    buffer = LoadBuffer("L1")

    buffer.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        1
    )

    registers.set_tag("R1", "L1")

    cdb = CommonDataBus()

    cdb.submit("L1", 9, 1, 5)

    cdb.tick(5, registers, [])

    buffer.release()

    assert registers.read("R1") == 9

    assert registers.get_tag("R1") is None

    assert not buffer.busy


def test_load_dirty_address():

    buffer = LoadBuffer("L1")

    buffer.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        1
    )

    buffer.release()

    assert not buffer.busy

    assert buffer.A == 100


# =====================================
# STORE BUFFER TESTS
# =====================================


def test_store_ready_value():

    registers = RegisterFile()

    registers.write("R1", 20)

    buffer = StoreBuffer("S1")

    buffer.issue(
        parse("SD R1, 0(R2)"),
        1,
        100,
        registers,
        1
    )

    assert buffer.V == 20

    assert buffer.Q is None

    assert buffer.ready_to_execute


def test_store_waiting_value():

    registers = RegisterFile()

    registers.set_tag("F2", "M1")

    buffer = StoreBuffer("S1")

    buffer.issue(
        parse("S.D F2, 0(R1)"),
        2,
        100,
        registers,
        2
    )

    assert buffer.Q == "M1"

    assert not buffer.ready_to_execute


def test_store_receives_cdb():

    registers = RegisterFile()

    registers.set_tag("F2", "M1")

    buffer = StoreBuffer("S1")

    buffer.issue(
        parse("S.D F2, 0(R1)"),
        2,
        100,
        registers,
        2
    )

    cdb = CommonDataBus()

    cdb.submit("M1", 20.0, 1, 5)

    cdb.tick(
        5,
        registers,
        [buffer]
    )

    assert buffer.V == 20.0

    assert buffer.Q is None

    assert buffer.ready_to_execute


def test_store_memory_access():

    registers = RegisterFile()

    registers.write("R1", 50)

    memory = Memory()

    cache = Cache(memory)

    buffer = StoreBuffer("S1")

    buffer.issue(
        parse("SD R1, 0(R2)"),
        1,
        100,
        registers,
        1
    )

    assert buffer.start_memory(
        cache,
        2
    )

    for _ in range(10):

        cache.tick()

    assert memory.read(100) != 50

    cache.tick()

    assert buffer.check_completion(
        cache,
        12
    )

    assert memory.read(100) == 50

    assert buffer.completed

    buffer.release()

    assert not buffer.busy


def test_store_dirty_value():

    registers = RegisterFile()

    registers.write("R1", 25)

    buffer = StoreBuffer("S1")

    instruction = parse(
        "SD R1, 0(R2)"
    )

    buffer.issue(
        instruction,
        1,
        100,
        registers,
        1
    )

    buffer.release()

    registers.set_tag("R1", "I1")

    buffer.issue(
        instruction,
        2,
        200,
        registers,
        10
    )

    assert buffer.V == 25

    assert buffer.Q == "I1"

    assert not buffer.ready_to_execute

    buffer.receive_broadcast("I1", 60)

    assert buffer.V == 60

    assert buffer.Q is None

    assert buffer.ready_to_execute


# =====================================
# ADDRESS CONFLICT TESTS
# =====================================


def test_load_conflicts_with_store():

    registers = RegisterFile()

    store = StoreBuffer("S1")

    store.issue(
        parse("SD R1, 0(R2)"),
        1,
        100,
        registers,
        1
    )

    conflict = AddressUnit.find_conflict(
        parse("LD R3, 0(R2)"),
        100,
        [],
        [store]
    )

    assert conflict == "S1"


def test_load_does_not_conflict_with_load():

    load = LoadBuffer("L1")

    load.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        1
    )

    conflict = AddressUnit.find_conflict(
        parse("LD R3, 0(R2)"),
        100,
        [load],
        []
    )

    assert conflict is None


def test_store_conflicts_with_load():

    load = LoadBuffer("L1")

    load.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        1
    )

    conflict = AddressUnit.find_conflict(
        parse("SD R3, 0(R2)"),
        100,
        [load],
        []
    )

    assert conflict == "L1"


def test_store_conflicts_with_store():

    registers = RegisterFile()

    store = StoreBuffer("S1")

    store.issue(
        parse("SD R1, 0(R2)"),
        1,
        100,
        registers,
        1
    )

    conflict = AddressUnit.find_conflict(
        parse("SD R3, 0(R2)"),
        100,
        [],
        [store]
    )

    assert conflict == "S1"


def test_inactive_buffer_ignored():

    load = LoadBuffer("L1")

    load.issue(
        parse("LD R1, 0(R2)"),
        1,
        100,
        1
    )

    load.release()

    assert load.A == 100

    conflict = AddressUnit.find_conflict(
        parse("SD R3, 0(R2)"),
        100,
        [load],
        []
    )

    assert conflict is None


# =====================================
# ADDRESS UNIT TESTS
# =====================================


def test_effective_address_calculation():

    registers = RegisterFile()

    registers.write("R2", 100)

    unit = AddressUnit()

    request = unit.enqueue(
        parse("LD R1, 8(R2)"),
        1,
        registers,
        1
    )

    unit.advance(2)

    assert request.calculated

    assert request.address == 108


def test_effective_address_negative_offset():

    registers = RegisterFile()

    registers.write("R2", 100)

    unit = AddressUnit()

    request = unit.enqueue(
        parse("LD R1, -8(R2)"),
        1,
        registers,
        1
    )

    unit.advance(2)

    assert request.address == 92


def test_waiting_base_register():

    registers = RegisterFile()

    registers.set_tag("R2", "I1")

    unit = AddressUnit()

    request = unit.enqueue(
        parse("LD R1, 8(R2)"),
        2,
        registers,
        2
    )

    assert unit.advance(3) is None

    assert not request.calculated

    unit.receive_broadcast(
        "I1",
        100
    )

    unit.advance(4)

    assert request.address == 108


def test_address_program_order():

    registers = RegisterFile()

    registers.set_tag("R2", "I1")

    unit = AddressUnit()

    loads = LoadBufferBank(3)

    stores = StoreBufferBank(3)

    first = unit.enqueue(
        parse("LD R1, 0(R2)"),
        2,
        registers,
        2
    )

    second = unit.enqueue(
        parse("LD R3, 200(R0)"),
        3,
        registers,
        3
    )

    unit.advance(4)

    assert not first.calculated

    assert not second.calculated

    unit.receive_broadcast("I1", 100)

    unit.advance(5)

    assert first.address == 100

    assert not second.calculated

    unit.try_dispatch(
        loads,
        stores,
        6
    )

    unit.advance(6)

    assert second.address == 200


def test_address_calculation_latency():

    registers = RegisterFile()

    unit = AddressUnit(latency=3)

    request = unit.enqueue(
        parse("LD R1, 20(R0)"),
        1,
        registers,
        1
    )

    assert unit.advance(2) is None

    assert unit.advance(3) is None

    unit.advance(4)

    assert request.calculated

    assert request.end_cycle == 4


def test_no_dispatch_same_calculation_cycle():

    registers = RegisterFile()

    unit = AddressUnit()

    loads = LoadBufferBank()

    stores = StoreBufferBank()

    unit.enqueue(
        parse("LD R1, 20(R0)"),
        1,
        registers,
        1
    )

    unit.advance(2)

    assert unit.try_dispatch(
        loads,
        stores,
        2
    ) is None

    buffer = unit.try_dispatch(
        loads,
        stores,
        3
    )

    assert buffer.name == "L1"


def test_conflict_prevents_buffer_admission():

    registers = RegisterFile()

    unit = AddressUnit()

    loads = LoadBufferBank()

    stores = StoreBufferBank()

    store = stores.find_free()

    store.issue(
        parse("SD R1, 100(R0)"),
        1,
        100,
        registers,
        1
    )

    unit.enqueue(
        parse("LD R2, 100(R0)"),
        2,
        registers,
        2
    )

    unit.advance(3)

    assert unit.try_dispatch(
        loads,
        stores,
        4
    ) is None

    assert len(unit.queue) == 1

    assert not loads.buffers[0].busy

    assert "Address conflict" in (
        unit.last_stall_reason
    )

    store.release()

    buffer = unit.try_dispatch(
        loads,
        stores,
        5
    )

    assert buffer.name == "L1"

    assert buffer.A == 100

    assert len(unit.queue) == 0


def test_no_free_load_buffer():

    registers = RegisterFile()

    unit = AddressUnit()

    loads = LoadBufferBank(1)

    stores = StoreBufferBank(1)

    loads.buffers[0].issue(
        parse("LD R1, 0(R0)"),
        1,
        0,
        1
    )

    unit.enqueue(
        parse("LD R2, 100(R0)"),
        2,
        registers,
        2
    )

    unit.advance(3)

    assert unit.try_dispatch(
        loads,
        stores,
        4
    ) is None

    assert (
        unit.last_stall_reason
        == "No free load buffer"
    )


def test_store_operand_captured_before_dispatch():

    registers = RegisterFile()

    registers.write("R1", 25)

    unit = AddressUnit()

    loads = LoadBufferBank()

    stores = StoreBufferBank()

    unit.enqueue(
        parse("SD R1, 100(R0)"),
        1,
        registers,
        1
    )

    # Simulate a later register modification.
    registers.write("R1", 99)

    unit.advance(2)

    buffer = unit.try_dispatch(
        loads,
        stores,
        3
    )

    assert buffer.V == 25


def test_store_value_received_in_address_queue():

    registers = RegisterFile()

    registers.set_tag("R1", "I1")

    unit = AddressUnit()

    loads = LoadBufferBank()

    stores = StoreBufferBank()

    unit.enqueue(
        parse("SD R1, 100(R0)"),
        2,
        registers,
        2
    )

    unit.receive_broadcast(
        "I1",
        75
    )

    unit.advance(3)

    buffer = unit.try_dispatch(
        loads,
        stores,
        4
    )

    assert buffer.V == 75

    assert buffer.Q is None


# =====================================
# PARALLEL MEMORY OPERATIONS
# =====================================


def test_two_loads_different_blocks():

    memory = Memory()

    cache = Cache(
        memory,
        block_size=16
    )

    first = LoadBuffer("L1")
    second = LoadBuffer("L2")

    first.issue(
        parse("LD R1, 0(R0)"),
        1,
        0,
        1
    )

    second.issue(
        parse("LD R2, 32(R0)"),
        2,
        32,
        1
    )

    assert first.start_memory(
        cache,
        2
    )

    assert second.start_memory(
        cache,
        2
    )

    assert len(
        cache.pending_requests
    ) == 2

    for _ in range(11):
        cache.tick()

    assert first.check_completion(
        cache,
        12
    )

    assert second.check_completion(
        cache,
        12
    )


def test_two_loads_same_block():

    memory = Memory()

    cache = Cache(
        memory,
        block_size=16
    )

    first = LoadBuffer("L1")
    second = LoadBuffer("L2")

    first.issue(
        parse("LD R1, 0(R0)"),
        1,
        0,
        1
    )

    second.issue(
        parse("LD R2, 4(R0)"),
        2,
        4,
        1
    )

    assert first.start_memory(
        cache,
        2
    )

    # Same block, but the spec's assumption lets both run.
    assert second.start_memory(
        cache,
        2
    )


def test_parallel_load_and_store():

    registers = RegisterFile()

    registers.write("R2", 80)

    memory = Memory()

    cache = Cache(
        memory,
        block_size=16
    )

    load = LoadBuffer("L1")

    store = StoreBuffer("S1")

    load.issue(
        parse("LD R1, 0(R0)"),
        1,
        0,
        1
    )

    store.issue(
        parse("SD R2, 32(R0)"),
        2,
        32,
        registers,
        1
    )

    assert load.start_memory(
        cache,
        2
    )

    assert store.start_memory(
        cache,
        2
    )

    for _ in range(11):
        cache.tick()

    assert load.check_completion(
        cache,
        12
    )

    assert store.check_completion(
        cache,
        12
    )

    assert memory.read(32) == 80


def test_address_queue_cancel():

    registers = RegisterFile()

    unit = AddressUnit()

    unit.enqueue(
        parse("LD R1, 0(R0)"),
        1,
        registers,
        1
    )

    unit.enqueue(
        parse("LD R2, 100(R0)"),
        2,
        registers,
        2
    )

    unit.cancel([2])

    assert len(unit.queue) == 1

    assert unit.queue[0].instruction_id == 1
