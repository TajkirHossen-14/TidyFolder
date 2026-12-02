from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tidyfolder.core.journal import (
    JournalWriter,
    iter_journals,
    iter_summaries,
    parse_timestamp,
    prune_journals,
    read_records,
    recover_interrupted,
    summarize_journal,
)
from tidyfolder.core.models import OrganizeMode


def test_parse_timestamp() -> None:
    parsed = parse_timestamp("2026-01-02T03:04:05Z")
    assert parsed is not None and parsed.year == 2026 and parsed.tzinfo is not None
    assert parse_timestamp(None) is None
    assert parse_timestamp("nonsense") is None


def test_full_journal_round_trip(tmp_path: Path) -> None:
    writer = JournalWriter(tmp_path, run_id="run-a", source="cli")
    writer.start(Path("C:/work"), OrganizeMode.BY_TYPE)
    writer.mkdir(Path("C:/work/PDFs"))
    writer.intent(Path("C:/work/a.pdf"), Path("C:/work/PDFs/a.pdf"), 10, 123)
    writer.done(Path("C:/work/a.pdf"), Path("C:/work/PDFs/a.pdf"))
    writer.skip(Path("C:/work/b.tmp"), "unfinished")
    writer.fail(Path("C:/work/c.pdf"), Path("C:/work/PDFs/c.pdf"), "locked", "PermissionError")
    writer.end("failed", 1, 1)
    writer.close()
    summary = summarize_journal(writer.path)
    assert summary.run_id == "run-a"
    assert summary.source == "cli"
    assert summary.moved == 1
    assert summary.failed == 1
    assert summary.skipped == 1
    assert not summary.interrupted
    assert summary.status == "failed"
    assert summary.failures[0]["message"] == "locked"
    assert summary.started_at is not None


def test_truncated_last_line_is_ignored(tmp_path: Path) -> None:
    writer = JournalWriter(tmp_path, run_id="run-b")
    writer.start(Path("C:/x"), OrganizeMode.BY_TYPE)
    writer.close()
    with writer.path.open("a", encoding="utf-8") as handle:
        handle.write('{"type": "done", "src":')
    records = read_records(writer.path)
    assert records and records[0]["type"] == "run_start"
    assert summarize_journal(writer.path).interrupted


def test_journal_without_end_is_interrupted(tmp_path: Path) -> None:
    writer = JournalWriter(tmp_path, run_id="run-c")
    writer.start(Path("C:/x"), OrganizeMode.BY_DATE)
    writer.done(Path("C:/x/a"), Path("C:/x/2020/a"))
    writer.close()
    summary = summarize_journal(writer.path)
    assert summary.interrupted
    assert summary.status == "interrupted"
    assert summary.moved == 1


def test_undone_summary(tmp_path: Path) -> None:
    writer = JournalWriter(tmp_path, run_id="run-d")
    writer.start(Path("C:/x"), OrganizeMode.BY_TYPE)
    writer.done(Path("C:/x/a"), Path("C:/x/Images/a"))
    writer.end("completed", 1, 0)
    writer.undo_end(1, 0, 0)
    writer.close()
    summary = summarize_journal(writer.path)
    assert summary.undone
    assert summary.status_label == "undone"


def test_iter_journals_and_summaries_sorted(tmp_path: Path) -> None:
    for index in range(3):
        writer = JournalWriter(tmp_path, run_id=f"run-{index}")
        writer.start(Path("C:/x"), OrganizeMode.BY_TYPE)
        writer.end("completed", 0, 0)
        writer.close()
    # Overwrite timestamps so the sort is deterministic.
    for index, path in enumerate(iter_journals(tmp_path)):
        records = read_records(path)
        records[0]["started_at"] = f"2026-01-0{index + 1}T00:00:00Z"
        path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
    summaries = iter_summaries(tmp_path)
    assert [summary.run_id for summary in summaries] == ["run-2", "run-1", "run-0"]


def test_missing_journal_folder(tmp_path: Path) -> None:
    assert iter_journals(tmp_path / "nope") == []
    assert iter_summaries(tmp_path / "nope") == []


def test_recover_interrupted_finishes_a_crashed_move(tmp_path: Path) -> None:
    source = tmp_path / "a.pdf"
    destination = tmp_path / "PDFs" / "a.pdf"
    destination.parent.mkdir()
    writer = JournalWriter(tmp_path / "journals", run_id="crashed")
    writer.start(tmp_path, OrganizeMode.BY_TYPE)
    writer.intent(source, destination, 10, 1)
    writer.close()
    # Simulate a crash after the rename but before the "done" record.
    source.write_bytes(b"0123456789")
    source.rename(destination)
    recovered = recover_interrupted(tmp_path / "journals")
    assert len(recovered) == 1
    types = [record["type"] for record in read_records(writer.path)]
    assert "done" in types


def test_prune_removes_old_and_excess_journals(tmp_path: Path) -> None:
    for index in range(3):
        writer = JournalWriter(tmp_path, run_id=f"run-{index}")
        writer.start(Path("C:/x"), OrganizeMode.BY_TYPE)
        writer.end("completed", 0, 0)
        writer.close()
    removed = prune_journals(tmp_path, max_runs=1, max_days=3650)
    assert len(removed) == 2
    assert len(iter_journals(tmp_path)) == 1
    future = datetime.now(UTC) + timedelta(days=400)
    removed = prune_journals(tmp_path, max_runs=10, max_days=90, now=future)
    assert len(removed) == 1
