"""Формат машинного слова. Эти определения используют ядро и ассемблер."""

from dataclasses import dataclass
from enum import IntEnum

WORD_BITS = 16
WORD_MASK = (1 << WORD_BITS) - 1
OPERAND_BITS = 11
OPERAND_MASK = (1 << OPERAND_BITS) - 1
MEMORY_SIZE = 1 << OPERAND_BITS
STACK_SIZE = 16


class Op(IntEnum):
    HALT = 1
    PUSH = 2
    LOAD = 3
    STORE = 4
    DUP = 5
    DROP = 6
    ADD = 7
    ADC = 8
    MUL = 9
    CMP = 10
    SETCNT = 11
    DECCNT = 12
    JMP = 13
    JC = 14
    JZ = 15
    JNZ = 16

    @property
    def has_operand(self) -> bool:
        return self in (Op.PUSH, Op.JMP, Op.JC, Op.JZ, Op.JNZ)


@dataclass(frozen=True)
class Instruction:
    op: Op
    operand: int = 0

    def encode(self) -> int:
        if not 0 <= self.operand <= OPERAND_MASK:
            raise ValueError(f"Поле операнда должно быть в диапазоне 0…{OPERAND_MASK}")
        if self.operand and not self.op.has_operand:
            raise ValueError(f"У {self.op.name} поле операнда должно быть нулевым")
        return (int(self.op) << OPERAND_BITS) | self.operand

    @classmethod
    def decode(cls, word: int) -> "Instruction":
        if not 0 <= word <= WORD_MASK:
            raise ValueError("Машинная инструкция должна занимать одно 16-битное слово")
        opcode, operand = word >> OPERAND_BITS, word & OPERAND_MASK
        try:
            op = Op(opcode)
        except ValueError as exc:
            raise ValueError(f"Неизвестный код операции {opcode:05b} (слово {word:04X})") from exc
        instruction = cls(op, operand)
        instruction.encode()  # Проверка зарезервированного поля.
        return instruction

    def assembly(self) -> str:
        if self.op.has_operand:
            return f"{self.op.name} 0x{self.operand:03X}"
        return self.op.name
