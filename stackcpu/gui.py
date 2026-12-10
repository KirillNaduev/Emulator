"""Окно Tkinter для редактирования, сборки и пошагового исполнения."""

import tkinter as tk
from tkinter import font, ttk

from .assembler import AssemblyError, assemble
from .cpu import Machine, MachineError
from .examples import EXAMPLES, combine_words, example_source, result_words
from .isa import Instruction, STACK_SIZE

BACKGROUND = "#edf2f4"
INK = "#1c2d37"
MUTED = "#49616d"
ACCENT = "#12586b"
SURFACE = "#ffffff"
MONO = "Consolas"


class EmulatorWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.machine: Machine | None = None
        self.loaded_source = ""
        self.scheduled: str | None = None
        self.remaining = 0
        self.last_changed: int | None = None

        root.title("Стековый процессор · Вариант 8")
        root.geometry("1180x800")
        root.minsize(910, 610)
        root.configure(background=BACKGROUND)
        font.nametofont("TkDefaultFont").configure(family="Segoe UI", size=10)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=BACKGROUND, foreground=INK)
        style.configure("Title.TLabel", font=("Segoe UI", 21, "bold"), foreground=INK)
        style.configure("Section.TLabel", font=("Segoe UI", 12, "bold"), foreground=INK)
        style.configure("Note.TLabel", foreground=MUTED)
        style.configure("Run.TButton", background=ACCENT, foreground=SURFACE)
        style.map("Run.TButton", background=[("disabled", "#7d9299"), ("active", "#0c4353")])
        style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, rowheight=23,
                        font=(MONO, 10), borderwidth=0)
        style.configure("Treeview.Heading", foreground=INK, font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", "#c0e0e8")], foreground=[("selected", INK)])
        self._layout()
        self._load_example()

    def _layout(self):
        frame = ttk.Frame(self.root, padding=17)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)
        ttk.Label(frame, text="Стековый процессор", style="Title.TLabel").grid(row=0, sticky="w")
        toolbar = ttk.Frame(frame, padding=(0, 9, 0, 11))
        toolbar.grid(row=1, sticky="ew")
        toolbar.columnconfigure(8, weight=1)
        self.example = ttk.Combobox(toolbar, state="readonly", values=tuple(EXAMPLES), width=27)
        self.example.current(0)
        self.example.grid(row=0, column=0, padx=(0, 5))
        self.example_button = ttk.Button(toolbar, text="Открыть пример", command=self._load_example)
        self.example_button.grid(row=0, column=1, padx=(0, 14))
        self.build_button = ttk.Button(toolbar, text="Собрать", command=self._build)
        self.build_button.grid(row=0, column=2, padx=3)
        self.step_button = ttk.Button(toolbar, text="Шаг", command=self._manual_step)
        self.step_button.grid(row=0, column=3, padx=3)
        self.run_button = ttk.Button(toolbar, text="Выполнить", command=self._toggle_run, style="Run.TButton")
        self.run_button.grid(row=0, column=4, padx=3)
        self.reset_button = ttk.Button(toolbar, text="Сброс", command=self._reset)
        self.reset_button.grid(row=0, column=5, padx=3)
        ttk.Label(toolbar, text="Вариант 8 · 16 бит · 2048 слов ОЗУ", style="Note.TLabel").grid(
            row=0, column=8, sticky="e"
        )

        pane = ttk.Panedwindow(frame, orient="horizontal")
        pane.grid(row=2, sticky="nsew")
        left = ttk.Frame(pane, padding=(0, 0, 8, 0))
        right = ttk.Frame(pane, padding=(8, 0, 0, 0))
        pane.add(left, weight=4)
        pane.add(right, weight=6)
        left.columnconfigure(0, weight=1)
        left.rowconfigure(1, weight=3)
        left.rowconfigure(3, weight=2)
        ttk.Label(left, text="Ассемблер", style="Section.TLabel").grid(row=0, sticky="w", pady=(0, 4))
        editor_frame = ttk.Frame(left)
        editor_frame.grid(row=1, sticky="nsew")
        self.editor = tk.Text(editor_frame, wrap="none", undo=True, width=41, height=13,
                              background=SURFACE, foreground=INK, insertbackground=INK,
                              font=(MONO, 10), padx=8, pady=5, relief="flat")
        self.editor.tag_configure("executed", background="#cce9ec")
        self.editor.tag_configure("error", background="#ffdfd8")
        scrollbar = ttk.Scrollbar(editor_frame, command=self.editor.yview)
        self.editor.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.editor.pack(side="left", fill="both", expand=True)
        self.editor.bind("<<Modified>>", self._source_changed)

        ttk.Label(left, text="Машинный листинг", style="Section.TLabel").grid(
            row=2, sticky="w", pady=(9, 4)
        )
        self.listing = self._tree(left, 3, ("Адрес", "Слово", "Инструкция / данные"), (58, 60, 240), 7)
        self.listing.tag_configure("executed", background="#cce9ec")
        self.listing.tag_configure("written", background="#ffedc3")
        self.listing.bind("<<TreeviewSelect>>", self._show_listing_source)

        right.columnconfigure(0, weight=1)
        right.rowconfigure(3, weight=1)
        header = ttk.Frame(right)
        header.grid(row=0, sticky="ew")
        ttk.Label(header, text="Состояние процессора", style="Section.TLabel").pack(anchor="w")
        self.registers = ttk.Label(header, font=(MONO, 11, "bold"), anchor="w", padding=(0, 6))
        self.registers.pack(fill="x")
        self.last_instruction = ttk.Label(header, font=(MONO, 10), anchor="w")
        self.last_instruction.pack(fill="x")
        self.result = ttk.Label(header, font=("Segoe UI", 12, "bold"), foreground=ACCENT, padding=(0, 6))
        self.result.pack(fill="x")

        trace_frame = ttk.Frame(right)
        trace_frame.grid(row=1, sticky="ew")
        ttk.Label(trace_frame, text="Стадии последнего шага", style="Section.TLabel").pack(anchor="w")
        self.phases = tk.Text(trace_frame, wrap="word", height=5, width=42, relief="flat",
                              font=("Segoe UI", 10), foreground=INK, background=SURFACE, padx=8, pady=4)
        self.phases.pack(fill="x", pady=(4, 8))
        self.phases.configure(state="disabled")

        displays = ttk.Panedwindow(right, orient="horizontal")
        displays.grid(row=3, sticky="nsew")
        stack_panel, memory_panel = ttk.Frame(displays), ttk.Frame(displays)
        displays.add(stack_panel, weight=2)
        displays.add(memory_panel, weight=3)
        for panel in (stack_panel, memory_panel):
            panel.columnconfigure(0, weight=1)
            panel.rowconfigure(1, weight=1)
        ttk.Label(stack_panel, text="Регистровый стек", style="Section.TLabel").grid(row=0, sticky="w")
        self.stack = self._tree(stack_panel, 1, ("Ячейка", "HEX", "DEC"), (72, 53, 61), 6)
        self.stack.tag_configure("top", background="#cce9ec")
        self.stack.tag_configure("changed", background="#ffedc3")

        mem_header = ttk.Frame(memory_panel)
        mem_header.grid(row=0, sticky="ew")
        ttk.Label(mem_header, text="Общее ОЗУ", style="Section.TLabel").pack(side="left")
        self.address = ttk.Entry(mem_header, width=6, font=(MONO, 10))
        self.address.insert(0, "100")
        self.address.pack(side="right", padx=(3, 0))
        self.address.bind("<Return>", self._seek_memory)
        ttk.Button(mem_header, text="К адресу", command=self._seek_memory).pack(side="right")
        self.memory = self._tree(memory_panel, 1, ("Адрес", "HEX", "DEC", "Метки"), (54, 51, 56, 106), 6)
        self.memory.tag_configure("written", background="#ffedc3")
        self.status = ttk.Label(frame, style="Note.TLabel", padding=(0, 7, 0, 0), anchor="w")
        self.status.grid(row=3, sticky="ew")

    @staticmethod
    def _tree(parent, row, headings, widths, height):
        container = ttk.Frame(parent)
        container.grid(row=row, sticky="nsew", pady=(4, 0))
        columns = tuple(range(len(headings)))
        tree = ttk.Treeview(container, columns=columns, show="headings", height=height, selectmode="browse")
        for index, (heading, width) in enumerate(zip(headings, widths)):
            tree.heading(index, text=heading, anchor="w")
            tree.column(index, width=width, minwidth=46, stretch=index == columns[-1])
        bar = ttk.Scrollbar(container, command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    def _source(self):
        return self.editor.get("1.0", "end-1c")

    def _source_changed(self, _event):
        if self.editor.edit_modified():
            self.editor.edit_modified(False)
            if self._source() != self.loaded_source:
                self.status.configure(text="Исходный текст изменён. Выполните сборку")
                self._set_controls()

    def _set_controls(self):
        active = self.scheduled is not None
        current = self.machine is not None and self._source() == self.loaded_source
        ready = current and not self.machine.state.halted
        self.step_button.configure(state="normal" if ready and not active else "disabled")
        self.run_button.configure(state="normal" if active or ready else "disabled",
                                  text="Пауза" if active else "Выполнить")
        self.reset_button.configure(state="normal" if current and not active else "disabled")
        self.build_button.configure(state="disabled" if active else "normal")
        self.example_button.configure(state="disabled" if active else "normal")
        self.example.configure(state="disabled" if active else "readonly")
        self.editor.configure(state="disabled" if active else "normal")

    def _load_example(self):
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", example_source(self.example.get()).rstrip())
        self.editor.edit_reset()
        self._build()

    def _build(self):
        source = self._source()
        self.editor.tag_remove("error", "1.0", "end")
        self.editor.tag_remove("executed", "1.0", "end")
        try:
            image = assemble(source)
        except AssemblyError as exc:
            self.status.configure(text=str(exc))
            if exc.line:
                self.editor.tag_add("error", f"{exc.line}.0", f"{exc.line}.end")
                self.editor.see(f"{exc.line}.0")
            self._set_controls()
            return
        self.machine = Machine(image)
        self.loaded_source = source
        self._fill_tables()
        self._refresh(f"Готово к запуску · вход {image.entry:03X} · загружено слов: {len(image.listing)}")

    def _fill_tables(self):
        image = self.machine.image
        self.listing.delete(*self.listing.get_children())
        self.memory.delete(*self.memory.get_children())
        self.stack.delete(*self.stack.get_children())
        for row in image.listing:
            self.listing.insert("", "end", iid=str(row.address),
                                values=(f"{row.address:03X}", f"{row.word:04X}", row.source))
        labels: dict[int, list[str]] = {}
        for name, address in image.symbols.items():
            labels.setdefault(address, []).append(name)
        for address, word in enumerate(self.machine.memory):
            self.memory.insert("", "end", iid=str(address),
                               values=(f"{address:03X}", f"{word:04X}", word, ", ".join(labels.get(address, ()))))
        self.last_changed = None
        self._seek_memory()
        self.listing.see(str(image.entry))

    def _reset(self):
        self.machine.reset()
        self._fill_tables()
        self._refresh("Восстановлен исходный образ программы")

    def _show_listing_source(self, _event):
        chosen = self.listing.selection()
        if chosen and self._source() == self.loaded_source:
            address = int(chosen[0])
            row = next((row for row in self.machine.image.listing if row.address == address), None)
            if row:
                self.editor.see(f"{row.line}.0")

    def _seek_memory(self, _event=None):
        try:
            addr = int(self.address.get().strip(), 16)
        except ValueError:
            self.status.configure(text="Введите адрес ОЗУ в HEX, например 100")
            return
        item = str(addr)
        if not self.memory.exists(item):
            self.status.configure(text="Адрес ОЗУ должен быть между 000 и 7FF")
            return
        self.memory.selection_set(item)
        self.memory.see(item)

    def _manual_step(self):
        try:
            self._apply_step()
            self._refresh("Процессор остановлен командой HALT" if self.machine.state.halted else "Шаг выполнен")
        except MachineError as exc:
            self.status.configure(text=str(exc))

    def _apply_step(self):
        step = self.machine.step()
        if step.write:
            write = step.write
            if self.last_changed is not None:
                self.memory.item(str(self.last_changed), tags=())
                if self.listing.exists(str(self.last_changed)):
                    self.listing.item(str(self.last_changed), tags=())
            item = str(write.address)
            values = list(self.memory.item(item, "values"))
            values[1:3] = [f"{write.value:04X}", write.value]
            self.memory.item(item, values=values, tags=("written",))
            if self.listing.exists(item):
                values = list(self.listing.item(item, "values"))
                values[1] = f"{write.value:04X}"
                self.listing.item(item, values=values, tags=("written",))
            self.last_changed = write.address

    def _toggle_run(self):
        if self.scheduled:
            self.root.after_cancel(self.scheduled)
            self.scheduled = None
            self._refresh("Выполнение приостановлено")
            return
        self.remaining = 10_000
        self.scheduled = self.root.after(1, self._batch)
        self._set_controls()

    def _batch(self):
        self.scheduled = None
        try:
            for _ in range(10):
                if self.machine.state.halted or self.remaining == 0:
                    break
                self._apply_step()
                self.remaining -= 1
            if self.machine.state.halted:
                status = "Процессор остановлен командой HALT"
            elif self.remaining == 0:
                status = "Достигнут предел прогона 10000 команд"
            else:
                status = "Выполняется"
                self.scheduled = self.root.after(25, self._batch)
            self._refresh(status)
        except MachineError as exc:
            self._refresh(str(exc))

    def _refresh(self, status):
        state = self.machine.state
        step = self.machine.last_step
        self.registers.configure(text=f"PC {state.pc:03X}    SP {state.sp:02} / {STACK_SIZE}    "
                                      f"CNT {state.counter:05}    C {int(state.carry)}    Z {int(state.zero)}")
        self.editor.tag_remove("executed", "1.0", "end")
        for item in self.listing.tag_has("executed"):
            self.listing.item(item, tags=("written",) if item == str(self.last_changed) else ())
        if step:
            pc = step.before.pc
            instruction, word = step.instruction, state.ir
            self.last_instruction.configure(text=f"Исполнена [{pc:03X}]: {instruction.assembly()}  |  IR {word:04X}")
            self._trace_text(
                f"Выборка   ОЗУ[{pc:03X}] → {word:016b}\n"
                f"Декодирование   OP {int(instruction.op):05b} · поле {instruction.operand:011b}\n"
                f"Исполнение   {step.effect}\n"
                f"Запись   PC {state.pc:03X} · SP {step.before.sp} → {state.sp}"
                f" · C {int(state.carry)} · Z {int(state.zero)}"
            )
            item = str(pc)
            if self.listing.exists(item):
                self.listing.item(item, tags=("executed",))
                self.listing.see(item)
                row = next(row for row in self.machine.image.listing if row.address == pc)
                self.editor.tag_add("executed", f"{row.line}.0", f"{row.line}.end")
                self.editor.see(f"{row.line}.0")
        else:
            instruction = Instruction.decode(self.machine.memory[state.pc])
            self.last_instruction.configure(text=f"Первая команда [{state.pc:03X}]: {instruction.assembly()}")
            self._trace_text("Нажмите «Шаг», чтобы выполнить одну команду и увидеть её стадии.")
        self.stack.delete(*self.stack.get_children())
        previous = step.before.stack if step else ()
        for index in range(state.sp - 1, -1, -1):
            word = state.stack[index]
            top = index == state.sp - 1
            tags = ("top",) if top else ()
            if step and (index >= len(previous) or word != previous[index]):
                tags += ("changed",)
            self.stack.insert("", "end", values=(f"{index} · верх" if top else index, f"{word:04X}", word), tags=tags)
        status_addr = self.machine.image.symbols.get("STATUS")
        _addresses, words = result_words(self.machine)
        if words and state.halted and (status_addr is None or self.machine.memory[status_addr] == 0):
            self.result.configure(text=f"Результат  {combine_words(words):,}".replace(",", " ") +
                                       f"  ·  {' '.join(f'{word:04X}' for word in words)} HEX")
        elif state.halted and status_addr is not None and self.machine.memory[status_addr]:
            self.result.configure(text=f"Некорректная длина массива · STATUS {self.machine.memory[status_addr]}")
        else:
            self.result.configure(text=f"Выполнено команд  {state.steps}")
        self.status.configure(text=status)
        self._set_controls()

    def _trace_text(self, text):
        self.phases.configure(state="normal")
        self.phases.delete("1.0", "end")
        self.phases.insert("1.0", text)
        self.phases.configure(state="disabled")


def launch():
    root = tk.Tk()
    EmulatorWindow(root)
    root.mainloop()
