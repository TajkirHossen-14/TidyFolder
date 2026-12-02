"""Duplicate finder: size, then a 64 KiB prefix, then a full SHA-256."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from tidyfolder.core.fsutil import is_cloud_placeholder, long_path, sha256_file
from tidyfolder.core.models import FailureInfo

PARTIAL_LIMIT = 64 * 1024


@dataclass(frozen=True, slots=True)
class DuplicateGroup:
    """Two or more files with identical content."""

    size: int
    digest: str
    files: tuple[Path, ...]

    @property
    def wasted_bytes(self) -> int:
        return self.size * (len(self.files) - 1)

    @property
    def copies(self) -> int:
        return len(self.files)


@dataclass(slots=True)
class DuplicateScanResult:
    groups: list[DuplicateGroup] = field(default_factory=list)
    cancelled: bool = False
    examined: int = 0
    hashed: int = 0
    skipped: int = 0


def _walk_files(
    root: Path,
    recursive: bool,
    cancel_event: threading.Event | None,
    result: DuplicateScanResult,
) -> Iterator[Path]:
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as handle:
                entries = sorted(handle, key=lambda item: item.name.casefold())
        except OSError:
            continue
        subfolders: list[Path] = []
        for entry in entries:
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                return
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if recursive:
                        subfolders.append(Path(entry.path))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
            except OSError:
                continue
            path = Path(entry.path)
            if is_cloud_placeholder(path):
                result.skipped += 1
                continue
            result.examined += 1
            yield path
        stack.extend(reversed(subfolders))


def find_duplicates(
    root: Path,
    *,
    recursive: bool = True,
    min_size: int = 1,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> DuplicateScanResult:
    """Find identical files without ever opening cloud placeholders."""
    result = DuplicateScanResult()
    by_size: dict[int, list[Path]] = {}
    for path in _walk_files(root, recursive, cancel_event, result):
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size < max(1, min_size):
            continue
        by_size.setdefault(size, []).append(path)
    if result.cancelled:
        return result
    candidates = [path for paths in by_size.values() if len(paths) > 1 for path in paths]
    total = len(candidates)
    if total == 0:
        return result

    by_prefix: dict[tuple[int, str], list[Path]] = {}
    processed = 0
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        for path in paths:
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                return result
            try:
                prefix = sha256_file(path, limit=PARTIAL_LIMIT)
            except OSError:
                result.skipped += 1
            else:
                by_prefix.setdefault((size, prefix), []).append(path)
                result.hashed += 1
            processed += 1
            if on_progress is not None:
                on_progress(processed, total)
    if result.cancelled:
        return result

    groups: list[DuplicateGroup] = []
    for (size, _prefix), paths in by_prefix.items():
        if len(paths) < 2:
            continue
        by_digest: dict[str, list[Path]] = {}
        for path in paths:
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                return result
            try:
                digest = sha256_file(path)
            except OSError:
                result.skipped += 1
                continue
            by_digest.setdefault(digest, []).append(path)
            result.hashed += 1
            if on_progress is not None:
                on_progress(min(processed, total), total)
        for digest, files in by_digest.items():
            unique = _drop_hard_links(files)
            if len(unique) >= 2:
                groups.append(DuplicateGroup(size=size, digest=digest, files=tuple(unique)))
    groups.sort(key=lambda group: (-group.wasted_bytes, str(group.files[0]).casefold()))
    result.groups = groups
    return result


def _drop_hard_links(files: list[Path]) -> list[Path]:
    seen: set[tuple[int, int]] = set()
    unique: list[Path] = []
    for path in files:
        try:
            stat = path.stat()
        except OSError:
            continue
        identity = (int(stat.st_dev), int(stat.st_ino))
        if identity in seen:
            continue
        seen.add(identity)
        unique.append(path)
    return unique


def keep_newest(group: DuplicateGroup) -> Path:
    return max(group.files, key=lambda path: _mtime(path))


def keep_oldest(group: DuplicateGroup) -> Path:
    return min(group.files, key=lambda path: _mtime(path))


def keep_shortest_path(group: DuplicateGroup) -> Path:
    return min(group.files, key=lambda path: (len(str(path)), str(path).casefold()))


def keep_in_folder(group: DuplicateGroup, folder: Path) -> Path | None:
    target = os.path.normcase(str(folder))
    for path in group.files:
        if os.path.normcase(str(path.parent)) == target:
            return path
    return None


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def trash_files(paths: list[Path], *, cancel_event: threading.Event | None = None) -> list[FailureInfo]:
    """Send files to the Recycle Bin. Never permanently deletes."""
    try:
        from send2trash import send2trash
    except ImportError:
        return [FailureInfo(path, "Recycle Bin support is not installed.", "send2trash missing") for path in paths]
    failures: list[FailureInfo] = []
    for path in paths:
        if cancel_event is not None and cancel_event.is_set():
            break
        try:
            send2trash(long_path(path))
        except OSError as exc:
            failures.append(
                FailureInfo(path, "The file could not be moved to the Recycle Bin.", f"{type(exc).__name__}: {exc}")
            )
    return failures


def move_duplicates(
    paths: list[Path],
    destination_folder: Path,
    *,
    cancel_event: threading.Event | None = None,
) -> list[FailureInfo]:
    """Move duplicates into one folder without overwriting anything."""
    from tidyfolder.core.naming import safe_move, unique_name

    destination_folder.mkdir(parents=True, exist_ok=True)
    failures: list[FailureInfo] = []
    for path in paths:
        if cancel_event is not None and cancel_event.is_set():
            break
        try:
            taken = {entry.name.casefold() for entry in os.scandir(destination_folder)}
        except OSError:
            taken = set()
        target = destination_folder / unique_name(path.name, taken)
        try:
            safe_move(path, target)
        except OSError as exc:
            failures.append(
                FailureInfo(path, "The duplicate could not be moved.", f"{type(exc).__name__}: {exc}")
            )
    return failures
