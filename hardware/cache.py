
import struct
from dataclasses import dataclass, field


@dataclass
class CacheLine:

    valid: bool = False
    tag: int | None = None
    block_number: int | None = None

    last_used: int = 0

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

    block_numbers: tuple = ()

    fmt: str = ">d"

    value: int | float | None = None
    cached_value: int | float | None = None


class Cache:
    """
    Fully associative data cache in front of byte-addressable
    memory, with LRU replacement.

    Each line holds one block of block_size bytes, and any block
    can go in any line (the tag is the whole block number). An
    empty line is used first; when every line is full, the least
    recently used line is replaced. A load or store moves 4 or 8
    bytes, which may span two blocks when block_size < 8 or the
    address is unaligned; the access hits only if every block it
    touches is resident.

    The spec says to assume two memory operations in flight
    always touch different blocks, so two requests are accepted
    together without checking their blocks.

    A hit costs hit_latency cycles; a miss costs
    hit_latency + miss_penalty, and fills every missing block.
    Write hit: write-through. Write miss: write-allocate.
    """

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

        # Logical clock for LRU: every access stamps the
        # lines it uses.
        self.access_clock = 0

    def get_block_number(self, address):

        return address // self.block_size

    def find_line(self, block_number):

        for line in self.lines:

            if (
                line.valid
                and line.block_number == block_number
            ):
                return line

        return None

    def get_index(self, address):
        """Line number holding the address's block, or None."""

        block_number = self.get_block_number(address)

        for index, line in enumerate(self.lines):

            if (
                line.valid
                and line.block_number == block_number
            ):
                return index

        return None

    def get_tag(self, address):

        # Fully associative: the tag is the block number.
        return self.get_block_number(address)

    def _touch(self, address, size):

        self.access_clock += 1

        for block in self.get_block_numbers(address, size):

            line = self.find_line(block)

            if line is not None:
                line.last_used = self.access_clock

    def _victim_index(self):

        for index, line in enumerate(self.lines):

            if not line.valid:
                return index

        return min(
            range(len(self.lines)),
            key=lambda index: self.lines[index].last_used
        )

    def get_offset(self, address):

        return address % self.block_size

    @property
    def access_size(self):

        return self.memory.WORD_SIZE

    @staticmethod
    def format_size(fmt):

        return struct.calcsize(fmt)

    def get_block_numbers(self, address, size=None):

        size = size or self.access_size

        first = self.get_block_number(address)

        last = self.get_block_number(
            address + size - 1
        )

        return tuple(range(first, last + 1))

    def _block_resident(self, block_number):

        return self.find_line(block_number) is not None

    def is_hit(self, address, size=None):

        size = size or self.access_size

        self.memory.validate_address(address, size)

        return all(
            self._block_resident(block)
            for block in self.get_block_numbers(
                address, size
            )
        )

    def _read_cached_bytes(self, address, size=None):

        size = size or self.access_size

        raw = bytearray()

        for byte_address in range(
            address,
            address + size
        ):

            line = self.find_line(
                self.get_block_number(byte_address)
            )

            raw.append(
                line.data[
                    self.get_offset(byte_address)
                ]
            )

        return bytes(raw)

    def _read_cached_value(self, address, fmt=">d"):

        return self.memory.decode(
            self._read_cached_bytes(
                address,
                self.format_size(fmt)
            ),
            fmt
        )

    def _fill_missing_blocks(self, address, size=None):

        for block in self.get_block_numbers(
            address, size
        ):

            if not self._block_resident(block):

                self.fill_block(
                    block * self.block_size
                )

    def fill_block(self, address):

        block_number = self.get_block_number(
            address
        )

        index = self._victim_index()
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
            data=block_data,
            last_used=self.access_clock
        )

        return self.lines[index]

    def can_accept(self, address, size=None):

        size = size or self.access_size

        self.memory.validate_address(address, size)

        # Per the spec, two memory operations in flight are
        # assumed to touch different blocks, so only the
        # number of requests in flight is limited.
        return (
            len(self.pending_requests)
            < self.max_concurrent_requests
        )

    def request_read(self, address, fmt=">d"):

        return self._create_request(
            "LOAD",
            address,
            fmt=fmt
        )

    def request_write(self, address, value, fmt=">d"):

        return self._create_request(
            "STORE",
            address,
            value,
            fmt
        )

    def _create_request(
        self,
        operation,
        address,
        value=None,
        fmt=">d"
    ):

        size = self.format_size(fmt)

        if not self.can_accept(address, size):
            return None

        hit = self.is_hit(address, size)

        cached_value = None

        if hit:

            latency = self.hit_latency
            self.hits += 1

            self._touch(address, size)

            if operation == "LOAD":

                cached_value = (
                    self._read_cached_value(address, fmt)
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
            cached_value=cached_value,
            block_numbers=self.get_block_numbers(
                address, size
            ),
            fmt=fmt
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

        fmt = request.fmt

        size = self.format_size(fmt)

        # LOAD
        if request.operation == "LOAD":

            if request.hit:

                result = request.cached_value

            else:

                self._fill_missing_blocks(address, size)

                self._touch(address, size)

                result = self._read_cached_value(
                    address, fmt
                )

        # STORE
        else:

            # Write-allocate on a miss
            if not request.hit:

                self._fill_missing_blocks(address, size)

                self._touch(address, size)

            # Write-through: memory always receives
            # every byte of the stored value.
            self.memory.write(
                address,
                request.value,
                fmt
            )

            raw = self.memory.read_bytes(
                address,
                size
            )

            # Keep the resident cache bytes in step.
            for position, byte in enumerate(raw):

                byte_address = address + position

                line = self.find_line(
                    self.get_block_number(byte_address)
                )

                if line is not None:
                    line.data[
                        self.get_offset(byte_address)
                    ] = byte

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
                    "last_used": line.last_used,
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
