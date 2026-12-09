
from dataclasses import dataclass, field


@dataclass
class CacheLine:

    valid: bool = False
    tag: int | None = None
    block_number: int | None = None

    data: list = field(default_factory=list)


@dataclass
class MemoryRequest:

    request_id: int
    operation: str
    address: int
    block_number: int

    remaining_cycles: int
    total_latency: int

    hit: bool

    value: int | float | None = None
    cached_value: int | float | None = None


class Cache:

    def __init__(
        self,
        memory,
        number_of_blocks=8,
        block_size=16,
        hit_latency=1,
        miss_penalty=10,
        max_concurrent_requests=2
    ):

        if number_of_blocks <= 0:
            raise ValueError(
                "Number of cache lines must be positive"
            )

        if block_size <= 0:
            raise ValueError(
                "Block size must be positive"
            )

        if hit_latency <= 0 or miss_penalty < 0:
            raise ValueError(
                "Invalid cache latency"
            )

        if max_concurrent_requests not in (1, 2):
            raise ValueError(
                "Only one or two requests are supported"
            )

        self.memory = memory

        self.number_of_blocks = number_of_blocks
        self.block_size = block_size

        self.hit_latency = hit_latency
        self.miss_penalty = miss_penalty

        self.max_concurrent_requests = (
            max_concurrent_requests
        )

        self.reset()

    def reset(self):

        self.lines = [
            CacheLine()
            for _ in range(self.number_of_blocks)
        ]

        self.hits = 0
        self.misses = 0

        self.pending_requests = {}
        self.completed_requests = {}

        self.next_request_id = 1

    def get_block_number(self, address):

        return address // self.block_size

    def get_index(self, address):

        return (
            self.get_block_number(address)
            % self.number_of_blocks
        )

    def get_tag(self, address):

        return (
            self.get_block_number(address)
            // self.number_of_blocks
        )

    def get_offset(self, address):

        return address % self.block_size

    def is_hit(self, address):

        self.memory.validate_address(address)

        index = self.get_index(address)
        tag = self.get_tag(address)

        line = self.lines[index]

        return (
            line.valid
            and line.tag == tag
        )

    def fill_block(self, address):

        block_number = self.get_block_number(
            address
        )

        index = self.get_index(address)
        tag = self.get_tag(address)

        start_address = (
            block_number * self.block_size
        )

        block_data = self.memory.read_block(
            start_address,
            self.block_size
        )

        self.lines[index] = CacheLine(
            valid=True,
            tag=tag,
            block_number=block_number,
            data=block_data
        )

        return self.lines[index]

    def can_accept(self, address):

        self.memory.validate_address(address)

        if (
            len(self.pending_requests)
            >= self.max_concurrent_requests
        ):
            return False

        block_number = self.get_block_number(
            address
        )

        # Simultaneous memory operations
        # must access different blocks.
        for request in self.pending_requests.values():

            if request.block_number == block_number:
                return False

        return True

    def request_read(self, address):

        return self._create_request(
            "LOAD",
            address
        )

    def request_write(self, address, value):

        return self._create_request(
            "STORE",
            address,
            value
        )

    def _create_request(
        self,
        operation,
        address,
        value=None
    ):

        if not self.can_accept(address):
            return None

        hit = self.is_hit(address)

        cached_value = None

        if hit:

            latency = self.hit_latency
            self.hits += 1

            if operation == "LOAD":

                index = self.get_index(address)
                offset = self.get_offset(address)

                cached_value = (
                    self.lines[index].data[offset]
                )

        else:

            latency = (
                self.hit_latency
                + self.miss_penalty
            )

            self.misses += 1

        request_id = self.next_request_id
        self.next_request_id += 1

        request = MemoryRequest(
            request_id=request_id,
            operation=operation,
            address=address,
            block_number=self.get_block_number(
                address
            ),
            remaining_cycles=latency,
            total_latency=latency,
            hit=hit,
            value=value,
            cached_value=cached_value
        )

        self.pending_requests[request_id] = request

        return request_id

    def tick(self):

        finished_requests = []

        for request_id, request in list(
            self.pending_requests.items()
        ):

            request.remaining_cycles -= 1

            if request.remaining_cycles == 0:

                self._complete_request(request)

                finished_requests.append(request_id)

        for request_id in finished_requests:

            del self.pending_requests[request_id]

        return finished_requests

    def _complete_request(self, request):

        address = request.address

        index = self.get_index(address)
        offset = self.get_offset(address)

        # LOAD
        if request.operation == "LOAD":

            if request.hit:

                result = request.cached_value

            else:

                line = self.fill_block(address)
                result = line.data[offset]

        # STORE
        else:

            # Write-allocate on a miss
            if not request.hit:

                self.fill_block(address)

            # Write-through
            self.memory.write(
                address,
                request.value
            )

            # Update cache if the block is resident
            if self.is_hit(address):

                self.lines[index].data[offset] = (
                    request.value
                )

            result = request.value

        self.completed_requests[
            request.request_id
        ] = {
            "request_id": request.request_id,
            "operation": request.operation,
            "address": address,
            "value": result,
            "hit": request.hit,
            "latency": request.total_latency
        }

    def is_complete(self, request_id):

        return request_id in self.completed_requests

    def get_result(self, request_id):

        return self.completed_requests.pop(
            request_id,
            None
        )

    @property
    def hit_rate(self):

        total = self.hits + self.misses

        if total == 0:
            return 0.0

        return (self.hits / total) * 100

    def get_state(self):

        return {
            "lines": [
                {
                    "index": index,
                    "valid": line.valid,
                    "tag": line.tag,
                    "block_number": line.block_number,
                    "data": line.data.copy()
                }
                for index, line in enumerate(self.lines)
            ],

            "hits": self.hits,

            "misses": self.misses,

            "hit_rate": self.hit_rate,

            "pending_requests": [
                {
                    "request_id": request.request_id,
                    "operation": request.operation,
                    "address": request.address,
                    "block_number": request.block_number,
                    "remaining_cycles": (
                        request.remaining_cycles
                    ),
                    "hit": request.hit
                }
                for request
                in self.pending_requests.values()
            ]
        }
