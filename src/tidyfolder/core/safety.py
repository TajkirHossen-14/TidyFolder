"""Folder safety guard: BLOCK the dangerous places, WARN about the risky ones."""

from __future__ import annotations

import contextlib
import os
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from tidyfolder.constants import DEFAULT_MAX_FILES_WARN
from tidyfolder.core.fsutil import is_relative_to, key

IS_WINDOWS = sys.platform == "win32"


class SafetyLevel(StrEnum):
    OK = "ok"
    WARN = "warn"
    BLOCK = "block"


@dataclass(frozen=True, slots=True)
class SafetyReport:
    """Result of checking one folder; ``reasons`` are already user-facing."""

    level: SafetyLevel
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def blocked(self) -> bool:
        return self.level is SafetyLevel.BLOCK

    @property
    def needs_acknowledgement(self) -> bool:
        return self.level is SafetyLevel.WARN


PROJECT_MARKERS = (
    ".git",
    ".hg",
    ".svn",
    "pyproject.toml",
    "requirements.txt",
    "package.json",
    "package-lock.json",
    "pom.xml",
    "build.gradle",
    "Cargo.toml",
    "go.mod",
    "composer.json",
    "CMakeLists.txt",
    "Makefile",
    "manage.py",
    "node_modules",
    ".venv",
)

CLOUD_FOLDER_NAMES = ("onedrive", "dropbox", "google drive", "google drive file stream", "icloud drive", "sharepoint")


def _system_env_folders() -> tuple[Path, ...]:
    folders: list[Path] = []
    for env in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        value = os.environ.get(env)
        if value:
            folders.append(Path(value))
    system_root = os.environ.get("SYSTEMROOT")
    if system_root:
        folders.append(Path(system_root) / "System32")
    return tuple(folders)


def _blocked_paths() -> tuple[Path, ...]:
    blocked: list[Path] = []
    home = Path.home()
    if IS_WINDOWS:
        blocked.extend(_system_env_folders())
        for env in ("LOCALAPPDATA", "APPDATA"):
            value = os.environ.get(env)
            if value:
                blocked.append(Path(value))
    else:
        for raw in ("/usr", "/bin", "/sbin", "/etc", "/var", "/System", "/Library", "/boot", "/dev", "/proc", "/sys"):
            blocked.append(Path(raw))
    blocked.append(home)
    return tuple(blocked)


def _is_drive_root(path: Path) -> bool:
    if path.parent == path:
        return True
    text = str(path).rstrip(os.sep)
    return bool(path.drive and path.drive.rstrip(os.sep) == text)


def _own_folders() -> tuple[Path, ...]:
    folders: list[Path] = []
    with contextlib.suppress(OSError):
        folders.append(Path(sys.executable).resolve().parent)
    try:
        import tidyfolder

        folders.append(Path(tidyfolder.__file__).resolve().parents[2])
    except (ImportError, OSError, IndexError):
        pass
    return tuple(folders)


def _same_or_inside(path: Path, parent: Path) -> bool:
    if key(str(path)) == key(str(parent)):
        return True
    return is_relative_to(path, parent)


def _inside_system_tree(path: Path) -> Path | None:
    """Windows system trees are blocked recursively, except under the temp directory."""
    if not IS_WINDOWS:
        return None
    local = os.environ.get("LOCALAPPDATA")
    temp_root = Path(local) / "Temp" if local else None
    if temp_root is not None and _same_or_inside(path, temp_root):
        return None
    for root in _system_env_folders():
        if _same_or_inside(path, root):
            return root
    return None


def _looks_like_project(path: Path) -> str | None:
    try:
        names = [entry.name for entry in os.scandir(path)]
    except OSError:
        return None
    lowered = {name.casefold() for name in names}
    for marker in PROJECT_MARKERS:
        if marker.casefold() in lowered:
            return marker
    if any(name.casefold().endswith(".sln") for name in names):
        return "*.sln"
    return None


def _cloud_sync_name(path: Path) -> str | None:
    for part in path.parts:
        if part.casefold() in CLOUD_FOLDER_NAMES:
            return part
    onedrive = os.environ.get("ONEDRIVE") or os.environ.get("ONEDRIVECONSUMER")
    if onedrive and _same_or_inside(path, Path(onedrive)):
        return Path(onedrive).name
    return None


def _count_files(root: Path, limit: int) -> int:
    found = 0
    stack = [root]
    while stack and found <= limit:
        current = stack.pop()
        try:
            with os.scandir(current) as handle:
                for entry in handle:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            found += 1
                            if found > limit:
                                return found
                    except OSError:
                        continue
        except OSError:
            continue
    return found


def is_unc_path(path: Path) -> bool:
    text = str(path)
    return text.startswith("\\\\") or text.startswith("//")


def _is_network_path(path: Path) -> bool:
    if is_unc_path(path):
        return True
    if not IS_WINDOWS:
        return False
    try:
        import ctypes

        drive = os.path.splitdrive(str(path))[0]
        if not drive:
            return False
        root = drive + os.sep
        return bool(ctypes.windll.kernel32.GetDriveTypeW(root) == 4)
    except (AttributeError, OSError, ValueError):
        return False


def check_folder(
    path: Path,
    *,
    data_dir: Path | None = None,
    max_files: int = DEFAULT_MAX_FILES_WARN,
    count_files: bool = True,
) -> SafetyReport:
    """Classify ``path`` before it is offered to the user."""
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        return SafetyReport(SafetyLevel.BLOCK, ("This folder cannot be accessed.",))
    if not resolved.exists():
        return SafetyReport(SafetyLevel.BLOCK, ("This folder does not exist any more.",))
    if not resolved.is_dir():
        return SafetyReport(SafetyLevel.BLOCK, ("This path is a file, not a folder.",))

    blocks: list[str] = []
    if _is_drive_root(resolved):
        blocks.append("This is a drive root. Choose a folder inside it instead.")
    for blocked in _blocked_paths():
        if key(str(resolved)) == key(str(blocked)):
            blocks.append(f"This system folder is never reorganized: {blocked}")
    system_root = _inside_system_tree(resolved)
    if system_root is not None:
        blocks.append(f"This system folder is never reorganized: {system_root}")
    for own in _own_folders():
        if key(str(resolved)) == key(str(own)):
            blocks.append("This folder holds the app installation itself.")
    if data_dir is not None:
        try:
            data_resolved = data_dir.resolve()
        except OSError:
            data_resolved = data_dir
        if _same_or_inside(resolved, data_resolved):
            blocks.append("This is the TidyFolder data folder.")
    if blocks:
        return SafetyReport(SafetyLevel.BLOCK, tuple(dict.fromkeys(blocks)))

    warnings: list[str] = []
    marker = _looks_like_project(resolved)
    if marker:
        warnings.append(f"This looks like a project folder (found {marker}).")
    cloud = _cloud_sync_name(resolved)
    if cloud:
        warnings.append(f"This folder is synced by {cloud}.")
    network = _is_network_path(resolved)
    if network:
        warnings.append("This folder is on a network drive, so moves may be slower.")
    if count_files and not network:
        count = _count_files(resolved, max_files)
        if count > max_files:
            warnings.append(f"This folder contains more than {max_files:,} files.")

    level = SafetyLevel.WARN if warnings else SafetyLevel.OK
    return SafetyReport(level, (), tuple(warnings))
