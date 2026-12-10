"""Штатные исходники и адреса результатов для демонстрации."""

from pathlib import Path

from .cpu import Machine
from .isa import WORD_BITS

PROGRAM_DIR = Path(__file__).with_name("programs")
EXAMPLES = {
    "Максимум массива": "maximum.asm",
    "Свёртка двух массивов": "dot.asm",
}


def example_source(title: str) -> str:
    return (PROGRAM_DIR / EXAMPLES[title]).read_text(encoding="utf-8")


def result_words(machine: Machine) -> tuple[tuple[int, ...], tuple[int, ...]]:
    symbols = machine.image.symbols
    names = ("RESULT_LO", "RESULT_MID", "RESULT_HI")
    if "RESULT" in symbols:
        names = ("RESULT",)
    if not all(name in symbols for name in names):
        return (), ()
    addresses = tuple(symbols[name] for name in names)
    return addresses, tuple(machine.memory[address] for address in addresses)


def combine_words(words: tuple[int, ...]) -> int:
    return sum(word << (WORD_BITS * i) for i, word in enumerate(words))
