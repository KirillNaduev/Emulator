"""Шаг процессора проходит выборку, декодирование, исполнение и запись."""

from dataclasses import dataclass

from .assembler import Image
from .isa import Instruction, MEMORY_SIZE, Op, STACK_SIZE, WORD_BITS, WORD_MASK


class MachineError(ValueError):
    pass


@dataclass(frozen=True)
class State:
    pc: int
    ir: int | None = None
    stack: tuple[int, ...] = ()
    counter: int = 0
    carry: bool = False
    zero: bool = False
    steps: int = 0
    halted: bool = False

    @property
    def sp(self) -> int:
        return len(self.stack)


@dataclass(frozen=True)
class MemoryWrite:
    address: int
    previous: int
    value: int


@dataclass(frozen=True)
class Step:
    before: State
    instruction: Instruction
    after: State
    effect: str
    write: MemoryWrite | None = None


# Сколько элементов команда требует и как изменяет глубину стека.
STACK_EFFECT = {
    Op.PUSH: (0, 1),
    Op.LOAD: (1, 0),
    Op.STORE: (2, -2),
    Op.DUP: (1, 1),
    Op.DROP: (1, -1),
    Op.ADD: (2, -1),
    Op.ADC: (2, -1),
    Op.MUL: (2, 0),
    Op.CMP: (2, -2),
    Op.SETCNT: (1, -1),
}


class Machine:
    def __init__(self, image: Image):
        self.image = image
        self.reset()

    def reset(self) -> None:
        self.memory = list(self.image.words)
        self.state = State(pc=self.image.entry)
        self.last_step: Step | None = None

    def step(self) -> Step:
        before = self.state
        if before.halted:
            raise MachineError("Процессор остановлен. Для нового прогона нажмите «Сброс»")

        # Выборка и декодирование. Изменения вступят в силу на стадии записи.
        pc = before.pc
        if not 0 <= pc < MEMORY_SIZE:
            raise MachineError(f"PC = {pc:04X} за пределами ОЗУ")
        word = self.memory[pc]
        try:
            instruction = Instruction.decode(word)
        except ValueError as exc:
            raise MachineError(f"ОЗУ[{pc:03X}]: {exc}") from exc

        op = instruction.op
        depth, delta = STACK_EFFECT.get(op, (0, 0))
        if before.sp < depth:
            raise MachineError(f"ОЗУ[{pc:03X}], {op.name}: недостаточно слов в стеке")
        if before.sp + delta > STACK_SIZE:
            raise MachineError(f"ОЗУ[{pc:03X}], {op.name}: переполнение стека")

        # Исполнение над рабочей копией стека. Арифметика явно ограничена 16 битами.
        stack = list(before.stack)
        counter, carry, zero = before.counter, before.carry, before.zero
        next_pc = pc + 1
        pending_write = None
        effect = ""
        if op == Op.HALT:
            next_pc = pc
            effect = "Остановка. PC остаётся на HALT"
        elif op == Op.PUSH:
            stack.append(instruction.operand)
            effect = f"В стек помещено {instruction.operand}"
        elif op in (Op.LOAD, Op.STORE):
            address = stack.pop()
            if not 0 <= address < MEMORY_SIZE:
                raise MachineError(f"ОЗУ[{pc:03X}], {op.name}: адрес {address:04X} за пределами ОЗУ")
            value = self.memory[address]
            if op == Op.LOAD:
                stack.append(value)
                effect = f"ОЗУ[{address:03X}] → стек ({value})"
            else:
                data = stack.pop()
                pending_write = MemoryWrite(address, value, data)
                effect = f"Стек → ОЗУ[{address:03X}] ({data})"
        elif op == Op.DUP:
            stack.append(stack[-1])
            effect = f"Вершина стека скопирована ({stack[-1]})"
        elif op == Op.DROP:
            effect = f"Со стека снято {stack.pop()}"
        elif op in (Op.ADD, Op.ADC, Op.MUL, Op.CMP):
            b, a = stack.pop(), stack.pop()
            if op in (Op.ADD, Op.ADC):
                carry_in = int(carry) if op == Op.ADC else 0
                total = a + b + carry_in
                low = total & WORD_MASK
                stack.append(low)
                carry, zero = total > WORD_MASK, low == 0
                effect = f"{a} + {b} + {carry_in} = {total}. Слово {low}, C = {int(carry)}"
            elif op == Op.MUL:
                product = a * b
                low, high = product & WORD_MASK, product >> WORD_BITS
                stack.extend((low, high))
                effect = f"{a} × {b} = {product}. LO = {low}, HI = {high}"
            else:
                carry, zero = a < b, a == b
                effect = f"CMP {a} и {b}. C = {int(carry)}, Z = {int(zero)}"
        elif op == Op.SETCNT:
            counter = stack.pop()
            effect = f"Счётчик цикла CNT ← {counter}"
        elif op == Op.DECCNT:
            counter = (counter - 1) & WORD_MASK
            zero = counter == 0
            effect = f"CNT ← {counter}. Z = {int(zero)}"
        else:
            take = op == Op.JMP or (op == Op.JC and carry) or (op == Op.JZ and zero) or (
                op == Op.JNZ and not zero
            )
            if take:
                next_pc = instruction.operand
            effect = f"{'Переход' if take else 'Продолжение'} к ОЗУ[{next_pc:03X}]"

        # Запись. Снимок хранит адрес следующей команды и слово исполненной.
        if pending_write is not None:
            self.memory[pending_write.address] = pending_write.value
        self.state = State(next_pc, word, tuple(stack), counter, carry, zero, before.steps + 1, op == Op.HALT)
        result = Step(before, instruction, self.state, effect, pending_write)
        self.last_step = result
        return result

    def run(self, limit: int = 10_000) -> State:
        if limit < 1:
            raise ValueError("Лимит должен быть положительным")
        for _ in range(limit):
            if self.state.halted:
                break
            self.step()
        if not self.state.halted:
            raise MachineError(f"Достигнут лимит {limit} шагов")
        return self.state
