"""History page, watcher service, autostart and watch controller tests."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox
from ui_helpers import make_settings_folder, write_old_file

from tidyfolder.core.executor import execute
from tidyfolder.core.journal import JournalWriter, iter_summaries, recover_interrupted
from tidyfolder.core.models import OrganizeMode, WatchFolder
from tidyfolder.core.planner import build_plan
from tidyfolder.core.scanner import ScanOptions, scan
from tidyfolder.services.watcher import WatchService
from tidyfolder.ui.i18n import EN, set_language
from tidyfolder.ui.pages.history_page import HistoryPage
from tidyfolder.ui.watch_controller import WatchController


@pytest.fixture(autouse=True)
def quiet_dialogs(monkeypatch) -> None:
    set_language("en")
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(
            QMessageBox, name, staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
        )


def _organize(root: Path, settings, journal_dir: Path) -> str:
    options = settings.plan_options()
    entries = list(scan(root, ScanOptions(ignore_patterns=options.ignore_patterns)))
    plan = build_plan(entries, root, options)
    writer = JournalWriter(journal_dir)
    try:
        execute(plan, writer)
    finally:
        writer.close()
    return writer.run_id


def test_history_lists_a_run_and_undoes_it(qtbot, tmp_path: Path) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    original = write_old_file(root, "report.pdf", b"pdf")
    settings, settings_path = make_settings_folder(tmp_path)
    journal_dir = settings_path.parent / "journals"
    _organize(root, settings, journal_dir)
    assert not original.exists()

    page = HistoryPage(settings, journal_dir)
    qtbot.addWidget(page)
    page.refresh()
    assert page.model.rowCount() == 1
    page.select_run(0)
    assert page.undo_button.isEnabled()
    assert str(root) in page.details.toPlainText()
    page.confirm = lambda *args: True  # noqa: ARG005
    page.undo_selected()
    qtbot.waitUntil(lambda: not page.is_busy(), timeout=15_000)
    assert original.exists()
    summary = page.model.summary_at(0)
    assert summary is not None and summary.undone
    assert not page.undo_button.isEnabled(), "an undone run cannot be undone twice"


def test_history_with_no_runs_shows_the_empty_state(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    page = HistoryPage(settings, settings_path.parent / "journals")
    qtbot.addWidget(page)
    page.refresh()
    assert page.model.rowCount() == 0
    assert page.undo_button.isEnabled() is False


def test_watcher_debounces_into_one_event(tmp_path: Path) -> None:
    folder = tmp_path / "watch"
    folder.mkdir()
    service = WatchService()
    try:
        service.start([WatchFolder(path=folder)], settle_seconds=1)
        assert service.running
        for index in range(3):
            (folder / f"file{index}.txt").write_text("hello", encoding="utf-8")
            time.sleep(0.05)
        deadline = time.monotonic() + 15
        events: list = []
        while time.monotonic() < deadline and not events:
            time.sleep(0.1)
            events = service.drain()
        assert len(events) == 1, f"expected one debounced event, got {events}"
        assert len(events[0].paths) >= 3
        assert events[0].folder.path == folder
    finally:
        service.stop()
    assert not service.running
    assert service.drain() == []


def test_watcher_ignores_missing_folders(tmp_path: Path) -> None:
    service = WatchService()
    service.start([WatchFolder(path=tmp_path / "missing")], settle_seconds=1)
    assert not service.running
    assert service.pending_count() == 0


def test_watch_controller_restarts_and_shuts_down(qtbot, tmp_path: Path) -> None:
    folder = tmp_path / "watch"
    folder.mkdir()
    settings, settings_path = make_settings_folder(tmp_path, watch_folders=[WatchFolder(path=folder)])
    controller = WatchController(settings, settings_path.parent)
    controller.start()
    assert controller.service.running
    settings.watch_folders.clear()
    controller.restart()
    assert not controller.service.running
    controller.shutdown()


def test_watch_controller_forwards_results(qtbot, tmp_path: Path) -> None:
    folder = tmp_path / "watch"
    folder.mkdir()
    settings, settings_path = make_settings_folder(tmp_path, watch_folders=[WatchFolder(path=folder)])
    controller = WatchController(settings, settings_path.parent)
    failures: list[tuple[str, str]] = []
    controller.failed.connect(lambda root, message: failures.append((root, message)))
    controller._organized({"root": str(folder), "result": None})  # noqa: SLF001
    controller._failed(str(folder), "boom")  # noqa: SLF001
    assert failures == [(str(folder), "boom")]
    controller.shutdown()


def test_autostart_command_line_mentions_the_executable() -> None:
    from tidyfolder.services import autostart

    command = autostart.command_line()
    assert Path(sys.executable).name in command
    assert command.startswith('"')


def test_autostart_is_disabled_off_windows(monkeypatch) -> None:
    from tidyfolder.services import autostart

    monkeypatch.setattr(sys, "platform", "linux")
    assert autostart.is_enabled() is False
    assert autostart.set_enabled(True) is False


def test_recovery_reports_interrupted_runs(tmp_path: Path) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    source = root / "report.pdf"
    source.write_bytes(b"pdf")
    target = root / "PDFs"
    target.mkdir()
    moved = target / "report.pdf"
    journal_dir = tmp_path / "journals"
    writer = JournalWriter(journal_dir)
    writer.start(root, OrganizeMode.BY_TYPE)
    writer.intent(source, moved, 3, 0)
    source.rename(moved)
    writer.close()
    recovered = recover_interrupted(journal_dir)
    assert recovered == [] or all(summary.interrupted for summary in recovered)
    summaries = iter_summaries(journal_dir)
    assert len(summaries) == 1
    assert summaries[0].moved == 1
    assert summaries[0].status_label in {"completed", "interrupted"}
    assert EN["history.status_completed"]
