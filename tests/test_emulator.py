import random
import re
import unittest

from stackcpu.assembler import AssemblyError, InitialDataError, assemble
from stackcpu.cpu import Machine, MachineError
from stackcpu.examples import combine_words, example_source, result_words
from stackcpu.isa import Instruction, MEMORY_SIZE, Op, STACK_SIZE


def run_program(source):
    machine = Machine(assemble(source))
    machine.run()
    return machine


def replace_data(source, label, values):
    words = ", ".join(map(str, values))
    return re.sub(rf"^{label}:\s*\.word[^\n]*", f"{label}: .word {words}", source, flags=re.MULTILINE)


class AssemblerTests(unittest.TestCase):
    def test_exact_words_and_shared_addresses(self):
        image = assemble("PUSH DATA\nLOAD\nJMP END\nEND: HALT\n.org 0x100\nDATA: .word 65535, DATA+1")
        self.assertEqual(len(image.words), MEMORY_SIZE)
        self.assertEqual(image.words[:4], (0x1100, 0x1800, 0x6803, 0x0800))
        self.assertEqual(image.words[0x100:0x102], (0xFFFF, 0x101))
        self.assertEqual(image.symbols, {"END": 3, "DATA": 0x100})
        self.assertEqual([row.address for row in image.listing], [0, 1, 2, 3, 256, 257])

    def test_round_trip(self):
        for op in Op:
            with self.subTest(op=op.name):
                instruction = Instruction(op, 0x7FF if op.has_operand else 0)
                self.assertEqual(Instruction.decode(instruction.encode()), instruction)

    def test_initial_data_uses_labels_and_addresses(self):
        source = "PUSH DATA\nLOAD\nHALT\n.org 256\nDATA:"
        image = assemble(source, initial_data="DATA: 0xFFFF, 0b10 # массив\n0x7FF: 42")
        self.assertEqual(Machine(image).run().stack, (65535,))
        self.assertEqual(image.words[256:258], (65535, 2))
        self.assertEqual(image.words[0x7FF], 42)
        self.assertEqual([row.line for row in image.listing if row.from_initial_data], [1, 1, 2])

    def test_initial_data_reports_overlap_and_invalid_values(self):
        source = "HALT\n.org 0x200\n.word 0"
        for line in ("0: 42", "0x200: 0", "0x100: 42", "0x7FF: 1, 2", "0x101: 65536", "missing: 0", "0x101: 1,"):
            with self.subTest(line=line), self.assertRaises(InitialDataError) as error:
                assemble(source, initial_data=f"0x100: 10\n{line}")
            self.assertEqual(error.exception.line, 2)

    def test_invalid_source_line(self):
        cases = [
            ("HALT\nPUSH lost", 2),
            ("HALT\nHALT 1", 2),
            ("PUSH 2048", 1),
            ("X: HALT\nx: HALT", 2),
            ("HALT\n.org 0\n.word 3", 3),
            ("HALT\n.org 2047\n.word 1,2", 3),
            ("HALT\nDATA: .org 0x100\n.word 1", 2),
            ("HALT\n.org " + "9" * 4301, 2),
            ("HALT\n.word 65536", 2),
            ("HALT\n.word -1", 2),
            ("HALT\n.word 1,", 2),
            ("HALT\nJUMP 3", 2),
        ]
        for source, line in cases:
            with self.subTest(source=source), self.assertRaises(AssemblyError) as error:
                assemble(source)
            self.assertEqual(error.exception.line, line)


class MachineTests(unittest.TestCase):
    def test_carry_survives_transfer_and_is_consumed_by_adc(self):
        machine = Machine(assemble(
            "PUSH 16\nLOAD\nPUSH 1\nADD\nPUSH 17\nSTORE\nPUSH 0\nPUSH 0\nADC\nHALT"
            "\n.org 16\n.word 65535, 18"
        ))
        steps = [machine.step() for _ in range(9)]
        self.assertEqual(steps[3].after.stack, (0,))
        self.assertTrue(steps[3].after.carry)
        self.assertTrue(steps[3].after.zero)
        self.assertEqual(steps[5].write.address, 17)
        self.assertEqual(machine.memory[17], 0)
        self.assertTrue(steps[5].after.carry)
        self.assertEqual(steps[8].after.stack, (1,))
        self.assertFalse(steps[8].after.carry)

    def test_multiply_pushes_low_then_high(self):
        machine = run_program("PUSH N\nLOAD\nDUP\nMUL\nHALT\nN: .word 65535")
        self.assertEqual(machine.state.stack, (1, 65534))

    def test_store_can_modify_words_that_are_fetched_as_instructions(self):
        machine = run_program(
            "PUSH DATA\nLOAD\nPUSH TARGET\nSTORE\nJMP TARGET\n"
            "TARGET: PUSH 3\nHALT\nDATA: .word 0x0800"
        )
        self.assertEqual(machine.state.stack, ())
        target = machine.image.symbols["TARGET"]
        self.assertEqual(machine.state.pc, target)
        self.assertEqual(machine.memory[target], machine.state.ir)

    def test_faults_do_not_change_machine_state(self):
        for prefix, command, suffix in [
            ("", "ADD", ""),
            ("PUSH 1\n" * STACK_SIZE, "DUP", ""),
            ("PUSH ADDRESS\nLOAD\n", "LOAD", "\nADDRESS: .word 2048"),
        ]:
            with self.subTest(command=command, prefix=prefix):
                machine = Machine(assemble(prefix + command + "\nHALT" + suffix))
                for _ in prefix.splitlines():
                    machine.step()
                before, memory = machine.state, machine.memory.copy()
                with self.assertRaises(MachineError):
                    machine.step()
                self.assertEqual(machine.state, before)
                self.assertEqual(machine.memory, memory)

    def test_run_has_limit(self):
        machine = Machine(assemble("LOOP: JMP LOOP"))
        with self.assertRaisesRegex(MachineError, "лимит 5"):
            machine.run(5)
        self.assertEqual(machine.state.steps, 5)

    def test_reserved_and_unknown_encodings(self):
        for word in (0x0000, 0x0801, 0xFFFF):
            with self.subTest(word=word), self.assertRaises(ValueError):
                Instruction.decode(word)


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.maximum = example_source("Максимум массива")
        self.dot = example_source("Свёртка двух массивов")

    def test_both_examples_and_reset(self):
        for source, expected in [(self.maximum, 8), (self.dot, 53)]:
            machine = run_program(source)
            self.assertEqual(combine_words(result_words(machine)[1]), expected)
            self.assertEqual(machine.state.sp, 0)
            count = machine.state.steps
            machine.reset()
            self.assertEqual(machine.memory, list(machine.image.words))
            self.assertEqual(machine.run().steps, count)
            self.assertEqual(combine_words(result_words(machine)[1]), expected)

    def test_maximum_boundaries_and_unsigned_values(self):
        for values in ([65535, 2, 1, 3, 4, 5], [0] * 14 + [65535], [0] * 6, [32768] * 8):
            with self.subTest(values=values):
                machine = run_program(replace_data(self.maximum, "ARRAY", [len(values), *values]))
                self.assertEqual(result_words(machine)[1], (max(values),))
                base = machine.image.symbols["ARRAY"]
                self.assertEqual(machine.memory[base:base + 1 + len(values)], [len(values), *values])

    def test_dot_carries_across_all_three_words(self):
        source = replace_data(replace_data(self.dot, "A", [6] + [65535] * 6), "B", [6] + [65535] * 6)
        machine = run_program(source)
        self.assertEqual(result_words(machine)[1], (0x0006, 0xFFF4, 0x0005))
        self.assertEqual(combine_words(result_words(machine)[1]), 25_769_017_350)

    def test_dot_zero_and_random_data(self):
        rng = random.Random(26)
        cases = [([0] * 6, [65535] * 6)]
        for _ in range(20):
            cases.append(([rng.randrange(65536) for _ in range(6)], [rng.randrange(65536) for _ in range(6)]))
        for first, second in cases:
            with self.subTest(first=first, second=second):
                source = replace_data(replace_data(self.dot, "A", [6, *first]), "B", [6, *second])
                machine = run_program(source)
                expected = sum(a * b for a, b in zip(first, second))
                self.assertEqual(combine_words(result_words(machine)[1]), expected)

    def test_invalid_lengths_stop_with_status(self):
        for source, label, length in [
            (self.maximum, "ARRAY", 5),
            (self.maximum, "ARRAY", 16),
            (self.dot, "A", 5),
            (self.dot, "B", 7),
        ]:
            with self.subTest(label=label, length=length):
                machine = run_program(replace_data(source, label, [length]))
                self.assertEqual(machine.memory[machine.image.symbols["STATUS"]], 1)


if __name__ == "__main__":
    unittest.main()
