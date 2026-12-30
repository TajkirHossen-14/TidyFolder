"""Append-only JSON-Lines journal: one file per run, crash safe."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from tidyfolder import __version__
from tidyfolder.core.models import OrganizeMode


def new_run_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _undo_status(failed: int, cancelled: bool) -> str:
    if cancelled:
        return "cancelled"
    return "failed" if failed else "undone"


class JournalWriter:
    """Writes one run journal, flushing every record and fsyncing periodically."""

    def __init__(
        self,
        journal_dir: Path,
        run_id: str | None = None,
        source: str = "manual",
        app_version: str = __version__,
    ) -> None:
        self.journal_dir = Path(journal_dir)
        self.journal_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or new_run_id()
        self.source = source
        self.app_version = app_version
        self.path = self.journal_dir / f"{self.run_id}.jsonl"
        self._handle = self.path.open("a", encoding="utf-8", newline="\n")
        self._writes = 0
        self._closed = False
        self._started = False

    def _append(self, record: dict[str, Any]) -> None:
        if self._closed:
            return
        self._handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._handle.flush()
        self._writes += 1
        if self._writes % 50 == 0:
            os.fsync(self._handle.fileno())

    def start(self, root: Path, mode: OrganizeMode, source: str | None = None) -> None:
        if self._started:
            return
        self._started = True
        if source is not None:
            self.source = source
        self._append(
            {
                "type": "run_start",
                "run_id": self.run_id,
                "root": str(root),
                "mode": mode.value,
                "source": self.source,
                "started_at": _now_iso(),
                "app_version": self.app_version,
            }
        )

    def mkdir(self, path: Path) -> None:
        self._append({"type": "mkdir", "path": str(path)})

    def intent(self, src: Path, dst: Path, size: int, mtime_ns: int) -> None:
        self._append({"type": "intent", "src": str(src), "dst": str(dst), "size": size, "mtime_ns": mtime_ns})

    def done(self, src: Path, dst: Path) -> None:
        self._append({"type": "done", "src": str(src), "dst": str(dst)})

    def skip(self, src: Path, message: str) -> None:
        self._append({"type": "skip", "src": str(src), "message": message})

    def fail(self, src: Path, dst: Path, message: str, detail: str = "") -> None:
        self._append({"type": "fail", "src": str(src), "dst": str(dst), "message": message, "detail": detail})

    def undo_record(self, src: Path, dst: Path) -> None:
        self._append({"type": "undo", "src": str(src), "dst": str(dst)})

    def end(self, status: str, moved: int, failed: int) -> None:
        self._append({"type": "run_end", "status": status, "moved": moved, "failed": failed, "ended_at": _now_iso()})
        os.fsync(self._handle.fileno())

    def undo_end(self, restored: int, skipped: int, failed: int, cancelled: bool = False) -> None:
        self._append(
            {
                "type": "undo_end",
                "status": _undo_status(failed, cancelled),
                "restored": restored,
                "skipped": skipped,
                "failed": failed,
                "cancelled": cancelled,
                "ended_at": _now_iso(),
            }
        )
        os.fsync(self._handle.fileno())

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._handle.flush()
            os.fsync(self._handle.fileno())
        finally:
            self._handle.close()
            self._closed = True

    def __enter__(self) -> JournalWriter:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


@dataclass(slots=True)
class RunSummary:
    """Derived view of a journal file used by the History page and the CLI."""

    run_id: str
    path: Path
    root: Path
    mode: str
    source: str
    started_at: datetime | None
    status: str
    moved: int
    failed: int
    skipped: int
    interrupted: bool
    undone: bool
    record_count: int
    failures: list[dict[str, str]] = field(default_factory=list)
    undo_status: str | None = None
    undo_restored: int = 0
    undo_skipped: int = 0
    undo_failed: int = 0

    @property
    def status_label(self) -> str:
        if self.undone:
            return "undone"
        return self.status


def read_records(path: Path) -> list[dict[str, Any]]:
    """Tolerant reader: a truncated final line is ignored."""
    records: list[dict[str, Any]] = []
    try:
        with Path(path).open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(record, dict):
                    records.append(record)
    except OSError:
        return []
    return records


def summarize_journal(path: Path) -> RunSummary:
    records = read_records(path)
    start: dict[str, Any] = next((rec for rec in records if rec.get("type") == "run_start"), {})
    end: dict[str, Any] | None = next((rec for rec in reversed(records) if rec.get("type") == "run_end"), None)
    undo: dict[str, Any] | None = next((rec for rec in reversed(records) if rec.get("type") == "undo_end"), None)
    done = sum(1 for rec in records if rec.get("type") == "done")
    failed = sum(1 for rec in records if rec.get("type") == "fail")
    skipped = sum(1 for rec in records if rec.get("type") == "skip")
    failures = [
        {"path": str(rec.get("src", "")), "message": str(rec.get("message", ""))}
        for rec in records
        if rec.get("type") == "fail"
    ]
    run_id = str(start.get("run_id") or Path(path).stem)
    status = str(end.get("status", "interrupted")) if end else "interrupted"
    # Older writers used "undone" even when the attempt failed or was cancelled.
    undo_status = _undo_status(undo.get("failed", 0), undo.get("cancelled", False)) if undo else None
    if undo_status in {"cancelled", "failed"}:
        status = undo_status
    return RunSummary(
        run_id=run_id,
        path=Path(path),
        root=Path(str(start.get("root", ""))) if start.get("root") else Path(""),
        mode=str(start.get("mode", "")),
        source=str(start.get("source", "manual")),
        started_at=parse_timestamp(start.get("started_at")),
        status=status,
        moved=int(end.get("moved", done)) if end else done,
        failed=int(end.get("failed", failed)) if end else failed,
        skipped=skipped,
        interrupted=end is None,
        undone=undo_status == "undone",
        record_count=len(records),
        failures=failures,
        undo_status=undo_status,
        undo_restored=int(undo.get("restored", 0)) if undo else 0,
        undo_skipped=int(undo.get("skipped", 0)) if undo else 0,
        undo_failed=int(undo.get("failed", 0)) if undo else 0,
    )


def iter_journals(journal_dir: Path) -> list[Path]:
    folder = Path(journal_dir)
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.jsonl"))


def iter_summaries(journal_dir: Path) -> list[RunSummary]:
    summaries = [summarize_journal(path) for path in iter_journals(journal_dir)]
    summaries.sort(key=lambda summary: (summary.started_at or datetime.min.replace(tzinfo=UTC)), reverse=True)
    return summaries


def recover_interrupted(journal_dir: Path) -> list[RunSummary]:
    """Close the gap left by a crash between ``intent`` and ``done``."""
    recovered: list[RunSummary] = []
    for path in iter_journals(journal_dir):
        records = read_records(path)
        if any(rec.get("type") in {"run_end", "undo_end"} for rec in records):
            continue
        intents: dict[tuple[str, str], dict[str, Any]] = {}
        done: set[tuple[str, str]] = set()
        for rec in records:
            if rec.get("type") == "intent":
                intents[(str(rec.get("src")), str(rec.get("dst")))] = rec
            elif rec.get("type") == "done":
                done.add((str(rec.get("src")), str(rec.get("dst"))))
        for pair in intents:
            if pair in done:
                continue
            src = Path(pair[0])
            dst = Path(pair[1])
            if not src.exists() and dst.exists():
                writer = JournalWriter(Path(journal_dir), run_id=path.stem)
                try:
                    writer._append({"type": "done", "src": str(src), "dst": str(dst), "recovered": True})
                finally:
                    writer.close()
        summary = summarize_journal(path)
        if summary.interrupted:
            recovered.append(summary)
    return recovered


def prune_journals(
    journal_dir: Path,
    max_runs: int = 50,
    max_days: int = 90,
    *,
    now: datetime | None = None,
) -> list[Path]:
    """Delete old journals (never user files); returns the removed paths."""
    reference = now or datetime.now(UTC)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=UTC)
    cutoff = reference - timedelta(days=max_days)
    removed: list[Path] = []
    summaries = iter_summaries(journal_dir)
    for position, summary in enumerate(summaries):
        started = summary.started_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        too_old = started is not None and started < cutoff
        too_many = position >= max(1, max_runs)
        if not (too_old or too_many):
            continue
        try:
            summary.path.unlink()
            removed.append(summary.path)
        except OSError:
            continue
    return removed
