from __future__ import annotations

import errno
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from tests.conftest import fixed_now, make_entry, make_options

from tidyfolder.constants import DATA_DIR_ENV
from tidyfolder.core import duplicates as duplicates_module
from tidyfolder.core import executor as executor_module
from tidyfolder.core import paths as paths_module
from tidyfolder.core.executor import execute
from tidyfolder.core.journal import JournalWriter, summarize_journal
from tidyfolder.core.models import OrganizeMode
from tidyfolder.core.planner import build_plan
from tidyfolder.core.undo import undo_run


def test_windows_default_data_dir(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv(DATA_DIR_ENV, raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setattr(paths_module, "portable_dir", lambda: None)
    monkeypatch.setattr(paths_module.sys, "platform", "win32")
    assert paths_module.resolve_data_dir() == Path.home() / "TidyFolder"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert paths_module.resolve_data_dir() == tmp_path / "TidyFolder"


def test_macos_and_linux_defaults(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv(DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(paths_module, "portable_dir", lambda: None)
    monkeypatch.setattr(paths_module.sys, "platform", "darwin")
    assert paths_module.resolve_data_dir() == Path.home() / "Library" / "Application Support" / "TidyFolder"
    monkeypatch.setattr(paths_module.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert paths_module.resolve_data_dir() == tmp_path / "tidyfolder"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert paths_module.resolve_data_dir() == Path.home() / ".local" / "share" / "tidyfolder"


def test_hard_links_are_not_duplicates(tmp_path: Path, make_file) -> None:
    first = make_file("a.txt", data=b"same")
    second = tmp_path / "b.txt"
    try:
        os.link(first, second)
    except OSError:
        pytest.skip("Hard links are not supported on this volume")
    assert duplicates_module.find_duplicates(tmp_path).groups == []


def test_recursive_duplicates_and_progress(tmp_path: Path, make_file) -> None:
    make_file("one/a.txt", data=b"payload")
    make_file("two/b.txt", data=b"payload")
    seen: list[tuple[int, int]] = []
    result = duplicates_module.find_duplicates(tmp_path, on_progress=lambda done, total: seen.append((done, total)))
    assert len(result.groups) == 1
    assert seen and seen[-1][1] == 2


def test_trash_without_send2trash(tmp_path: Path, make_file, monkeypatch) -> None:
    path = make_file("a.txt")
    monkeypatch.setitem(sys.modules, "send2trash", None)
    failures = duplicates_module.trash_files([path])
    assert failures and "not installed" in failures[0].message


def test_move_duplicates_failure_is_reported(tmp_path: Path, make_file, monkeypatch) -> None:
    source = make_file("a.txt")
    destination = tmp_path / "Duplicates"

    def boom(_src: Path, _dst: Path) -> None:
        raise OSError("locked")

    monkeypatch.setattr("tidyfolder.core.naming.safe_move", boom)
    failures = duplicates_module.move_duplicates([source], destination)
    assert failures and failures[0].path == source


def test_execute_retries_after_a_race(tmp_path: Path, make_file, monkeypatch) -> None:
    source = make_file("report.pdf")
    plan = build_plan([make_entry(source)], tmp_path, make_options(), now=fixed_now())
    real = executor_module.safe_move
    calls = {"count": 0}

    def flaky(src: Path, dst: Path) -> None:
        calls["count"] += 1
        if calls["count"] == 1:
            raise FileExistsError(errno.EEXIST, "exists")
        real(src, dst)

    monkeypatch.setattr(executor_module, "safe_move", flaky)
    journal = JournalWriter(tmp_path / "journals", run_id="race")
    result = execute(plan, journal)
    assert result.moved == 1
    assert calls["count"] == 2
    assert (tmp_path / "PDFs" / "report.pdf").exists()


def test_execute_unexpected_exception_is_journaled(tmp_path: Path) -> None:
    class Exploding:
        @property
        def active(self) -> bool:
            raise RuntimeError("boom")

    plan = SimpleNamespace(root=tmp_path, mode=OrganizeMode.BY_TYPE, active_items=[Exploding()], items=[Exploding()])
    journal = JournalWriter(tmp_path / "journals", run_id="boom")
    result = execute(plan, journal)  # type: ignore[arg-type]
    assert result.failed == 1
    assert "stopped unexpectedly" in result.failures[0].message
    assert summarize_journal(journal.path).status == "failed"


def test_undo_cancellation(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    plan = build_plan([make_entry(source)], tmp_path, make_options(), now=fixed_now())
    journal = JournalWriter(tmp_path / "journals", run_id="cancel-undo")
    execute(plan, journal)
    cancel = threading.Event()
    cancel.set()
    result = undo_run(journal.path, cancel_event=cancel)
    assert result.cancelled
    assert result.restored == 0
    assert not summarize_journal(journal.path).undone
    assert undo_run(journal.path).restored == 1
    assert summarize_journal(journal.path).undone


def test_undo_keeps_non_empty_folders(tmp_path: Path, make_file) -> None:
    source = make_file("report.pdf")
    plan = build_plan([make_entry(source)], tmp_path, make_options(), now=fixed_now())
    journal = JournalWriter(tmp_path / "journals", run_id="keep-dir")
    execute(plan, journal)
    (tmp_path / "PDFs" / "unrelated.txt").write_text("keep", encoding="utf-8")
    result = undo_run(journal.path)
    assert result.restored == 1
    assert (tmp_path / "PDFs").is_dir()
    assert result.removed_dirs == []
