
from core.instruction import Opcode


class FunctionalUnit:

    @staticmethod
    def get_latency(instruction, config):

        opcode = instruction.opcode

        if opcode in (Opcode.ADD_D, Opcode.SUB_D):
            return config.add_latency

        if opcode == Opcode.MUL_D:
            return config.multiply_latency

        if opcode == Opcode.DIV_D:
            return config.divide_latency

        return config.integer_latency

    @staticmethod
    def get_name(instruction):

        opcode = instruction.opcode

        if opcode in (Opcode.ADD_D, Opcode.SUB_D):
            return "ADD"

        if opcode == Opcode.MUL_D:
            return "MUL"

        if opcode == Opcode.DIV_D:
            return "DIV"

        return "INTEGER"

    @staticmethod
    def get_stage_name(instruction, execution_cycle):

        unit = FunctionalUnit.get_name(instruction)

        if unit == "ADD":
            return f"A{execution_cycle}"

        if unit == "MUL":
            return f"M{execution_cycle}"

        if unit == "DIV":
            return f"D{execution_cycle}"

        return "EX"

    @staticmethod
    def signed_64(value):

        return ((int(value) + 2**63) % 2**64) - 2**63

    @staticmethod
    def execute(instruction, operand1=None, operand2=None):

        opcode = instruction.opcode

        # Integer operations
        if opcode == Opcode.DADD:
            return FunctionalUnit.signed_64(
                operand1 + operand2
            )

        if opcode in (Opcode.DADDI, Opcode.ADDI):
            return FunctionalUnit.signed_64(
                operand1 + instruction.immediate
            )

        if opcode == Opcode.DSUB:
            return FunctionalUnit.signed_64(
                operand1 - operand2
            )

        if opcode in (Opcode.DSUBI, Opcode.SUBI):
            return FunctionalUnit.signed_64(
                operand1 - instruction.immediate
            )

        # Floating-point operations
        if opcode == Opcode.ADD_D:
            return float(operand1 + operand2)

        if opcode == Opcode.SUB_D:
            return float(operand1 - operand2)

        if opcode == Opcode.MUL_D:
            return float(operand1 * operand2)

        if opcode == Opcode.DIV_D:

            if operand2 == 0:
                raise ZeroDivisionError(
                    "Floating-point division by zero"
                )

            return float(operand1 / operand2)

        # Load effective address
        if instruction.is_load:
            return operand1 + instruction.offset

        # Store effective address
        if instruction.is_store:
            return operand2 + instruction.offset

        # Branch instructions
        if opcode == Opcode.BEQ:
            return operand1 == operand2

        if opcode == Opcode.BNE:
            return operand1 != operand2

        if opcode == Opcode.BEQZ:
            return operand1 == 0

        if opcode == Opcode.BNEZ:
            return operand1 != 0

        if opcode == Opcode.NOP:
            return None

        raise ValueError(
            f"Unsupported operation: {opcode}"
        )
