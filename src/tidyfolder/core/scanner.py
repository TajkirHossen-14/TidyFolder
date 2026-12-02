"""Iterative, cancellable folder scanner built on ``os.scandir``."""

from __future__ import annotations

import fnmatch
import os
import sys
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from tidyfolder.constants import (
    CLOUD_PLACEHOLDER_ATTRIBUTES,
    FILE_ATTRIBUTE_HIDDEN,
    FILE_ATTRIBUTE_REPARSE_POINT,
    FILE_ATTRIBUTE_SYSTEM,
)
from tidyfolder.core.fsutil import attributes_of_stat, has_reparse_flag
from tidyfolder.core.models import FileEntry, SkippedItem
from tidyfolder.core.naming import split_filename

IS_WINDOWS = sys.platform == "win32"


@dataclass(frozen=True, slots=True)
class ScanOptions:
    """Everything the scanner needs; mirrors the relevant UI settings."""

    include_subfolders: bool = False
    max_depth: int = 3
    skip_hidden: bool = True
    skip_shortcuts: bool = True
    ignore_patterns: tuple[str, ...] = ()
    exclude_dirs: frozenset[str] = frozenset()


def _is_hidden(name: str, attributes: int) -> bool:
    if name.startswith("."):
        return True
    return bool(IS_WINDOWS and attributes & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM))


def _is_shortcut(name: str) -> bool:
    return name.casefold().endswith((".lnk", ".url"))


def _birth_ns(st: os.stat_result) -> int | None:
    birth = getattr(st, "st_birthtime", None)
    if birth is None and IS_WINDOWS:
        birth = getattr(st, "st_ctime", None)
    return int(birth * 1_000_000_000) if birth else None


def scan(
    root: Path,
    options: ScanOptions | None = None,
    *,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[int], None] | None = None,
    skipped: list[SkippedItem] | None = None,
) -> Iterator[FileEntry]:
    """Yield files under ``root`` without following links and without recursion."""
    opts = options or ScanOptions()
    root = root.resolve()
    stack: list[tuple[Path, int]] = [(root, 0)]
    seen = 0

    while stack:
        folder, depth = stack.pop()
        try:
            with os.scandir(folder) as handle:
                entries = sorted(handle, key=lambda item: item.name.casefold())
        except OSError as exc:
            if skipped is not None:
                skipped.append(SkippedItem(folder, folder.name, f"Folder could not be read: {exc.strerror or exc}"))
            continue

        subfolders: list[tuple[Path, int]] = []
        for entry in entries:
            if cancel_event is not None and cancel_event.is_set():
                return
            seen += 1
            if on_progress is not None and seen % 200 == 0:
                on_progress(seen)
            try:
                if entry.is_symlink():
                    if skipped is not None:
                        skipped.append(SkippedItem(Path(entry.path), entry.name, "Symbolic links are never followed"))
                    continue
                st = entry.stat(follow_symlinks=False)
                attributes = attributes_of_stat(st)
                if has_reparse_flag(st) or attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                    if skipped is not None:
                        skipped.append(SkippedItem(Path(entry.path), entry.name, "Link or reparse point skipped"))
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if not opts.include_subfolders or depth >= opts.max_depth:
                        continue
                    if opts.skip_hidden and _is_hidden(entry.name, attributes):
                        continue
                    if depth == 0 and opts.exclude_dirs and entry.name.casefold() in opts.exclude_dirs:
                        continue
                    subfolders.append((Path(entry.path), depth + 1))
                    continue
                is_file = entry.is_file(follow_symlinks=False)
            except OSError:
                continue
            if not is_file:
                continue
            name = entry.name
            suffix = split_filename(name)[1].lower()
            hidden = _is_hidden(name, attributes)
            if hidden and opts.skip_hidden:
                if skipped is not None:
                    skipped.append(SkippedItem(Path(entry.path), name, "Hidden file skipped"))
                continue
            if _is_shortcut(name) and opts.skip_shortcuts:
                if skipped is not None:
                    skipped.append(SkippedItem(Path(entry.path), name, "Shortcut left where it is"))
                continue
            if opts.ignore_patterns and any(
                fnmatch.fnmatchcase(name.casefold(), pattern.casefold()) for pattern in opts.ignore_patterns
            ):
                if skipped is not None:
                    skipped.append(SkippedItem(Path(entry.path), name, "Matches an ignore pattern"))
                continue
            yield FileEntry(
                path=Path(entry.path),
                name=name,
                ext=suffix,
                size=int(st.st_size),
                mtime_ns=int(st.st_mtime_ns),
                birth_ns=_birth_ns(st),
                hidden=hidden,
                cloud_placeholder=bool(attributes & CLOUD_PLACEHOLDER_ATTRIBUTES),
            )
        stack.extend(reversed(subfolders))

    if on_progress is not None:
        on_progress(seen)
