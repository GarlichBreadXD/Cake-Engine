"""Tkinter Project Hub and compact code/scene workspace for Cake Engine."""

import json
import os
import re
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from cake_archive import (
    CakeArchiveError, associate_windows_files, create_project, export_game,
    import_asset, open_project,
)
from cake_parser import CakeSyntaxError, parse


ASSET_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".wav", ".mp3", ".ogg")


BG, PANEL, FIELD, FG, ACCENT = "#181926", "#24273a", "#1e2030", "#e4e4ed", "#f5a97f"
CODE_FONT = ("Consolas", 12)


def apply_theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(background=BG)
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    style.configure(".", background=BG, foreground=FG, fieldbackground=FIELD, bordercolor=PANEL,
                    lightcolor=PANEL, darkcolor=PANEL, troughcolor=BG, insertcolor=FG,
                    arrowcolor=FG, font=("Segoe UI", 10))
    style.configure("TButton", background=PANEL, padding=(14, 7), relief="flat")
    style.map("TButton", background=[("active", "#363a4f")])
    style.configure("Accent.TButton", background=ACCENT, foreground=BG)
    style.map("Accent.TButton", background=[("active", "#f7bd9d")])
    style.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)])
    style.map("TCheckbutton", background=[("active", BG)])


class CakeEditor:
    def __init__(self, root, run_callback=None):
        self.root = root
        self.run_callback = run_callback
        self.project = None
        self._highlight_job = None
        self.root.title("Cake Engine - Project Hub")
        self.root.geometry("1100x740")
        apply_theme(root)
        root.bind("<Control-s>", lambda _e: self.save())
        root.bind("<F5>", lambda _e: self.bake_run())
        root.bind("<Control-o>", lambda _e: self.open_file())
        self._build_hub()

    def open_demo(self):
        self._open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "DemoPlatformer.cke"))

    def _build_hub(self):
        for child in self.root.winfo_children():
            child.destroy()
        self.root.title("Cake Engine - Project Hub")
        container = ttk.Frame(self.root, padding=28)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="Cake Engine", font=("TkDefaultFont", 28, "bold")).pack(anchor="w")
        ttk.Label(container, text="A small 2D engine, baked with Cake.", font=("TkDefaultFont", 12)).pack(anchor="w", pady=(2, 28))
        ttk.Button(container, text="+  New Project", style="Accent.TButton", command=self.create_new).pack(fill="x", pady=5)
        ttk.Button(container, text="Try the Demo Platformer", command=self.open_demo).pack(fill="x", pady=5)
        ttk.Button(container, text="Open Existing .cke Project", command=self.open_file).pack(fill="x", pady=5)
        ttk.Button(container, text="Open Project Folder", command=self.open_folder).pack(fill="x", pady=5)
        ttk.Button(container, text="Associate .cke & .cake Files on Windows", command=self.associate_files).pack(fill="x", pady=(22, 5))
        ttk.Label(container, text="Projects are editable .cke folders or ZIP archives; exported .cake files are playable packages.").pack(anchor="w", pady=(20, 0))

    def create_new(self):
        name = simpledialog.askstring("New Project", "Project name:", parent=self.root)
        if name is None:
            return
        version, mode = "0.1.0", "Code Only"
        parent = filedialog.askdirectory(parent=self.root, title="Choose project location")
        if not parent:
            return
        try:
            project = create_project(parent, name, version, mode)
            self.open_project(project)
        except (OSError, CakeArchiveError) as error:
            messagebox.showerror("Could Not Create Project", str(error), parent=self.root)

    def open_file(self):
        path = filedialog.askopenfilename(parent=self.root, title="Open Cake project", filetypes=(("Cake projects", "*.cke"), ("All files", "*.*")))
        if path:
            self._open(path)

    def open_folder(self):
        path = filedialog.askdirectory(parent=self.root, title="Open Cake project folder")
        if path:
            self._open(path)

    def _open(self, path):
        try:
            self.open_project(open_project(path))
        except (OSError, CakeArchiveError) as error:
            messagebox.showerror("Could Not Open Project", str(error), parent=self.root)

    def open_project(self, project):
        if self.project and self.project is not project:
            self.project.close()
        self.project = project
        self._build_workspace()

    def _build_workspace(self):
        for child in self.root.winfo_children():
            child.destroy()
        name = self.project.metadata.get("name", "Cake Project")
        self.root.title(f"Cake Engine - {name}")
        toolbar = ttk.Frame(self.root, padding=(8, 6))
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Hub", command=self._back_to_hub).pack(side="left")
        ttk.Button(toolbar, text="Save  Ctrl+S", command=self.save).pack(side="left", padx=(8, 0))
        ttk.Button(toolbar, text="Import Assets", command=self.import_assets).pack(side="left", padx=8)
        ttk.Button(toolbar, text="Export Final Product", command=self.export).pack(side="left")
        ttk.Button(toolbar, text="\u25b6  Run  F5", style="Accent.TButton", command=self.bake_run).pack(side="left", padx=8)

        self.editor_frame = ttk.Frame(self.root)
        self.editor_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._build_editor()
        console_frame = ttk.LabelFrame(self.root, text="Console / Diagnostics", padding=5)
        console_frame.pack(fill="x", padx=8, pady=(0, 8))
        self.console = tk.Text(console_frame, height=6, state="disabled", wrap="word", background=FIELD, foreground=FG, font=("Consolas", 10), relief="flat")
        self.console.pack(fill="x")
        self.console.tag_configure("error", foreground="#ff8a80")

    def _build_editor(self):
        outer = ttk.Frame(self.editor_frame)
        outer.pack(fill="both", expand=True)
        self.gutter = tk.Text(outer, font=CODE_FONT, relief="flat", width=5, padx=4, takefocus=0, state="disabled", background="#272936", foreground="#999bad", wrap="none")
        self.gutter.pack(side="left", fill="y")
        self.editor = tk.Text(outer, font=CODE_FONT, relief="flat", padx=8, undo=True, wrap="none", background="#1e2030", foreground="#e4e4ed", insertbackground="white")
        self.editor.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(outer, orient="vertical", command=self._scroll_editor)
        scroll.pack(side="right", fill="y")
        self.editor.configure(yscrollcommand=scroll.set)
        self.editor.tag_configure("keyword", foreground="#e7a6ff")
        self.editor.tag_configure("string", foreground="#b8d994")
        self.editor.tag_configure("comment", foreground="#7f879e")
        self.editor.insert("1.0", self.project.source)
        self.editor.bind("<KeyRelease>", self._editor_changed)
        self.editor.bind("<Tab>", self._insert_tab)
        self.editor.bind("<Return>", self._auto_indent)
        self.editor.bind("<Control-o>", lambda _e: self.open_file() or "break")
        # keep line numbers in step with mouse-wheel and keyboard scrolling
        self.editor.configure(yscrollcommand=lambda first, last: (
            scroll.set(first, last), self.gutter.yview_moveto(first)))
        self._update_gutter()
        self._highlight()

    def _insert_tab(self, _event):
        self.editor.insert("insert", "    ")
        return "break"

    def _auto_indent(self, _event):
        line = self.editor.get("insert linestart", "insert")
        indent = line[:len(line) - len(line.lstrip(" "))]
        words = line.split()
        if words and (words[0] in ("recipe", "on_prep", "on_bake", "on_plate", "on_input", "else", "repeat", "while")
                      or words[-1] == "then"):
            indent += "    "
        self.editor.insert("insert", "\n" + indent)
        self.editor.see("insert")
        self._editor_changed()
        return "break"

    def _scroll_editor(self, *args):
        self.editor.yview(*args)
        self.gutter.yview(*args)

    def _editor_changed(self, _event=None):
        self._update_gutter()
        if self._highlight_job:
            self.root.after_cancel(self._highlight_job)
        self._highlight_job = self.root.after(120, self._highlight)

    def _update_gutter(self):
        if not hasattr(self, "editor") or not self.editor.winfo_exists():
            return
        last = int(self.editor.index("end-1c").split(".")[0])
        self.gutter.configure(state="normal")
        self.gutter.delete("1.0", "end")
        self.gutter.insert("1.0", "\n".join(str(number) for number in range(1, last + 1)))
        self.gutter.configure(state="disabled")

    def _highlight(self):
        if not hasattr(self, "editor") or not self.editor.winfo_exists():
            return
        content = self.editor.get("1.0", "end-1c")
        for tag in ("keyword", "string", "comment"):
            self.editor.tag_remove(tag, "1.0", "end")
        for match in re.finditer(r"\b(slice|recipe|serve|on_prep|on_bake|on_plate|on_input|if|then|elif|else|end|repeat|times|while|true|false|none|and|or|not)\b", content):
            self.editor.tag_add("keyword", f"1.0+{match.start()}c", f"1.0+{match.end()}c")
        for match in re.finditer(r"""(["'])(?:\\.|(?!\1).)*?\1""", content):
            self.editor.tag_add("string", f"1.0+{match.start()}c", f"1.0+{match.end()}c")
        for match in re.finditer(r"--[^\n]*", content):
            self.editor.tag_add("comment", f"1.0+{match.start()}c", f"1.0+{match.end()}c")

    def _back_to_hub(self):
        if not self.save():
            return
        self.project.close()
        self.project = None
        self._build_hub()

    def save(self):
        if not self.project:
            return False
        if hasattr(self, "editor") and self.editor.winfo_exists():
            source = self.editor.get("1.0", "end-1c")
        else:
            source = self.project.source
        try:
            self.project.save_source(source)
            self.project.save()
            self._log("Project saved.")
            return True
        except (OSError, CakeArchiveError) as error:
            messagebox.showerror("Save Failed", str(error), parent=self.root)
            return False

    def import_assets(self):
        if not self.project:
            return
        paths = filedialog.askopenfilenames(
            parent=self.root, title="Import images or audio",
            filetypes=(("Supported assets", "*.png *.jpg *.jpeg *.gif *.wav *.mp3 *.ogg"), ("All files", "*.*")),
        )
        for path in paths:
            if os.path.splitext(path)[1].lower() not in ASSET_EXTENSIONS:
                self._log(f"Skipped unsupported asset: {os.path.basename(path)}")
                continue
            try:
                imported = import_asset(self.project, path)
                self._log(f"Imported {imported}")
            except (OSError, CakeArchiveError) as error:
                self._log(str(error), error=True)

    def export(self):
        if not self.project:
            return
        if not self.save():
            return
        name = self.project.metadata.get("name", "CakeGame")
        version = self.project.metadata.get("version", "1.0")
        initial = f"{name}-{version}.cake"
        path = filedialog.asksaveasfilename(
            parent=self.root, title="Export final game", initialfile=initial,
            defaultextension=".cake", filetypes=(("Cake games", "*.cake"),),
        )
        if not path:
            return
        try:
            result = export_game(self.project, path)
            self._log(f"Exported playable game: {result}")
        except (OSError, CakeArchiveError) as error:
            messagebox.showerror("Export Failed", str(error), parent=self.root)

    def bake_run(self):
        if not self.project:
            return
        if not self.save():
            return
        try:
            parse(self.project.source)
        except CakeSyntaxError as error:
            self._log(str(error), error=True)
            return
        if not self.run_callback:
            self._log("Game launcher is unavailable.", error=True)
            return
        try:
            self.run_callback(self.project.path)
            self._log("Game launched.")
        except OSError as error:
            self._log(f"Could not launch game: {error}", error=True)

    def track_game_process(self, process, log_path):
        self.root.after(150, self._poll_game_process, process, log_path, 0)

    def _poll_game_process(self, process, log_path, offset):
        try:
            with open(log_path, encoding="utf-8", errors="replace") as log_file:
                log_file.seek(offset)
                output = log_file.read()
                offset = log_file.tell()
        except OSError:
            output = ""
        for line in output.splitlines():
            self._log(line, error="Error" in line or "Syntax Error" in line)
        exit_code = process.poll()
        if exit_code is None:
            self.root.after(150, self._poll_game_process, process, log_path, offset)
            return
        try:
            os.unlink(log_path)
        except FileNotFoundError:
            pass
        if exit_code:
            self._log(f"Game exited with code {exit_code}.", error=True)

    def associate_files(self):
        try:
            associate_windows_files()
            messagebox.showinfo("File Associations", ".cke and .cake are now associated for this Windows user.", parent=self.root)
        except OSError as error:
            messagebox.showerror("File Associations", str(error), parent=self.root)

    def _log(self, message, error=False):
        if not hasattr(self, "console") or not self.console.winfo_exists():
            return
        self.console.configure(state="normal")
        tag = "error" if error else "normal"
        self.console.insert("end", message.rstrip() + "\n", tag)
        self.console.see("end")
        self.console.configure(state="disabled")
