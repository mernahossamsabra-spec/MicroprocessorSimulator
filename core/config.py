
from dataclasses import dataclass


@dataclass
class CacheConfig:

    number_of_blocks: int = 8
    block_size: int = 16

    hit_latency: int = 1
    miss_penalty: int = 10

    write_policy: str = "write-through"
    allocation_policy: str = "write-allocate"

    @property
    def miss_latency(self) -> int:
        return self.hit_latency + self.miss_penalty


@dataclass
class PipelineConfig:

    integer_latency: int = 1

    add_latency: int = 4
    multiply_latency: int = 7
    divide_latency: int = 12

    forwarding_enabled: bool = True


@dataclass
class TomasuloConfig:

    integer_stations: int = 3
    add_stations: int = 3
    multiply_stations: int = 2
    divide_stations: int = 2

    load_buffers: int = 3
    store_buffers: int = 3

    integer_latency: int = 1
    add_latency: int = 4
    multiply_latency: int = 7
    divide_latency: int = 12

    address_latency: int = 1

    max_memory_operations: int = 2
    cdb_count: int = 1


@dataclass
class SimulatorConfig:

    integer_register_count: int = 32
    floating_register_count: int = 32

    memory_size: int = 1024

    memory_min_value: int = 1
    memory_max_value: int = 10

    initial_branch_prediction: int = 3

    random_seed: int | None = None

    max_cycles: int = 10000
