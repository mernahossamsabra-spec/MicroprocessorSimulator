
import random


class Memory:

    def __init__(
        self,
        size=1024,
        min_value=1,
        max_value=10,
        seed=None
    ):

        if size <= 0:
            raise ValueError(
                "Memory size must be positive"
            )

        self.size = size
        self.min_value = min_value
        self.max_value = max_value
        self.seed = seed

        self.reset()

    def reset(self):

        generator = random.Random(self.seed)

        self.data = [
            generator.randint(
                self.min_value,
                self.max_value
            )
            for _ in range(self.size)
        ]

    def validate_address(self, address):

        if not isinstance(address, int):
            raise ValueError(
                "Address must be an integer"
            )

        if not 0 <= address < self.size:
            raise ValueError(
                f"Invalid memory address: {address}"
            )

    def read(self, address):

        self.validate_address(address)

        return self.data[address]

    def write(self, address, value):

        self.validate_address(address)

        self.data[address] = value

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

        return self.data[start_address:end_address]

    def get_state(self):

        return {
            address: value
            for address, value in enumerate(self.data)
        }
