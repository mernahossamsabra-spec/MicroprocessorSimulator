
import struct


class Memory:
    """
    Byte-addressable main memory.

    Every address holds one byte (0-255). Loads and stores
    move one double-precision value, which occupies
    WORD_SIZE (8) consecutive bytes in IEEE-754 format,
    stored big-endian (most significant byte at the lowest
    address, the MIPS convention).

    Memory starts zeroed, except the first 80 bytes, which
    hold the ten values required by the project description.
    """

    WORD_SIZE = 8

    BYTE_ORDER = ">d"

    INITIAL_VALUES = (
        4.00, 2.00, 3.00, 6.00, 5.00,
        10.00, 7.00, 8.00, 9.00, 9.00
    )

    def __init__(
        self,
        size=1024,
        initial_values=INITIAL_VALUES
    ):

        if size <= 0:
            raise ValueError(
                "Memory size must be positive"
            )

        self.size = size
        self.initial_values = tuple(initial_values)

        self.reset()

    def reset(self):

        self.data = bytearray(self.size)

        for index, value in enumerate(
            self.initial_values
        ):

            address = index * self.WORD_SIZE

            if address + self.WORD_SIZE > self.size:
                break

            self.write(address, value)

    # =====================================
    # VALIDATION
    # =====================================

    def validate_address(self, address, length=1):

        if not isinstance(address, int) or isinstance(
            address, bool
        ):
            raise ValueError(
                "Address must be an integer"
            )

        if (
            address < 0
            or address + length > self.size
        ):
            raise ValueError(
                f"Invalid memory address: {address}"
                + (
                    f" (needs bytes {address}-"
                    f"{address + length - 1}, memory "
                    f"has {self.size} bytes)"
                    if length > 1 else ""
                )
            )

    # =====================================
    # ENCODING
    # =====================================

    # Supported value formats (all big-endian):
    #   ">d" 8-byte double   (L.D/S.D, LD/SD)
    #   ">f" 4-byte single   (L.S/S.S)
    #   ">i" 4-byte integer  (LW/SW)

    @classmethod
    def encode(cls, value, fmt=BYTE_ORDER):

        if fmt == ">i":

            value = int(value)

            if not -2**31 <= value < 2**31:
                raise ValueError(
                    f"{value} does not fit in a 32-bit word"
                )

            return struct.pack(fmt, value)

        return struct.pack(fmt, float(value))

    @classmethod
    def decode(cls, raw, fmt=BYTE_ORDER):

        return struct.unpack(
            fmt,
            bytes(raw)
        )[0]

    # =====================================
    # BYTE ACCESS
    # =====================================

    def read_byte(self, address):

        self.validate_address(address)

        return self.data[address]

    def write_byte(self, address, value):

        self.validate_address(address)

        if not 0 <= int(value) <= 255:
            raise ValueError(
                "A byte must be between 0 and 255"
            )

        self.data[address] = int(value)

    def read_bytes(self, address, length):

        self.validate_address(address, length)

        return bytes(
            self.data[address:address + length]
        )

    def write_bytes(self, address, raw):

        raw = bytes(raw)

        self.validate_address(address, len(raw))

        self.data[address:address + len(raw)] = raw

    # =====================================
    # DOUBLE-PRECISION ACCESS (8 BYTES)
    # =====================================

    def read(self, address, fmt=BYTE_ORDER):

        return self.decode(
            self.read_bytes(
                address,
                struct.calcsize(fmt)
            ),
            fmt
        )

    def write(self, address, value, fmt=BYTE_ORDER):

        self.write_bytes(
            address,
            self.encode(value, fmt)
        )

    # =====================================
    # CACHE SUPPORT
    # =====================================

    def read_block(self, start_address, block_size):

        self.validate_address(start_address)

        if block_size <= 0:
            raise ValueError(
                "Block size must be positive"
            )

        end_address = min(
            start_address + block_size,
            self.size
        )

        return list(
            self.data[start_address:end_address]
        )

    def get_state(self):

        return {
            address: value
            for address, value in enumerate(self.data)
        }
