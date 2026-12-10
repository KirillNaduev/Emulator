"""Запуск окна и консольные режимы для воспроизводимой проверки."""

import argparse
from pathlib import Path
import sys

from .assembler import assemble
from .cpu import Machine
from .examples import combine_words, result_words


def main() -> int:
    parser = argparse.ArgumentParser(description="Эмулятор стекового процессора, вариант 8")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--run", type=Path, metavar="ФАЙЛ", help="выполнить файл ассемблера")
    action.add_argument("--listing", type=Path, metavar="ФАЙЛ", help="вывести адреса и машинные слова")
    args = parser.parse_args()
    if args.run is None and args.listing is None:
        from .gui import launch

        launch()
        return 0
    try:
        image = assemble((args.run or args.listing).read_text(encoding="utf-8-sig"))
        if args.listing is not None:
            for row in image.listing:
                print(f"{row.address:03X}  {row.word:04X}  {row.source}")
            return 0
        machine = Machine(image)
        machine.run()
        print(f"HALT после {machine.state.steps} команд")
        status_address = image.symbols.get("STATUS")
        if status_address is not None:
            status = machine.memory[status_address]
            print(f"STATUS [{status_address:03X}] = {status}")
            if status != 0:
                return 1
        addresses, words = result_words(machine)
        if words:
            for address, word in zip(addresses, words):
                print(f"ОЗУ [{address:03X}] = {word:04X} ({word})")
            print(f"Результат = {combine_words(words)}")
        return 0
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
