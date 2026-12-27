"""Cake Engine launcher and exported-game entry point."""

import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox

from cake_archive import CakeArchiveError, extracted_game, open_project
from cake_editor import CakeEditor
from cake_lexer import CakeSyntaxError
from cake_runtime import CakeInterpreter, EngineRuntime


def _run_game(workspace, source, metadata=None, output=None):
    runtime = EngineRuntime(workspace=workspace, output=output)
    settings = (metadata or {}).get("window", {})
    if settings:
        runtime.window_open(
            settings.get("title", (metadata or {}).get("name", "Cake Game")),
            settings.get("width", 800),
            settings.get("height", 600),
            settings.get("fps", 60),
        )
    interpreter = CakeInterpreter(source, runtime=runtime, workspace=workspace, output=output)
    interpreter.execute()
    runtime.run(interpreter)


def run_cake_archive(path, output=None):
    with extracted_game(path) as (workspace, metadata, source):
        _run_game(workspace, source, metadata, output)


def run_project(path, output=None):
    project = open_project(path)
    try:
        _run_game(project.workspace, project.source, project.metadata, output)
    finally:
        project.close()


def _launch_editor(path=None):
    root = tk.Tk()

    def run_callback(project_path):
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--run", project_path]
        else:
            command = [sys.executable, os.path.abspath(__file__), "--run", project_path]
        descriptor, log_path = tempfile.mkstemp(prefix="cake-engine-", suffix=".log")
        os.close(descriptor)
        command.extend(("--log-file", log_path))
        try:
            process = subprocess.Popen(
                command, cwd=os.path.dirname(os.path.abspath(__file__)),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError:
            os.unlink(log_path)
            raise
        editor.track_game_process(process, log_path)

    editor = CakeEditor(root, run_callback=run_callback)
    if path:
        editor._open(path)
    root.mainloop()


def main(arguments=None):
    arguments = list(sys.argv[1:] if arguments is None else arguments)
    if arguments and arguments[0] == "--run":
        if len(arguments) not in (2, 4) or (len(arguments) == 4 and arguments[2] != "--log-file"):
            if sys.stderr:
                print("Usage: CakeEngine --run <project.cke|game.cake> [--log-file <path>]", file=sys.stderr)
            return 2
        path = arguments[1]
        log_path = arguments[3] if len(arguments) == 4 else None

        def output(*values):
            text = " ".join(str(value) for value in values)
            if log_path:
                with open(log_path, "a", encoding="utf-8") as log_file:
                    log_file.write(text + "\n")
                    log_file.flush()
            elif sys.stdout:
                print(text)

        try:
            if path.lower().endswith(".cake"):
                run_cake_archive(path, output)
            else:
                run_project(path, output)
        except (CakeArchiveError, CakeSyntaxError, OSError, RuntimeError) as error:
            output(error)
            return 1
        return 0
    if arguments and arguments[0].lower().endswith(".cake"):
        try:
            run_cake_archive(arguments[0])
        except (CakeArchiveError, CakeSyntaxError, OSError, RuntimeError) as error:
            try:
                root = tk.Tk()
                root.withdraw()
                messagebox.showerror("Cake Engine", str(error), parent=root)
                root.destroy()
            except tk.TclError:
                if sys.stderr:
                    print(error, file=sys.stderr)
            return 1
        return 0
    project_path = arguments[0] if arguments and arguments[0].lower().endswith(".cke") else None
    try:
        _launch_editor(project_path)
    except tk.TclError as error:
        print(f"Cake Engine could not open its desktop interface: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
