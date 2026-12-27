"""Project workspace and ZIP-backed Cake archive utilities."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
import re
import shutil
import tempfile
import zipfile


class CakeArchiveError(ValueError):
    pass


@dataclass
class Project:
    path: str
    workspace: str
    metadata: dict
    temporary: object = None

    @property
    def main_file(self):
        return os.path.join(self.workspace, "main.cke")

    @property
    def source(self):
        try:
            with open(self.main_file, encoding="utf-8") as source_file:
                return source_file.read()
        except OSError as error:
            raise CakeArchiveError(f"Could not read main.cke: {error}") from error

    def save_source(self, source):
        with open(self.main_file, "w", encoding="utf-8", newline="\n") as source_file:
            source_file.write(source)

    def save_metadata(self):
        with open(os.path.join(self.workspace, "project.json"), "w", encoding="utf-8") as metadata_file:
            json.dump(self.metadata, metadata_file, indent=2)
            metadata_file.write("\n")

    def save(self):
        self.save_metadata()
        if self.temporary and os.path.isfile(self.path):
            directory = os.path.dirname(self.path)
            descriptor, temporary_path = tempfile.mkstemp(prefix=".cake-save-", suffix=".cke", dir=directory)
            os.close(descriptor)
            try:
                with zipfile.ZipFile(temporary_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                    _write_project(archive, self.workspace)
                os.replace(temporary_path, self.path)
            finally:
                if os.path.exists(temporary_path):
                    os.unlink(temporary_path)

    def close(self):
        if self.temporary:
            self.temporary.cleanup()
            self.temporary = None


def _safe_filename(value, fallback="CakeProject"):
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", str(value)).strip("-_")
    return safe or fallback


def create_project(parent, name, version="0.1.0", mode="Code Only"):
    name = str(name).strip()
    version = str(version).strip()
    if not name:
        raise CakeArchiveError("Project name cannot be empty")
    if not version:
        raise CakeArchiveError("Project version cannot be empty")
    folder = os.path.join(os.path.abspath(parent), _safe_filename(name) + ".cke")
    if os.path.exists(folder):
        raise CakeArchiveError(f"Project already exists: {folder}")
    os.makedirs(os.path.join(folder, "assets"))
    metadata = {
        "name": name,
        "version": version,
        "editor_mode": mode,
        "window": {"title": name, "width": 800, "height": 600, "fps": 60},
    }
    project = Project(folder, folder, metadata)
    project.save_metadata()
    project.save_source("-- Welcome to Cake!\non_prep\n    window.open(\"" + name.replace('"', "") + "\", 800, 600, 60)\nend\n")
    return project


def _zip_member_path(name):
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise CakeArchiveError(f"Unsafe archive path: {name}")
    parts = normalized.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise CakeArchiveError(f"Unsafe archive path: {name}")
    return normalized


def _unpack(source, target):
    with zipfile.ZipFile(source) as archive:
        members = []
        for info in archive.infolist():
            safe_name = _zip_member_path(info.filename.rstrip("/")) if info.filename.rstrip("/") else ""
            if not safe_name:
                continue
            destination = os.path.realpath(os.path.join(target, *safe_name.split("/")))
            if os.path.commonpath((os.path.realpath(target), destination)) != os.path.realpath(target):
                raise CakeArchiveError(f"Unsafe archive path: {info.filename}")
            members.append((info, destination, safe_name))
        for info, destination, safe_name in members:
            if info.is_dir():
                os.makedirs(destination, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(destination), exist_ok=True)
                with archive.open(info) as input_file, open(destination, "wb") as output_file:
                    shutil.copyfileobj(input_file, output_file)


def open_project(path):
    path = os.path.abspath(path)
    temporary = None
    if os.path.isdir(path):
        workspace = path
    elif os.path.isfile(path) and path.lower().endswith(".cke"):
        temporary = tempfile.TemporaryDirectory(prefix="cake-project-")
        workspace = temporary.name
        try:
            _unpack(path, workspace)
        except (zipfile.BadZipFile, OSError, CakeArchiveError) as error:
            temporary.cleanup()
            raise CakeArchiveError(f"Could not open project archive: {error}") from error
    else:
        raise CakeArchiveError("Choose a project folder or a ZIP-backed .cke file")
    metadata_path = os.path.join(workspace, "project.json")
    try:
        with open(metadata_path, encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
    except (OSError, json.JSONDecodeError) as error:
        if temporary:
            temporary.cleanup()
        raise CakeArchiveError(f"Project is missing valid project.json: {error}") from error
    if not os.path.isfile(os.path.join(workspace, "main.cke")):
        if temporary:
            temporary.cleanup()
        raise CakeArchiveError("Project is missing main.cke")
    return Project(path, workspace, metadata, temporary)


def import_asset(project, source_path):
    if not os.path.isfile(source_path):
        raise CakeArchiveError(f"Asset does not exist: {source_path}")
    assets_dir = os.path.join(project.workspace, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    destination = os.path.join(assets_dir, os.path.basename(source_path))
    if os.path.abspath(source_path) != os.path.abspath(destination):
        shutil.copy2(source_path, destination)
    return os.path.relpath(destination, project.workspace).replace(os.sep, "/")


def _write_project(archive, workspace):
    for current, directories, files in os.walk(workspace):
        directories[:] = sorted(d for d in directories if d not in ("__pycache__",))
        for filename in sorted(files):
            path = os.path.join(current, filename)
            relative = os.path.relpath(path, workspace).replace(os.sep, "/")
            archive.write(path, relative)


def export_game(project, output_path=None):
    if not os.path.isfile(project.main_file):
        raise CakeArchiveError("Project is missing main.cke")
    name = _safe_filename(project.metadata.get("name", "CakeGame"))
    version = re.sub(r"[^A-Za-z0-9._-]+", "-", str(project.metadata.get("version", "1.0"))).strip("._-") or "1.0"
    default_name = f"{name}-{version}.cake"
    output_path = os.path.abspath(output_path or os.path.join(os.path.dirname(project.path), default_name))
    if os.path.isdir(project.path) and os.path.realpath(output_path).startswith(os.path.realpath(project.workspace) + os.sep):
        raise CakeArchiveError("Export destination cannot be inside the project workspace")
    project.save_metadata()
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        _write_project(archive, project.workspace)
    return output_path


@contextmanager
def extracted_game(path):
    temporary = tempfile.TemporaryDirectory(prefix="cake-game-")
    try:
        try:
            _unpack(os.path.abspath(path), temporary.name)
        except (zipfile.BadZipFile, OSError, CakeArchiveError) as error:
            raise CakeArchiveError(f"Could not open exported game: {error}") from error
        metadata_path = os.path.join(temporary.name, "project.json")
        try:
            with open(metadata_path, encoding="utf-8") as metadata_file:
                metadata = json.load(metadata_file)
        except (OSError, json.JSONDecodeError) as error:
            raise CakeArchiveError(f"Game archive is missing valid project.json: {error}") from error
        source_path = os.path.join(temporary.name, "main.cke")
        if not os.path.isfile(source_path):
            raise CakeArchiveError("Game archive is missing main.cke")
        with open(source_path, encoding="utf-8") as source_file:
            source = source_file.read()
        yield temporary.name, metadata, source
    finally:
        temporary.cleanup()


def associate_windows_files(executable=None):
    """Associate .cke and .cake for the current Windows user (no admin required)."""
    if os.name != "nt":
        raise OSError("File association is only available on Windows")
    import sys
    import winreg

    if executable:
        executable = os.path.abspath(executable)
        command_template = f'"{executable}" "%1"'
    elif getattr(sys, "frozen", False):
        command_template = f'"{os.path.abspath(sys.executable)}" "%1"'
    else:
        launcher = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
        command_template = f'"{os.path.abspath(sys.executable)}" "{launcher}" "%1"'
    for extension, description in ((".cke", "Cake Engine Project"), (".cake", "Cake Engine Game")):
        prog_id = "CakeEngine" + extension[1:].capitalize()
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{extension}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, prog_id)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{prog_id}\shell\open\command") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command_template)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{prog_id}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, description)
