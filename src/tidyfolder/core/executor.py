"""Execute a Plan: never overwrite, keep going after errors, journal first."""

from __future__ import annotations

import errno
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

from tidyfolder.core.fsutil import long_path
from tidyfolder.core.journal import JournalWriter
from tidyfolder.core.models import FailureInfo, ItemStatus, Plan, RunResult
from tidyfolder.core.naming import safe_move, unique_name


class ProgressThrottle:
    """At most 20 progress notifications per second."""

    def __init__(self, interval: float = 0.05) -> None:
        self.interval = interval
        self._last = 0.0

    def ready(self) -> bool:
        now = time.monotonic()
        if now - self._last >= self.interval:
            self._last = now
            return True
        return False


def friendly_os_error(exc: OSError) -> str:
    """Translate a low-level failure into something a person can act on."""
    winerror = getattr(exc, "winerror", None)
    if winerror in {32, 33}:
        return "The file is open in another program. Close it, then try again."
    if winerror == 5 or exc.errno == errno.EACCES:
        return "Access denied. You do not have permission to move this file."
    if winerror == 206 or exc.errno == errno.ENAMETOOLONG:
        return "The full path is too long for Windows. Move the file somewhere with a shorter path."
    if winerror == 112 or exc.errno == errno.ENOSPC:
        return "There is not enough free space on the destination drive."
    if isinstance(exc, FileNotFoundError) or winerror == 2:
        return "The file disappeared before it could be moved."
    if isinstance(exc, FileExistsError) or winerror == 183:
        return "A file with this name already exists in the destination."
    if isinstance(exc, PermissionError):
        return "Access denied. You do not have permission to move this file."
    if isinstance(exc, IsADirectoryError):
        return "This is a folder, not a file."
    return "The file could not be moved. Check that the folder is available and try again."


def _mkdirs(destination: Path, created: list[Path], journal: JournalWriter) -> None:
    """Create missing parents one by one so undo can remove exactly what we made."""
    missing: list[Path] = []
    current = destination
    while not current.exists():
        missing.append(current)
        parent = current.parent
        if parent == current:
            break
        current = parent
    for folder in reversed(missing):
        folder.mkdir(exist_ok=True)
        created.append(folder)
        journal.mkdir(folder)


def _free_destination(destination: Path, src_name: str) -> Path:
    """Resolve a race-time conflict without overwriting anything."""
    folder = destination.parent
    name = src_name
    for _attempt in range(5):
        candidate = folder / name
        if not candidate.exists():
            return candidate
        taken: dict[str, Path] = {}
        if folder.is_dir():
            try:
                taken = {entry.name.casefold(): Path(entry.path) for entry in os.scandir(folder)}
            except OSError:
                taken = {}
        name = unique_name(name, set(taken))
    return folder / f"{src_name}.{int(time.time())}"


def execute(
    plan: Plan,
    journal: JournalWriter,
    *,
    on_progress: Callable[[int, int, Path | None, int], None] | None = None,
    cancel_event: threading.Event | None = None,
    created_dirs: list[Path] | None = None,
) -> RunResult:
    """Move every selected item, recording each step in the journal."""
    started = time.monotonic()
    result = RunResult(run_id=journal.run_id)
    created: list[Path] = created_dirs if created_dirs is not None else []
    journal.start(plan.root, plan.mode, journal.source)
    total = len(plan.active_items)
    done = 0
    bytes_done = 0
    throttle = ProgressThrottle()
    current: Path | None = None
    try:
        for item in plan.items:
            if not item.active:
                continue
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                break
            current = item.src
            try:
                stat = item.src.stat()
            except OSError:
                message = "The file disappeared before it could be moved."
                result.failed += 1
                result.failures.append(FailureInfo(item.src, message))
                journal.fail(item.src, item.dest, message, "")
                item.status = ItemStatus.FAILED
                item.reason = message
                continue
            if stat.st_size != item.size or stat.st_mtime_ns != item.mtime_ns:
                message = "The file changed since the preview; maybe it is still downloading."
                result.skipped += 1
                journal.skip(item.src, message)
                item.status = ItemStatus.SKIPPED
                item.reason = message
                continue
            destination = item.dest
            if destination.exists():
                destination = _free_destination(destination, item.src.name)
                item.dest = destination
            journal.intent(item.src, destination, item.size, item.mtime_ns)
            attempt = 0
            while True:
                try:
                    _mkdirs(destination.parent, created, journal)
                    safe_move(item.src, destination)
                    break
                except FileExistsError:
                    attempt += 1
                    if attempt > 5:
                        raise
                    destination = _free_destination(destination, item.src.name)
                    item.dest = destination
                    journal.intent(item.src, destination, item.size, item.mtime_ns)
                except OSError as exc:
                    message = friendly_os_error(exc)
                    result.failed += 1
                    result.failures.append(FailureInfo(item.src, message, f"{type(exc).__name__}: {exc}"))
                    journal.fail(item.src, destination, message, f"{type(exc).__name__}: {exc}")
                    item.status = ItemStatus.FAILED
                    item.reason = message
                    break
            else:
                continue
            if item.status is ItemStatus.FAILED:
                continue
            journal.done(item.src, destination)
            item.status = ItemStatus.DONE
            item.dest = destination
            result.moved += 1
            done += 1
            bytes_done += item.size
            if on_progress is not None and throttle.ready():
                on_progress(done, total, item.src, bytes_done)
    except Exception as exc:  # noqa: BLE001 - journal the real reason and stop cleanly
        result.failures.append(FailureInfo(current or plan.root, "The run stopped unexpectedly.", f"{type(exc).__name__}: {exc}"))
        result.failed += 1
        journal.fail(current or plan.root, current or plan.root, "The run stopped unexpectedly.", f"{type(exc).__name__}: {exc}")
    finally:
        status = "cancelled" if result.cancelled else ("failed" if result.failed else "completed")
        journal.end(status, result.moved, result.failed)
        journal.close()
        result.duration_s = time.monotonic() - started
        if on_progress is not None:
            on_progress(done, total, None, bytes_done)
    return result


def safe_move_checked(src: Path, dst: Path) -> None:
    """Compatibility wrapper used by tests."""
    if os.path.exists(long_path(dst)):
        raise FileExistsError(errno.EEXIST, "Destination exists", str(dst))
    safe_move(src, dst)
