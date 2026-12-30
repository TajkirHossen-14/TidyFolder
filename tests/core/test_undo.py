from __future__ import annotations

import threading
from pathlib import Path

import pytest
from tests.conftest import fixed_now, make_entry, make_options

from tidyfolder.core import undo
from tidyfolder.core.executor import execute
from tidyfolder.core.journal import JournalWriter, summarize_journal
from tidyfolder.core.planner import build_plan
from tidyfolder.core.undo import undo_last, undo_run


def prepared_run(root: Path, sources: list[Path], run_id: str = "undo-run"):
    entries = [make_entry(path) for path in sources]
    plan = build_plan(entries, root, make_options(), now=fixed_now())
    journal = JournalWriter(root / "journals", run_id=run_id)
    result = execute(plan, journal)
    assert result.moved == len(sources)
    return journal.path, plan


def test_undo_restores_files_and_removes_created_folders(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf", data=b"data")
    journal_path, _plan = prepared_run(tmp_path, [source])
    result = undo_run(journal_path)
    assert result.restored == 1
    assert result.failed == 0
    assert source.read_bytes() == b"data"
    assert not (tmp_path / "PDFs").exists()
    assert summarize_journal(journal_path).undone


def test_second_undo_is_a_safe_noop(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    journal_path, _plan = prepared_run(tmp_path, [source])
    undo_run(journal_path)
    result = undo_run(journal_path)
    assert result.already_undone
    assert result.restored == 0
    assert source.exists()


def test_retry_after_move_failure_leaves_restored_paths_alone(tmp_path: Path, make_file, monkeypatch) -> None:
    locked = make_file("locked.pdf", data=b"locked")
    free = make_file("free.pdf", data=b"free")
    path, _ = prepared_run(tmp_path, [locked, free])
    move = undo.safe_move

    def lock_one(src: Path, dst: Path) -> None:
        if src.name == locked.name:
            raise PermissionError("file in use")
        move(src, dst)

    with monkeypatch.context() as patch:
        patch.setattr(undo, "safe_move", lock_one)
        first = undo_run(path)
    assert (first.restored, first.failed) == (1, 1)
    failed_summary = summarize_journal(path)
    assert not failed_summary.undone
    assert failed_summary.undo_status == "failed"
    assert (failed_summary.undo_restored, failed_summary.undo_skipped, failed_summary.undo_failed) == (1, 0, 1)
    assert failed_summary.failed == 0

    replacement = make_file("PDFs/free.pdf", data=b"unrelated")
    retry = undo_last(path.parent)
    assert retry is not None and (retry.restored, retry.failed, retry.skipped) == (1, 0, 0)
    assert locked.read_bytes() == b"locked"
    assert free.read_bytes() == b"free"
    assert replacement.read_bytes() == b"unrelated"
    assert undo_run(path).already_undone


def test_resume_cancelled_undo_counts_only_pending_moves(tmp_path: Path, make_file) -> None:
    sources = [make_file("one.pdf"), make_file("two.pdf")]
    path, _ = prepared_run(tmp_path, sources)
    cancel = threading.Event()
    first = undo_run(path, cancel_event=cancel, on_progress=lambda *_: cancel.set())
    assert first.cancelled and first.restored == 1
    cancelled_summary = summarize_journal(path)
    assert cancelled_summary.status_label == "cancelled"
    assert cancelled_summary.undo_status == "cancelled"
    progress = []
    retry = undo_run(path, on_progress=lambda n, total: progress.append((n, total)))
    assert progress == [(1, 1)]
    assert (retry.restored, retry.skipped) == (1, 0)
    assert all(source.exists() for source in sources)
    assert summarize_journal(path).undone


def test_interrupted_undo_does_not_mark_the_run_complete(tmp_path: Path, make_file) -> None:
    path, _ = prepared_run(tmp_path, [make_file("one.pdf"), make_file("two.pdf")])

    def interrupt(_n: int, _total: int) -> None:
        raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        undo_run(path, on_progress=interrupt)
    retry = undo_run(path)
    assert (retry.restored, retry.skipped) == (1, 0)


def test_undo_does_not_overwrite_a_new_file(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf", data=b"organized")
    journal_path, _plan = prepared_run(tmp_path, [source])
    source.write_bytes(b"a new file with the same name")
    result = undo_run(journal_path)
    assert result.restored == 1
    assert result.conflicts == 1
    assert source.read_bytes() == b"a new file with the same name"
    assert (tmp_path / "report (restored).pdf").read_bytes() == b"organized"


def test_undo_reports_missing_organized_file(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    journal_path, _plan = prepared_run(tmp_path, [source])
    (tmp_path / "PDFs" / "report.pdf").unlink()
    result = undo_run(journal_path)
    assert result.skipped == 1
    assert result.failed == 0
    assert result.failures


def test_undo_notes_modified_files(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf", data=b"original")
    journal_path, _plan = prepared_run(tmp_path, [source])
    target = tmp_path / "PDFs" / "report.pdf"
    target.write_bytes(b"changed")
    result = undo_run(journal_path)
    assert result.modified == 1
    assert source.read_bytes() == b"changed"


def test_undo_last(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    prepared_run(tmp_path, [source])
    result = undo_last(tmp_path / "journals")
    assert result is not None and result.restored == 1
    assert undo_last(tmp_path / "journals") is None


def test_undo_nonexistent_journal(tmp_path: Path) -> None:
    result = undo_run(tmp_path / "missing.jsonl")
    assert result.restored == 0
    assert not result.already_undone
