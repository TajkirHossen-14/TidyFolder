"""Undo a run by replaying its journal backwards, safely."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from tidyfolder.core.fsutil import key
from tidyfolder.core.journal import JournalWriter, read_records, summarize_journal
from tidyfolder.core.models import FailureInfo
from tidyfolder.core.naming import restored_name, safe_move, unique_name


@dataclass(slots=True)
class UndoResult:
    """Outcome of restoring one run."""

    run_id: str
    restored: int = 0
    skipped: int = 0
    failed: int = 0
    conflicts: int = 0
    modified: int = 0
    cancelled: bool = False
    already_undone: bool = False
    failures: list[FailureInfo] = field(default_factory=list)
    removed_dirs: list[Path] = field(default_factory=list)
    duration_s: float = 0.0


def undo_run(
    journal_path: Path,
    *,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> UndoResult:
    """Move every file from a run back to where it came from."""
    started = time.monotonic()
    summary = summarize_journal(journal_path)
    result = UndoResult(run_id=summary.run_id)
    if summary.undone:
        result.already_undone = True
        result.duration_s = time.monotonic() - started
        return result
    records = read_records(journal_path)
    # An undo record starts at the organized path, even when a conflict
    # required a different name at the original location. Never replay it.
    restored = {Path(str(rec.get("src"))) for rec in records if rec.get("type") == "undo"}
    done_records = [
        rec for rec in records if rec.get("type") == "done" and Path(str(rec.get("dst"))) not in restored
    ]
    mkdir_records = [Path(str(rec.get("path"))) for rec in records if rec.get("type") == "mkdir"]
    intents: dict[tuple[str, str], dict[str, object]] = {}
    for rec in records:
        if rec.get("type") == "intent":
            intents[(str(rec.get("src")), str(rec.get("dst")))] = rec

    writer = JournalWriter(Path(journal_path).parent, run_id=summary.run_id)
    total = len(done_records)
    try:
        for position, rec in enumerate(reversed(done_records), start=1):
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                break
            src = Path(str(rec.get("src")))
            dst = Path(str(rec.get("dst")))
            intent = intents.get((str(src), str(dst)))
            if not dst.exists():
                result.skipped += 1
                result.failures.append(FailureInfo(dst, "The organized file is no longer there.", ""))
                continue
            if intent is not None:
                try:
                    stat = dst.stat()
                    expected_size = intent.get("size")
                    expected_mtime = intent.get("mtime_ns")
                    if (isinstance(expected_size, int) and int(stat.st_size) != expected_size) or (
                        isinstance(expected_mtime, int) and int(stat.st_mtime_ns) != expected_mtime
                    ):
                        result.modified += 1
                except (OSError, TypeError, ValueError):
                    pass
            target = src
            if src.exists():
                target = src.parent / unique_name(restored_name(src.name), {key(entry.name) for entry in _safe_scandir(src.parent)})
                result.conflicts += 1
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                safe_move(dst, target)
            except OSError as exc:
                result.failed += 1
                result.failures.append(FailureInfo(dst, "The file could not be moved back.", f"{type(exc).__name__}: {exc}"))
                continue
            writer.undo_record(dst, target)
            result.restored += 1
            if on_progress is not None:
                on_progress(position, total)
        for folder in sorted(set(mkdir_records), key=lambda item: len(item.parts), reverse=True):
            try:
                os.rmdir(folder)
                result.removed_dirs.append(folder)
            except OSError:
                continue
        writer.undo_end(result.restored, result.skipped, result.failed, result.cancelled)
    finally:
        writer.close()
        result.duration_s = time.monotonic() - started
    return result


def _safe_scandir(folder: Path) -> list[os.DirEntry[str]]:
    try:
        with os.scandir(folder) as handle:
            return list(handle)
    except OSError:
        return []


def undo_last(journal_dir: Path) -> UndoResult | None:
    """Undo the newest run that has not been undone yet."""
    from tidyfolder.core.journal import iter_summaries

    for summary in iter_summaries(journal_dir):
        if not summary.undone and summary.moved > 0:
            return undo_run(summary.path)
    return None
