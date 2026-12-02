from __future__ import annotations

from pathlib import Path

from tests.conftest import fixed_now, make_entry, make_file, make_options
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
