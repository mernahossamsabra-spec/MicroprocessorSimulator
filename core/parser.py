
import re
from dataclasses import replace

from core.instruction import Instruction, Opcode


class InstructionParser:

    REGISTER_PATTERN = r"[RF](?:[0-9]|[12][0-9]|3[01])"

    MEMORY_PATTERN = (
        r"([+-]?(?:0X[0-9A-F]+|\d+))"
        r"\s*\(\s*(R\d+)\s*\)"
    )

    LABEL_PATTERN = r"[A-Z_][A-Z0-9_]*"

    def __init__(self):
        self.labels = {}

    def parse(self, program: str) -> list[Instruction]:

        instructions = []
        self.labels = {}

        for line_number, line in enumerate(
            program.splitlines(), start=1
        ):
            line = self.strip_comment(line)
            line = line.strip().upper()

            if not line:
                continue

            try:
                label = None

                if ":" in line:
                    label, line = line.split(":", 1)
                    label = label.strip()
                    line = line.strip()

                    if not re.fullmatch(
                        self.LABEL_PATTERN, label
                    ):
                        raise ValueError("Invalid label")

                    if label in self.labels:
                        raise ValueError(
                            f"Duplicate label: {label}"
                        )

                    self.labels[label] = len(instructions)

                    if not line:
                        continue

                instruction = self.parse_instruction(line)

                if label:
                    instruction = replace(
                        instruction, label=label
                    )

                instructions.append(instruction)

            except ValueError as error:
                raise ValueError(
                    f"Line {line_number}: {error}"
                ) from error

        # Validate branch targets
        for instruction in instructions:
            if instruction.is_branch:
                if instruction.target not in self.labels:
                    raise ValueError(
                        f"Unknown branch target: "
                        f"{instruction.target}"
                    )

        return instructions

    def parse_instruction(self, line: str) -> Instruction:

        line = line.strip().upper()
        parts = line.split(maxsplit=1)

        if not parts:
            raise ValueError("Empty instruction")

        try:
            opcode = Opcode(parts[0])
        except ValueError:
            raise ValueError(
                f"Unsupported opcode: {parts[0]}"
            )

        operands = (
            [item.strip() for item in parts[1].split(",")]
            if len(parts) > 1
            else []
        )

        # Integer register-register instructions
        if opcode in (Opcode.DADD, Opcode.DSUB):

            self.validate_count(operands, 3)

            return Instruction(
                opcode=opcode,
                destination=self.register(operands[0], "R"),
                source1=self.register(operands[1], "R"),
                source2=self.register(operands[2], "R"),
                raw=line
            )

        # Integer immediate instructions
        if opcode in (
            Opcode.DADDI,
            Opcode.DSUBI,
            Opcode.ADDI,
            Opcode.SUBI
        ):

            self.validate_count(operands, 3)

            return Instruction(
                opcode=opcode,
                destination=self.register(operands[0], "R"),
                source1=self.register(operands[1], "R"),
                immediate=self.parse_integer(operands[2]),
                raw=line
            )

        # Floating-point arithmetic
        if opcode in (
            Opcode.ADD_D,
            Opcode.SUB_D,
            Opcode.MUL_D,
            Opcode.DIV_D
        ):

            self.validate_count(operands, 3)

            return Instruction(
                opcode=opcode,
                destination=self.register(operands[0], "F"),
                source1=self.register(operands[1], "F"),
                source2=self.register(operands[2], "F"),
                raw=line
            )

        # Load instructions
        if opcode in (
            Opcode.LD, Opcode.L_D,
            Opcode.LW, Opcode.L_S
        ):

            self.validate_count(operands, 2)

            offset, base = self.parse_address(operands[1])

            register_type = (
                "R"
                if opcode in (Opcode.LD, Opcode.LW)
                else "F"
            )

            return Instruction(
                opcode=opcode,
                destination=self.register(
                    operands[0], register_type
                ),
                source1=base,
                offset=offset,
                raw=line
            )

        # Store instructions
        if opcode in (
            Opcode.SD, Opcode.S_D,
            Opcode.SW, Opcode.S_S
        ):

            self.validate_count(operands, 2)

            offset, base = self.parse_address(operands[1])

            register_type = (
                "R"
                if opcode in (Opcode.SD, Opcode.SW)
                else "F"
            )

            return Instruction(
                opcode=opcode,
                source1=self.register(
                    operands[0], register_type
                ),
                source2=base,
                offset=offset,
                raw=line
            )

        # Branches comparing two registers
        if opcode in (Opcode.BEQ, Opcode.BNE):

            self.validate_count(operands, 3)

            return Instruction(
                opcode=opcode,
                source1=self.register(operands[0], "R"),
                source2=self.register(operands[1], "R"),
                target=self.validate_label(operands[2]),
                raw=line
            )

        # Branches comparing against zero
        if opcode in (Opcode.BEQZ, Opcode.BNEZ):

            self.validate_count(operands, 2)

            return Instruction(
                opcode=opcode,
                source1=self.register(operands[0], "R"),
                target=self.validate_label(operands[1]),
                raw=line
            )

        # NOP instruction
        if opcode == Opcode.NOP:

            self.validate_count(operands, 0)

            return Instruction(
                opcode=opcode,
                raw=line
            )

        raise ValueError(f"Unsupported instruction: {line}")

    def register(self, value: str, register_type: str) -> str:

        if not re.fullmatch(self.REGISTER_PATTERN, value):
            raise ValueError(f"Invalid register: {value}")

        if not value.startswith(register_type):
            raise ValueError(
                f"Expected {register_type} register, got {value}"
            )

        return value

    def parse_address(self, operand: str):

        match = re.fullmatch(self.MEMORY_PATTERN, operand)

        if not match:
            raise ValueError(
                f"Invalid memory address: {operand}"
            )

        offset = self.parse_integer(match.group(1))
        base = self.register(match.group(2), "R")

        return offset, base

    # An immediate operand may be written with a "#" prefix
    # (e.g. ADDI R1, R0, #8). A "#" that follows a comma and
    # precedes a number is that prefix. Any other "#", and
    # everything after ";" or "//", starts a comment.
    IMMEDIATE_HASH_PATTERN = re.compile(
        r",(\s*)#(?=\s*[+-]?(?:0[xX][0-9a-fA-F]+|\d))"
    )

    @classmethod
    def strip_comment(cls, line: str) -> str:

        line = line.split(";")[0]
        line = line.split("//")[0]

        # Protect immediate markers, then cut at a comment "#".
        line = cls.IMMEDIATE_HASH_PATTERN.sub(",\\1\0", line)
        line = line.split("#")[0]

        return line.replace("\0", "#")

    @staticmethod
    def parse_integer(value: str) -> int:

        value = value.strip().upper()

        if value.startswith("#"):
            value = value[1:].strip()

        if value.lstrip("+-").startswith("0X"):
            return int(value, 16)

        return int(value, 10)

    def validate_label(self, value: str) -> str:

        if not re.fullmatch(self.LABEL_PATTERN, value):
            raise ValueError(f"Invalid branch target: {value}")

        return value

    @staticmethod
    def validate_count(operands: list, expected: int):

        if len(operands) != expected:
            raise ValueError(
                f"Expected {expected} operands, "
                f"received {len(operands)}"
            )
