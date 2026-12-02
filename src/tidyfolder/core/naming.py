"""Conflict-free destination names and the only function allowed to move files."""

from __future__ import annotations

import errno
import os
import re
from pathlib import Path

from tidyfolder.core.fsutil import IS_WINDOWS, key, long_path

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = re.compile(
    r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])$",
    re.IGNORECASE,
)

COMPOUND_SUFFIXES: tuple[str, ...] = (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst")


def is_reserved_name(name: str) -> bool:
    """Windows device names are invalid even with an extension."""
    stem = name.split(".", 1)[0]
    return bool(_RESERVED.match(stem.strip()))


def sanitize_segment(segment: str, *, max_length: int = 100) -> str:
    """Make one folder name safe and portable, or raise ``ValueError``."""
    text = _INVALID_CHARS.sub("", segment).strip().rstrip(". ")
    if not text or text in {".", ".."}:
        raise ValueError(f"Invalid folder name: {segment!r}")
    if is_reserved_name(text):
        raise ValueError(f"Reserved folder name: {segment!r}")
    return text[:max_length].rstrip(". ")


def split_filename(name: str) -> tuple[str, str]:
    """Split ``report.tar.gz`` into ``("report", ".tar.gz")``."""
    lowered = name.lower()
    for suffix in COMPOUND_SUFFIXES:
        if lowered.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)], name[-len(suffix) :]
    stem, dot, suffix = name.rpartition(".")
    if not dot or not stem:
        return name, ""
    return stem, "." + suffix


def numbered_name(name: str, number: int) -> str:
    stem, suffix = split_filename(name)
    return f"{stem} ({number}){suffix}"


def unique_name(name: str, taken: set[str]) -> str:
    """Return ``name`` or ``name (n)`` not present in ``taken`` (case-folded keys)."""
    if key(name) not in taken:
        return name
    number = 1
    while True:
        candidate = numbered_name(name, number)
        if key(candidate) not in taken:
            return candidate
        number += 1


def restored_name(name: str) -> str:
    stem, suffix = split_filename(name)
    return f"{stem} (restored){suffix}"


def safe_move(src: Path, dst: Path) -> None:
    """Move ``src`` to ``dst`` without ever overwriting an existing file.

    On Windows ``os.rename`` fails with ``FileExistsError`` when *dst* exists.
    On POSIX the destination is checked immediately before the rename, which
    leaves a tiny race that is documented in ``docs/DECISIONS.md``.
    """
    if src == dst:
        return
    if IS_WINDOWS:
        os.rename(long_path(src), long_path(dst))
        return
    if os.path.lexists(dst):
        raise FileExistsError(errno.EEXIST, "Destination already exists", str(dst))
    os.rename(src, dst)
