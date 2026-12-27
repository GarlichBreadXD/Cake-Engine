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


MODES = ("Code Only", "2D Grid", "Hybrid")
ASSET_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".wav", ".mp3", ".ogg")


class CakeEditor:
    def __init__(self, root, run_callback=None):
        self.root = root
        self.run_callback = run_callback
        self.project = None
        self.mode = tk.StringVar(value="Code Only")
        self._scene_counter = 0
        self._highlight_job = None
        self.root.title("Cake Engine - Project Hub")
        self.root.geometry("1100x740")
        self._build_hub()

    def _build_hub(self):
        for child in self.root.winfo_children():
            child.destroy()
        self.root.title("Cake Engine - Project Hub")
        container = ttk.Frame(self.root, padding=28)
        container.pack(fill="both", expand=True)
        ttk.Label(container, text="Cake Engine", font=("TkDefaultFont", 28, "bold")).pack(anchor="w")
        ttk.Label(container, text="A small 2D engine, baked with Cake.", font=("TkDefaultFont", 12)).pack(anchor="w", pady=(2, 28))
        ttk.Button(container, text="Create New Project", command=self.create_new).pack(fill="x", pady=5)
        ttk.Button(container, text="Open Existing .cke Project", command=self.open_file).pack(fill="x", pady=5)
        ttk.Button(container, text="Open Project Folder", command=self.open_folder).pack(fill="x", pady=5)
        ttk.Button(container, text="Associate .cke & .cake Files on Windows", command=self.associate_files).pack(fill="x", pady=(22, 5))
        ttk.Label(container, text="Projects are editable .cke folders or ZIP archives; exported .cake files are playable packages.").pack(anchor="w", pady=(20, 0))

    def create_new(self):
        name = simpledialog.askstring("New Project", "Project name:", parent=self.root)
        if name is None:
            return
        version = simpledialog.askstring("New Project", "Version:", initialvalue="0.1.0", parent=self.root)
        if version is None:
            return
        mode = simpledialog.askstring("New Project", "Editor mode (Code Only, 2D Grid, Hybrid):", initialvalue="Code Only", parent=self.root)
        if mode is None:
            return
        mode = next((choice for choice in MODES if choice.lower() == mode.strip().lower()), None)
        if not mode:
            messagebox.showerror("Invalid Mode", "Choose Code Only, 2D Grid, or Hybrid.", parent=self.root)
            return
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
        self.mode.set(project.metadata.get("editor_mode", "Code Only"))
        self._build_workspace()

    def _build_workspace(self):
        for child in self.root.winfo_children():
            child.destroy()
        name = self.project.metadata.get("name", "Cake Project")
        self.root.title(f"Cake Engine - {name}")
        toolbar = ttk.Frame(self.root, padding=(8, 6))
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Hub", command=self._back_to_hub).pack(side="left")
        ttk.Button(toolbar, text="Save", command=self.save).pack(side="left", padx=(8, 0))
        ttk.Button(toolbar, text="Import Assets", command=self.import_assets).pack(side="left", padx=8)
        ttk.Button(toolbar, text="Export Final Product", command=self.export).pack(side="left")
        ttk.Button(toolbar, text="Bake & Run  F5", command=self.bake_run).pack(side="left", padx=8)
        ttk.Label(toolbar, text="Mode").pack(side="left", padx=(12, 4))
        selector = ttk.Combobox(toolbar, textvariable=self.mode, values=MODES, width=12, state="readonly")
        selector.pack(side="left")
        selector.bind("<<ComboboxSelected>>", self._mode_changed)

        self.body = ttk.Panedwindow(self.root, orient="horizontal")
        self.body.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.scene_frame = ttk.Frame(self.body)
        self.editor_frame = ttk.Frame(self.body)
        if self.mode.get() in ("2D Grid", "Hybrid"):
            self.body.add(self.scene_frame, weight=2)
            self._build_scene()
        if self.mode.get() in ("Code Only", "Hybrid"):
            self.body.add(self.editor_frame, weight=3)
            self._build_editor()
        console_frame = ttk.LabelFrame(self.root, text="Console / Diagnostics", padding=5)
        console_frame.pack(fill="x", padx=8, pady=(0, 8))
        self.console = tk.Text(console_frame, height=6, state="disabled", wrap="word", background="#171923", foreground="#e4e4ed")
        self.console.pack(fill="x")
        self.console.tag_configure("error", foreground="#ff8a80")

    def _build_editor(self):
        outer = ttk.Frame(self.editor_frame)
        outer.pack(fill="both", expand=True)
        self.gutter = tk.Text(outer, width=5, padx=4, takefocus=0, state="disabled", background="#272936", foreground="#999bad", wrap="none")
        self.gutter.pack(side="left", fill="y")
        self.editor = tk.Text(outer, undo=True, wrap="none", background="#1e2030", foreground="#e4e4ed", insertbackground="white")
        self.editor.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(outer, orient="vertical", command=self._scroll_editor)
        scroll.pack(side="right", fill="y")
        self.editor.configure(yscrollcommand=scroll.set)
        self.editor.tag_configure("keyword", foreground="#e7a6ff")
        self.editor.tag_configure("string", foreground="#b8d994")
        self.editor.tag_configure("comment", foreground="#7f879e")
        self.editor.insert("1.0", self.project.source)
        self.editor.bind("<KeyRelease>", self._editor_changed)
        self.editor.bind("<F5>", lambda _event: self.bake_run())
        self._update_gutter()
        self._highlight()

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

    def _build_scene(self):
        top = ttk.Frame(self.scene_frame, padding=5)
        top.pack(fill="x")
        ttk.Label(top, text="Scene grid - drag an image or click to place").pack(side="left")
        self.scene_layer = tk.StringVar(value="0")
        self.scene_tag = tk.StringVar(value="")
        self.scene_solid = tk.BooleanVar(value=False)
        ttk.Label(top, text="Layer").pack(side="left", padx=(10, 2))
        ttk.Entry(top, textvariable=self.scene_layer, width=4).pack(side="left")
        ttk.Checkbutton(top, text="Solid", variable=self.scene_solid).pack(side="left", padx=5)
        ttk.Label(top, text="Tag").pack(side="left", padx=(4, 2))
        ttk.Entry(top, textvariable=self.scene_tag, width=10).pack(side="left")
        self.asset_choice = tk.StringVar(value="")
        self.asset_picker = ttk.Combobox(top, textvariable=self.asset_choice, state="readonly", width=24)
        self.asset_picker.pack(side="right")
        self._refresh_assets()
        scene_body = ttk.Panedwindow(self.scene_frame, orient="horizontal")
        scene_body.pack(fill="both", expand=True)
        palette = ttk.Frame(scene_body, padding=4)
        scene_body.add(palette, weight=0)
        ttk.Label(palette, text="Image assets").pack(anchor="w")
        self.asset_list = tk.Listbox(palette, width=20, exportselection=False, background="#1e2030", foreground="#e4e4ed")
        self.asset_list.pack(fill="y", expand=True)
        self.asset_list.bind("<ButtonPress-1>", self._start_scene_drag)
        self.asset_list.bind("<ButtonRelease-1>", self._finish_scene_drag)
        self.scene = tk.Canvas(scene_body, background="#24283a", highlightthickness=0)
        scene_body.add(self.scene, weight=1)
        self.scene.bind("<Configure>", lambda _event: self._draw_grid())
        self.scene.bind("<Button-1>", self._place_scene_sprite)
        ttk.Label(self.scene_frame, text="Scene placements are generated as ordinary Cake code.", padding=5).pack(anchor="w")
        self._draw_grid()
        self._sync_scene_from_source()

    def _refresh_assets(self):
        if not hasattr(self, "asset_picker") or not self.asset_picker.winfo_exists():
            return
        asset_dir = os.path.join(self.project.workspace, "assets")
        try:
            assets = sorted(name for name in os.listdir(asset_dir) if os.path.splitext(name)[1].lower() in ASSET_EXTENSIONS[:4])
        except OSError:
            assets = []
        self.asset_picker["values"] = assets
        if assets and self.asset_choice.get() not in assets:
            self.asset_choice.set(assets[0])
        if hasattr(self, "asset_list") and self.asset_list.winfo_exists():
            self.asset_list.delete(0, "end")
            for asset in assets:
                self.asset_list.insert("end", asset)

    def _start_scene_drag(self, event):
        index = self.asset_list.nearest(event.y)
        if index < 0 or index >= self.asset_list.size():
            return
        filename = self.asset_list.get(index)
        self.asset_list.selection_clear(0, "end")
        self.asset_list.selection_set(index)
        self.asset_choice.set(filename)
        self._scene_drag_asset = filename

    def _finish_scene_drag(self, _event):
        filename = getattr(self, "_scene_drag_asset", None)
        self._scene_drag_asset = None
        if not filename:
            return
        pointer_x, pointer_y = self.root.winfo_pointerxy()
        x = pointer_x - self.scene.winfo_rootx()
        y = pointer_y - self.scene.winfo_rooty()
        if 0 <= x < self.scene.winfo_width() and 0 <= y < self.scene.winfo_height():
            self._place_asset_at(filename, x, y)

    def _draw_grid(self):
        if not hasattr(self, "scene") or not self.scene.winfo_exists():
            return
        self.scene.delete("grid")
        width, height = self.scene.winfo_width(), self.scene.winfo_height()
        for x in range(0, width, 32):
            self.scene.create_line(x, 0, x, height, fill="#353a50", tags="grid")
        for y in range(0, height, 32):
            self.scene.create_line(0, y, width, y, fill="#353a50", tags="grid")
        self.scene.tag_lower("grid")

    def _place_scene_sprite(self, event):
        filename = self.asset_choice.get()
        if not filename:
            self._log("Import an image asset before placing a sprite.")
            return
        self._place_asset_at(filename, event.x, event.y)

    def _place_asset_at(self, filename, screen_x, screen_y):
        try:
            layer = int(self.scene_layer.get()) if hasattr(self, "scene_layer") else 0
        except ValueError:
            self._log("Scene layer must be an integer.", error=True)
            return
        x, y = (screen_x // 32) * 32, (screen_y // 32) * 32
        self._scene_counter += 1
        variable = f"scene_sprite_{self._scene_counter}"
        asset = ("assets/" + filename).replace("\\", "/")
        solid = self.scene_solid.get() if hasattr(self, "scene_solid") else False
        tag = self.scene_tag.get() if hasattr(self, "scene_tag") else ""
        snippet = (
            f"slice {variable} = sprite.create({json.dumps(asset)}, {x}, {y}, 32, 32)\n"
            f"{variable}.layer = {layer}\n"
            f"{variable}.solid = {'true' if solid else 'false'}\n"
            f"{variable}.tag = {json.dumps(tag)}"
        )
        if hasattr(self, "editor") and self.editor.winfo_exists():
            source = self.editor.get("1.0", "end-1c")
            self.editor.insert("end-1c", "\n" + snippet + "\n")
            self._editor_changed()
        else:
            self.project.save_source(self.project.source.rstrip() + "\n" + snippet + "\n")
        self.scene.create_rectangle(x, y, x + 32, y + 32, outline="#f3bd70", tags="placed")
        self.scene.create_text(x + 16, y + 16, text=filename[:5], fill="#f3bd70", tags="placed")
        self._log(f"Placed {filename} at ({x}, {y})")

    def _sync_scene_from_source(self):
        if not hasattr(self, "scene") or not self.scene.winfo_exists():
            return
        source = self.editor.get("1.0", "end-1c") if hasattr(self, "editor") and self.editor.winfo_exists() else self.project.source
        pattern = r'slice scene_sprite_(\d+) = sprite\.create\("((?:\\.|[^"\\])*)",\s*(\d+),\s*(\d+),\s*\d+,\s*\d+\)'
        for match in re.finditer(pattern, source):
            self._scene_counter = max(self._scene_counter, int(match.group(1)))
            filename = json.loads('"' + match.group(2) + '"').removeprefix("assets/")
            x, y = int(match.group(3)), int(match.group(4))
            self.scene.create_rectangle(x, y, x + 32, y + 32, outline="#f3bd70", tags="placed")
            self.scene.create_text(x + 16, y + 16, text=filename[:5], fill="#f3bd70", tags="placed")

    def _mode_changed(self, _event=None):
        if not self.save():
            return
        self.project.metadata["editor_mode"] = self.mode.get()
        self._build_workspace()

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
        self.project.metadata["editor_mode"] = self.mode.get()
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
        self._refresh_assets()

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
