"""Where settings, journals and logs live (with portable mode support)."""

from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

from tidyfolder.constants import DATA_DIR_ENV, JOURNAL_DIRNAME, LOG_DIRNAME, PORTABLE_FLAG, SETTINGS_FILENAME


def _portable_roots() -> tuple[Path, ...]:
    roots: list[Path] = []
    with contextlib.suppress(OSError):
        roots.append(Path(sys.executable).resolve().parent)
    with contextlib.suppress(IndexError, OSError):
        roots.append(Path(__file__).resolve().parents[3])
    return tuple(roots)


def portable_dir() -> Path | None:
    """Return the folder holding ``portable.flag``, if the app is portable."""
    for root in _portable_roots():
        if (root / PORTABLE_FLAG).is_file():
            return root
    return None


def resolve_data_dir(qt_data_dir: str | Path | None = None) -> Path:
    """Resolve the data directory in this order: env var, portable, Qt, platform default."""
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override).expanduser()
    portable = portable_dir()
    if portable is not None:
        return portable / "tidyfolder-data"
    if qt_data_dir:
        return Path(qt_data_dir)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        return Path(base) / "TidyFolder" if base else Path.home() / "TidyFolder"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TidyFolder"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "tidyfolder"


def ensure_data_dirs(data_dir: Path) -> None:
    (Path(data_dir) / JOURNAL_DIRNAME).mkdir(parents=True, exist_ok=True)
    (Path(data_dir) / LOG_DIRNAME).mkdir(parents=True, exist_ok=True)


def settings_path(data_dir: Path) -> Path:
    return Path(data_dir) / SETTINGS_FILENAME


def journal_dir(data_dir: Path) -> Path:
    return Path(data_dir) / JOURNAL_DIRNAME


def log_dir(data_dir: Path) -> Path:
    return Path(data_dir) / LOG_DIRNAME
