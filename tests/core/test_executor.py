from __future__ import annotations

import errno
import threading
from pathlib import Path

from tests.conftest import fixed_now, make_entry, make_file, make_options
from tidyfolder.core import executor as executor_module
from tidyfolder.core.executor import ProgressThrottle, execute, friendly_os_error
from tidyfolder.core.journal import JournalWriter, summarize_journal, read_records
from tidyfolder.core.models import ItemStatus
from tidyfolder.core.planner import build_plan


def make_plan(root: Path, paths: list[Path]):
    entries = [make_entry(path) for path in paths]
    return build_plan(entries, root, make_options(), now=fixed_now())


def test_execute_moves_files_and_writes_journal(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf", data=b"content")
    plan = make_plan(tmp_path, [source])
    journal = JournalWriter(tmp_path / "journals", run_id="run-1")
    result = execute(plan, journal)
    assert result.moved == 1
    assert result.failed == 0
    assert not source.exists()
    assert (tmp_path / "PDFs" / "report.pdf").read_bytes() == b"content"
    summary = summarize_journal(journal.path)
    assert summary.status == "completed"
    assert summary.moved == 1
    assert plan.items[0].status is ItemStatus.DONE


def test_changed_file_is_skipped_not_moved(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf", data=b"old")
    plan = make_plan(tmp_path, [source])
    source.write_bytes(b"much longer new content")
    journal = JournalWriter(tmp_path / "journals", run_id="run-2")
    result = execute(plan, journal)
    assert result.moved == 0
    assert result.skipped == 1
    assert source.exists()
    assert plan.items[0].status is ItemStatus.SKIPPED


def test_missing_file_counts_as_failure_and_run_continues(tmp_path: Path, make_file) -> None:
    gone = make_file("gone.pdf")
    kept = make_file("kept.jpg")
    plan = make_plan(tmp_path, [gone, kept])
    gone.unlink()
    journal = JournalWriter(tmp_path / "journals", run_id="run-3")
    result = execute(plan, journal)
    assert result.moved == 1
    assert result.failed == 1
    assert (tmp_path / "Images" / "kept.jpg").exists()
    assert summarize_journal(journal.path).status == "failed"


def test_locked_file_failure_is_friendly(tmp_path: Path, make_file, monkeypatch) -> None:
    source = make_file("locked.pdf")
    plan = make_plan(tmp_path, [source])

    def locked(_src: Path, _dst: Path) -> None:
        raise PermissionError(errno.EACCES, "denied")

    monkeypatch.setattr(executor_module, "safe_move", locked)
    journal = JournalWriter(tmp_path / "journals", run_id="run-4")
    result = execute(plan, journal)
    assert result.failed == 1
    assert "Access denied" in result.failures[0].message
    assert source.exists()


def test_destination_created_after_preview_is_not_overwritten(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf", data=b"new")
    plan = make_plan(tmp_path, [source])
    (tmp_path / "PDFs").mkdir()
    (tmp_path / "PDFs" / "report.pdf").write_bytes(b"someone else")
    journal = JournalWriter(tmp_path / "journals", run_id="run-5")
    result = execute(plan, journal)
    assert result.moved == 1
    assert (tmp_path / "PDFs" / "report.pdf").read_bytes() == b"someone else"
    assert (tmp_path / "PDFs" / "report (1).pdf").read_bytes() == b"new"


def test_cancel_before_first_file(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    plan = make_plan(tmp_path, [source])
    cancel = threading.Event()
    cancel.set()
    journal = JournalWriter(tmp_path / "journals", run_id="run-6")
    result = execute(plan, journal, cancel_event=cancel)
    assert result.cancelled
    assert result.moved == 0
    assert source.exists()
    assert summarize_journal(journal.path).status == "cancelled"


def test_created_directories_are_reported(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    plan = make_plan(tmp_path, [source])
    created: list[Path] = []
    journal = JournalWriter(tmp_path / "journals", run_id="run-7")
    execute(plan, journal, created_dirs=created)
    assert tmp_path / "PDFs" in created


def test_progress_callback_receives_final_tick(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    plan = make_plan(tmp_path, [source])
    seen: list[tuple[int, int]] = []
    journal = JournalWriter(tmp_path / "journals", run_id="run-8")
    execute(plan, journal, on_progress=lambda done, total, _src, _bytes: seen.append((done, total)))
    assert seen[-1] == (1, 1)


def test_progress_throttle() -> None:
    throttle = ProgressThrottle(interval=0.0)
    assert throttle.ready()
    assert throttle.ready()
    slow = ProgressThrottle(interval=60.0)
    assert slow.ready()
    assert not slow.ready()


def test_friendly_os_error_messages() -> None:
    in_use = OSError("in use")
    in_use.winerror = 32  # type: ignore[attr-defined]
    assert "another program" in friendly_os_error(in_use)
    assert "Access denied" in friendly_os_error(PermissionError(5, "denied"))
    assert "disappeared" in friendly_os_error(FileNotFoundError(2, "gone"))
    assert "already exists" in friendly_os_error(FileExistsError(183, "exists"))
    assert "folder, not a file" in friendly_os_error(IsADirectoryError(21, "dir"))


def test_journal_records_intent_and_done(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    plan = make_plan(tmp_path, [source])
    journal = JournalWriter(tmp_path / "journals", run_id="run-9")
    execute(plan, journal)
    records = read_records(journal.path)
    types = [record["type"] for record in records]
    assert "intent" in types and "done" in types and "mkdir" in types


def test_execute_empty_plan_completes(tmp_path: Path) -> None:
    plan = build_plan([], tmp_path, make_options(), now=fixed_now())
    journal = JournalWriter(tmp_path / "journals", run_id="run-10")
    result = execute(plan, journal)
    assert result.moved == 0
    assert summarize_journal(journal.path).status == "completed"
