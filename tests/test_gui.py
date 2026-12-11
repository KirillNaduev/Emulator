"""Проверка операций из окна через виджеты Tkinter."""

import unittest
from unittest.mock import patch

try:
    import tkinter as tk
except ImportError:
    tk = None

from stackcpu.assembler import assemble
from stackcpu.examples import combine_words, example_source, result_words


@unittest.skipIf(tk is None, "Tkinter недоступен")
class WindowTests(unittest.TestCase):
    def setUp(self):
        from stackcpu.gui import EmulatorWindow

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Графическая среда Tcl/Tk недоступна: {exc}")
        self.addCleanup(root.destroy)
        root.withdraw()
        self.root = root
        self.window = EmulatorWindow(root)

    def test_edit_assemble_step_and_reset(self):
        window = self.window
        window.editor.delete("1.0", "end")
        window.editor.insert("1.0", "PUSH 9\nPUSH 1\nADD\nHALT")
        self.root.update()
        self.assertIn("disabled", window.step_button.state())
        window.build_button.invoke()
        for _ in range(3):
            window.step_button.invoke()
        self.assertEqual(window.machine.state.stack, (10,))
        self.assertIn("IR 3800", window.last_instruction.cget("text"))
        self.assertIn("9 + 1", window.phases.get("1.0", "end"))
        window.reset_button.invoke()
        self.assertEqual(window.machine.state.sp, 0)
        self.assertEqual(window.machine.state.pc, 0)

    def test_gui_runs_both_examples(self):
        window = self.window
        for index, value in [(0, 8), (1, 53)]:
            with self.subTest(index=index):
                window.example.current(index)
                window.example_button.invoke()
                self.assertEqual(window.machine.image.words, assemble(example_source(window.example.get())).words)
                window.run_button.invoke()
                while window.scheduled:
                    self.root.after_cancel(window.scheduled)
                    window._batch()
                self.assertTrue(window.machine.state.halted)
                self.assertEqual(combine_words(result_words(window.machine)[1]), value)
                self.assertIn(str(value), window.result.cget("text"))

    def test_initial_data_edit_build_and_reset(self):
        window = self.window
        window.example.current(1)
        window.example_button.invoke()
        code = window.editor.get("1.0", "end-1c")
        values = ", ".join(["6", *["65535"] * 6])
        window.data_editor.replace("1.0", "end", f"0x100: {values}\n0x110: {values}")
        self.root.update()
        self.assertIn("disabled", window.step_button.state())
        window.build_button.invoke()
        self.assertEqual(window.editor.get("1.0", "end-1c"), code)
        self.assertEqual(window.memory.item("257", "values")[1], "FFFF")
        window.run_button.invoke()
        while window.scheduled:
            self.root.after_cancel(window.scheduled)
            window._batch()
        self.assertEqual(combine_words(result_words(window.machine)[1]), 25_769_017_350)
        window.reset_button.invoke()
        self.assertEqual(window.machine.memory[0x101], 65535)
        self.assertEqual(window.machine.memory[0x124:0x127], [0, 0, 0])

    def test_bad_data_keeps_last_image_and_undo_reenables_execution(self):
        window = self.window
        previous = window.machine
        window.data_editor.insert("end-1c", "\n0: 3")
        self.root.update()
        window.build_button.invoke()
        self.assertIs(window.machine, previous)
        self.assertIn("Начальные данные. Строка 2", window.status.cget("text"))
        self.assertTrue(window.data_editor.tag_ranges("error"))
        self.assertIn("disabled", window.run_button.state())
        window.data_editor.edit_undo()
        self.root.update()
        self.assertNotIn("disabled", window.run_button.state())

    def test_run_speed_pause_and_limit(self):
        window = self.window
        window.limit.delete(0, "end")
        window.limit.insert(0, "3")
        for label, expected_delay in (("1 команда/с", 1000), ("10 команд/с", 100)):
            with self.subTest(speed=label), patch.object(self.root, "after", wraps=self.root.after) as after:
                window.reset_button.invoke()
                window.speed.set(label)
                window.run_button.invoke()
                self.assertIn("disabled", window.limit.state())
                self.assertEqual(window.data_editor.cget("state"), "disabled")
                self.root.after_cancel(window.scheduled)
                window._batch()
                after.assert_called_with(expected_delay, window._batch)
                self.assertEqual(window.machine.state.steps, 1)
                window.run_button.invoke()
                self.assertIsNone(window.scheduled)
                self.assertIn("приостановлено", window.status.cget("text"))
        window.speed.set("Быстро")
        window.run_button.invoke()
        self.root.after_cancel(window.scheduled)
        window._batch()
        self.assertEqual(window.machine.state.steps, 4)
        self.assertIsNone(window.scheduled)
        self.assertIn("3 команд", window.status.cget("text"))
        self.assertNotIn("disabled", window.run_button.state())

    def test_invalid_run_limits(self):
        window = self.window
        for limit in ("", "0", "-1", "1.5", "1000001"):
            with self.subTest(limit=limit):
                window.limit.delete(0, "end")
                window.limit.insert(0, limit)
                window.run_button.invoke()
                self.assertIsNone(window.scheduled)
                self.assertEqual(window.machine.state.steps, 0)
                self.assertIn("Лимит команд должен быть целым", window.status.cget("text"))

    def test_listing_decodes_written_instruction_and_reset_restores_source(self):
        window = self.window
        window.editor.replace("1.0", "end", "PUSH 0x400\nPUSH 0x400\nADD\nPUSH target\nSTORE\nJMP target\n"
                              "target: PUSH 7\nHALT")
        window.build_button.invoke()
        for _ in range(5):
            window.step_button.invoke()
        self.assertEqual(window.listing.item("6", "values"), ("006", "0800", "HALT"))
        window.step_button.invoke()
        window.step_button.invoke()
        self.assertTrue(window.machine.state.halted)
        window.reset_button.invoke()
        self.assertEqual(window.listing.item("6", "values"), ("006", "1007", "PUSH 7"))

    def test_memory_navigation_recovers_from_invalid_input(self):
        window = self.window
        window.address.delete(0, "end")
        window.address.insert(0, "800")
        window._seek_memory()
        self.assertIn("000 и 7FF", window.status.cget("text"))
        window.address.delete(0, "end")
        window.address.insert(0, "7FF")
        window._seek_memory()
        self.assertEqual(window.memory.selection(), ("2047",))
        self.assertIn("Выбрана ячейка ОЗУ 7FF", window.status.cget("text"))

    def test_custom_status_preserves_meaning_of_user_program(self):
        window = self.window
        window.editor.replace("1.0", "end", "HALT\nSTATUS: .word 2")
        window.build_button.invoke()
        window.step_button.invoke()
        self.assertEqual(window.result.cget("text"), "Статус программы · STATUS 2")

    def test_invalid_source_reports_line(self):
        window = self.window
        window.editor.delete("1.0", "end")
        window.editor.insert("1.0", "PUSH 9\nJMP missing")
        self.root.update()
        window.build_button.invoke()
        self.assertIn("Строка 2", window.status.cget("text"))
        self.assertTrue(window.editor.tag_ranges("error"))
        self.assertIn("disabled", window.step_button.state())
