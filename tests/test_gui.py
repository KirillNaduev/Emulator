"""Проверка операций из окна через виджеты Tkinter."""

import unittest

try:
    import tkinter as tk
except ImportError:
    tk = None

from stackcpu.examples import combine_words, result_words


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
                window.run_button.invoke()
                while window.scheduled:
                    self.root.after_cancel(window.scheduled)
                    window._batch()
                self.assertTrue(window.machine.state.halted)
                self.assertEqual(combine_words(result_words(window.machine)[1]), value)
                self.assertIn(str(value), window.result.cget("text"))

    def test_invalid_source_reports_line(self):
        window = self.window
        window.editor.delete("1.0", "end")
        window.editor.insert("1.0", "PUSH 9\nJMP missing")
        self.root.update()
        window.build_button.invoke()
        self.assertIn("Строка 2", window.status.cget("text"))
        self.assertTrue(window.editor.tag_ranges("error"))
        self.assertIn("disabled", window.step_button.state())
