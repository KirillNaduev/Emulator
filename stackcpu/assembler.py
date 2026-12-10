"""Двухпроходная сборка инструкций и данных в единый образ памяти."""

from dataclasses import dataclass
import re

from .isa import Instruction, MEMORY_SIZE, Op, WORD_MASK

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
NUMBER = r"(?:0[xX][0-9A-Fa-f]+|0[bB][01]+|[0-9]+)"
EXPRESSION = re.compile(rf"({NAME.pattern}|{NUMBER})(?:\s*([+-])\s*({NUMBER}))?")


class AssemblyError(ValueError):
    def __init__(self, number: int, message: str):
        self.line = number
        super().__init__(f"Строка {number}: {message}" if number else message)


@dataclass(frozen=True)
class ListingRow:
    address: int
    word: int
    line: int
    source: str
    is_instruction: bool


@dataclass(frozen=True)
class Image:
    words: tuple[int, ...]
    entry: int
    symbols: dict[str, int]
    listing: tuple[ListingRow, ...]


@dataclass(frozen=True)
class SourceRow:
    address: int
    line: int
    source: str
    command: str
    operands: tuple[str, ...]


def _literal(token: str) -> int:
    if token.lower().startswith(("0x", "0b")):
        return int(token, 0)
    return int(token, 10)


def _value(text: str, symbols: dict[str, int]) -> int:
    match = EXPRESSION.fullmatch(text)
    if not match:
        raise ValueError(f"Ожидалось число, метка или метка со смещением, получено «{text}»")
    base, sign, offset = match.groups()
    if NAME.fullmatch(base):
        if base.upper() not in symbols:
            raise ValueError(f"Неизвестная метка «{base}»")
        value = symbols[base.upper()]
    else:
        value = _literal(base)
    if offset is not None:
        value += _literal(offset) if sign == "+" else -_literal(offset)
    return value


def _scan(source: str) -> tuple[list[SourceRow], dict[str, int]]:
    rows: list[SourceRow] = []
    symbols: dict[str, int] = {}
    address = 0
    occupied: set[int] = set()
    for number, original in enumerate(source.splitlines(), start=1):
        line = re.split("[;#]", original, maxsplit=1)[0].strip()
        if not line:
            continue
        if ":" in line:
            name, line = (part.strip() for part in line.split(":", 1))
            if not NAME.fullmatch(name):
                raise AssemblyError(number, f"Недопустимая метка «{name}»")
            if name.upper() in symbols:
                raise AssemblyError(number, f"Метка «{name}» уже определена")
            if address >= MEMORY_SIZE:
                raise AssemblyError(number, "Метка за границей ОЗУ")
            symbols[name.upper()] = address
            if not line:
                continue
        parts = line.split(maxsplit=1)
        command = parts[0].upper()
        operand = parts[1] if len(parts) == 2 else ""
        if command == ".ORG":
            if not re.fullmatch(NUMBER, operand):
                raise AssemblyError(number, ".org требует числового адреса")
            address = _literal(operand)
            if not 0 <= address < MEMORY_SIZE:
                raise AssemblyError(number, ".org указывает за границу ОЗУ")
            continue
        if command == ".WORD":
            operands = tuple(part.strip() for part in operand.split(","))
            if not all(operands):
                raise AssemblyError(number, "После .word нужен список значений через запятую")
            size = len(operands)
        else:
            if command not in Op.__members__:
                raise AssemblyError(number, f"Неизвестная команда «{command}»")
            if Op[command].has_operand != bool(operand):
                explanation = "требует операнд" if not operand else "выполняется без операнда"
                raise AssemblyError(number, f"{command} {explanation}")
            operands = (operand,) if operand else ()
            size = 1
        if address + size > MEMORY_SIZE:
            raise AssemblyError(number, "Программа или данные выходят за границу ОЗУ")
        addresses = set(range(address, address + size))
        if occupied & addresses:
            raise AssemblyError(number, "Этот диапазон ОЗУ уже занят кодом или данными")
        occupied.update(addresses)
        rows.append(SourceRow(address, number, line, command, operands))
        address += size
    return rows, symbols


def assemble(source: str) -> Image:
    rows, symbols = _scan(source)
    memory = [0] * MEMORY_SIZE
    listing: list[ListingRow] = []
    for row in rows:
        try:
            if row.command == ".WORD":
                for index, operand in enumerate(row.operands):
                    word = _value(operand, symbols)
                    if not 0 <= word <= WORD_MASK:
                        raise ValueError(f"Слово данных должно быть в диапазоне 0…{WORD_MASK}")
                    address = row.address + index
                    memory[address] = word
                    listing.append(ListingRow(address, word, row.line, f".word {operand}", False))
            else:
                operand = _value(row.operands[0], symbols) if row.operands else 0
                word = Instruction(Op[row.command], operand).encode()
                memory[row.address] = word
                listing.append(ListingRow(row.address, word, row.line, row.source, True))
        except ValueError as exc:
            raise AssemblyError(row.line, str(exc)) from exc
    entry = next((row.address for row in listing if row.is_instruction), None)
    if entry is None:
        raise AssemblyError(0, "В исходном тексте нет инструкций")
    return Image(tuple(memory), entry, symbols, tuple(sorted(listing, key=lambda row: row.address)))
