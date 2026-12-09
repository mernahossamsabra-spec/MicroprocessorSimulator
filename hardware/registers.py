
class RegisterFile:

    def __init__(
        self,
        integer_count=32,
        floating_count=32
    ):
        self.integer_count = integer_count
        self.floating_count = floating_count

        self.reset()

    def reset(self):

        self.integer_registers = {
            f"R{i}": 0
            for i in range(self.integer_count)
        }

        self.floating_registers = {
            f"F{i}": 0.0
            for i in range(self.floating_count)
        }

        self.tags = {
            register: None
            for register in (
                list(self.integer_registers)
                + list(self.floating_registers)
            )
        }

    def validate_register(self, register):

        if register not in self.tags:
            raise ValueError(
                f"Invalid register: {register}"
            )

    def read(self, register):

        register = register.upper()
        self.validate_register(register)

        if register.startswith("R"):
            return self.integer_registers[register]

        return self.floating_registers[register]

    def write(self, register, value):

        register = register.upper()
        self.validate_register(register)

        # R0 is always zero
        if register == "R0":
            return

        if register.startswith("R"):
            self.integer_registers[register] = int(value)
        else:
            self.floating_registers[register] = float(value)

    def get_tag(self, register):

        register = register.upper()
        self.validate_register(register)

        return self.tags[register]

    def set_tag(self, register, tag):

        register = register.upper()
        self.validate_register(register)

        if register == "R0":
            return

        self.tags[register] = tag

    def clear_tag(self, register):

        register = register.upper()
        self.validate_register(register)

        self.tags[register] = None

    def publish(self, tag, value):

        updated_registers = []

        for register, current_tag in self.tags.items():

            if current_tag == tag and tag is not None:

                self.write(register, value)
                self.clear_tag(register)

                updated_registers.append(register)

        return updated_registers

    def get_state(self):

        return {
            "integer": self.integer_registers.copy(),
            "floating": self.floating_registers.copy(),
            "tags": self.tags.copy()
        }
