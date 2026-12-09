
from dataclasses import dataclass
from typing import Optional
from enum import Enum


class Opcode(str, Enum):

    # Integer operations
    DADD = "DADD"
    DADDI = "DADDI"
    DSUB = "DSUB"
    DSUBI = "DSUBI"

    # Floating-point operations
    ADD_D = "ADD.D"
    SUB_D = "SUB.D"
    MUL_D = "MUL.D"
    DIV_D = "DIV.D"

    # Memory operations
    LD = "LD"
    SD = "SD"
    L_D = "L.D"
    S_D = "S.D"

    # Branch instructions
    BEQ = "BEQ"
    BNE = "BNE"
    BEQZ = "BEQZ"
    BNEZ = "BNEZ"

    NOP = "NOP"


@dataclass(frozen=True)
class Instruction:

    opcode: Opcode

    destination: Optional[str] = None
    source1: Optional[str] = None
    source2: Optional[str] = None

    immediate: Optional[int] = None
    offset: Optional[int] = None

    label: Optional[str] = None
    target: Optional[str] = None

    raw: str = ""

    @property
    def is_load(self) -> bool:
        return self.opcode in (
            Opcode.LD,
            Opcode.L_D
        )

    @property
    def is_store(self) -> bool:
        return self.opcode in (
            Opcode.SD,
            Opcode.S_D
        )

    @property
    def is_memory(self) -> bool:
        return self.is_load or self.is_store

    @property
    def is_branch(self) -> bool:
        return self.opcode in (
            Opcode.BEQ,
            Opcode.BNE,
            Opcode.BEQZ,
            Opcode.BNEZ
        )

    @property
    def is_floating_point(self) -> bool:
        return self.opcode in (
            Opcode.ADD_D,
            Opcode.SUB_D,
            Opcode.MUL_D,
            Opcode.DIV_D
        )

    @property
    def writes_register(self) -> bool:
        return self.destination is not None

    @property
    def source_registers(self) -> list[str]:
        return [
            register
            for register in (self.source1, self.source2)
            if register is not None
        ]
