"""Small, dependency-free helpers around the operating system."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

from tidyfolder.constants import CLOUD_PLACEHOLDER_ATTRIBUTES

IS_WINDOWS = sys.platform == "win32"
CASEFOLD = IS_WINDOWS or sys.platform == "darwin"


def file_attributes(path: Path) -> int:
    """Return Windows file attributes, or 0 on POSIX."""
    try:
        return int(getattr(os.stat(path), "st_file_attributes", 0))
    except OSError:
        return 0


def attributes_of_stat(st: os.stat_result) -> int:
    return int(getattr(st, "st_file_attributes", 0))


def is_cloud_placeholder(path: Path) -> bool:
    """True for OneDrive/Files-On-Demand placeholders whose data is not local."""
    return bool(file_attributes(path) & CLOUD_PLACEHOLDER_ATTRIBUTES)


def has_reparse_flag(st: os.stat_result) -> bool:
    return bool(attributes_of_stat(st) & 0x400)


def key(name: str) -> str:
    """Normalize a path/name for collision checks (case-insensitive where needed)."""
    return name.casefold() if CASEFOLD else name


def long_path(path: Path) -> str:
    """Return a string usable with Win32 APIs beyond MAX_PATH where possible."""
    text = str(path)
    if IS_WINDOWS and len(text) >= 240 and not text.startswith("\\\\?\\"):
        absolute = os.path.abspath(text)
        if absolute.startswith("\\\\"):
            return "\\\\?\\UNC\\" + absolute[2:]
        return "\\\\?\\" + absolute
    return text


def sha256_file(path: Path, *, limit: int | None = None, chunk_size: int = 1024 * 1024) -> str:
    """Hash a file (optionally only its first ``limit`` bytes)."""
    digest = hashlib.sha256()
    remaining = limit
    with open(long_path(path), "rb", buffering=0) as handle:
        while True:
            want = chunk_size if remaining is None else min(chunk_size, remaining)
            if want <= 0:
                break
            block = handle.read(want)
            if not block:
                break
            digest.update(block)
            if remaining is not None:
                remaining -= len(block)
    return digest.hexdigest()


def can_open_for_read(path: Path) -> bool:
    try:
        with open(long_path(path), "rb"):
            return True
    except OSError:
        return False


def same_file(first: Path, second: Path) -> bool:
    try:
        return os.path.samefile(first, second)
    except OSError:
        return key(str(first)) == key(str(second))


def is_relative_to(path: Path, parent: Path) -> bool:
    """Case-aware ``Path.is_relative_to`` that never raises."""
    try:
        path.relative_to(parent)
    except ValueError:
        if CASEFOLD:
            return key(str(path)).startswith(key(str(parent)).rstrip("\\/") + os.sep)
        return False
    return True


def same_path(first: Path, second: Path) -> bool:
    return key(str(first)) == key(str(second))


def ensure_absolute(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path.absolute()
