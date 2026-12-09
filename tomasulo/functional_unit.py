
from core.instruction import Opcode

from pipeline.functional_unit import (
    FunctionalUnit as ArithmeticUnit
)


class TomasuloFunctionalUnit:

    @staticmethod
    def get_unit_type(instruction):

        opcode = instruction.opcode

        if instruction.is_memory:
            raise ValueError(
                "Memory instructions use load/store buffers"
            )

        if opcode in (
            Opcode.ADD_D,
            Opcode.SUB_D
        ):
            return "ADD"

        if opcode == Opcode.MUL_D:
            return "MUL"

        if opcode == Opcode.DIV_D:
            return "DIV"

        # Integer operations, branches and NOP
        return "INTEGER"

    @staticmethod
    def get_latency(instruction, config):

        unit_type = (
            TomasuloFunctionalUnit.get_unit_type(
                instruction
            )
        )

        if unit_type == "ADD":
            return config.add_latency

        if unit_type == "MUL":
            return config.multiply_latency

        if unit_type == "DIV":
            return config.divide_latency

        return config.integer_latency

    @staticmethod
    def execute(station):

        if not station.busy:

            raise RuntimeError(
                "Cannot execute an inactive station"
            )

        if not station.operands_ready:

            raise RuntimeError(
                "Operands are not ready"
            )

        if not station.completed:

            raise RuntimeError(
                "Execution has not completed"
            )

        result = ArithmeticUnit.execute(
            station.instruction,
            station.Vj,
            station.Vk
        )

        station.result = result

        return result
