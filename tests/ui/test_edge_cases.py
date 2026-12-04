"""Spec-level edge cases: suffixes, cancellation, stale plans, big folders, layout."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from ui_helpers import make_settings_folder, write_old_file

from tidyfolder.core.executor import execute
from tidyfolder.core.journal import JournalWriter
from tidyfolder.core.planner import build_plan
from tidyfolder.core.scanner import ScanOptions, scan
from tidyfolder.core.settings import load_settings
from tidyfolder.core.undo import undo_run
from tidyfolder.ui.i18n import EN, tr
from tidyfolder.ui.main_window import MainWindow
from tidyfolder.ui.pages.duplicates_page import DuplicatesPage
from tidyfolder.ui.pages.history_page import HistoryPage
from tidyfolder.ui.pages.organize_page import OrganizePage
from tidyfolder.ui.pages.settings_page import SettingsPage
from tidyfolder.ui.pages.watch_page import WatchPage


@pytest.fixture(autouse=True)
def quiet_dialogs(monkeypatch) -> None:
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(
            QMessageBox, name, staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
        )


def _plan(root: Path, settings):
    options = settings.plan_options()
    entries = list(scan(root, ScanOptions(ignore_patterns=options.ignore_patterns)))
    return build_plan(entries, root, options), options


def test_plan_for_awkward_files(qtbot, tmp_path: Path, make_file) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    make_file("backup.tar.gz", folder=root)
    make_file("app.ts", folder=root)
    make_file("mystery.qqq", folder=root)
    make_file("no_extension", folder=root)
    settings, settings_path = make_settings_folder(tmp_path, confirm_before_run=False)
    page = OrganizePage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(page)
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page.plan is not None and not page._busy_kind, timeout=15_000)
    plan = page.plan
    assert plan is not None
    categories = {item.name: item.category for item in plan.items}
    assert categories["backup.tar.gz"] == "Archives"
    assert categories["app.ts"] == "Code & Data"
    assert categories["mystery.qqq"] == "Others"
    assert categories["no_extension"] == "Others"
    destinations = {item.name: item.dest.parent.name for item in plan.items}
    assert destinations["app.ts"] != "Videos"


def test_cancel_scan_is_immediate(qtbot, tmp_path: Path) -> None:
    root = tmp_path / "big"
    root.mkdir()
    for index in range(400):
        write_old_file(root, f"file{index:03d}.txt", b"x")
    settings, settings_path = make_settings_folder(tmp_path)
    page = OrganizePage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(page)
    page.set_folder(root)
    page.start_scan()
    page.cancel_work()
    started = time.monotonic()
    qtbot.waitUntil(lambda: not page._busy_kind, timeout=10_000)
    assert time.monotonic() - started < 5
    assert page.plan is None


def test_stale_plan_is_revalidated(tmp_path: Path, make_file) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    report = make_file("report.pdf", folder=root)
    settings, settings_path = make_settings_folder(tmp_path)
    plan, _options = _plan(root, settings)
    report.write_bytes(b"a lot more data than before")
    stamp = time.time() - 60 * 86400
    os.utime(report, (stamp, stamp))
    writer = JournalWriter(settings_path.parent / "journals")
    try:
        result = execute(plan, writer)
    finally:
        writer.close()
    assert result.moved == 0
    assert result.skipped == 1
    assert report.exists()


def test_second_undo_is_a_noop(tmp_path: Path, make_file) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    report = make_file("report.pdf", folder=root)
    settings, settings_path = make_settings_folder(tmp_path)
    plan, _options = _plan(root, settings)
    writer = JournalWriter(settings_path.parent / "journals")
    try:
        execute(plan, writer)
    finally:
        writer.close()
    first = undo_run(writer.path)
    second = undo_run(writer.path)
    assert first.restored == 1
    assert second.restored == 0
    assert second.already_undone
    assert report.exists()


def test_large_folder_is_virtualized(qtbot, tmp_path: Path, make_file) -> None:
    root = tmp_path / "huge"
    root.mkdir()
    for index in range(1500):
        make_file(f"photo{index:04d}.jpg", folder=root)
    settings, settings_path = make_settings_folder(tmp_path)
    page = OrganizePage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(page)
    page.show()
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page.plan is not None and not page._busy_kind, timeout=60_000)
    assert page.model.rowCount() == 1500
    viewport = page.table.viewport()
    assert page.table.rowHeight(0) < viewport.height(), "only a screenful of rows is laid out at once"
    started = time.monotonic()
    page.table.scrollToBottom()
    QApplication.processEvents()
    assert time.monotonic() - started < 2


def _visible_texts(page) -> list[tuple[str, object]]:
    from PySide6.QtWidgets import QPushButton

    return [(w.text()[:24], w) for w in page.findChildren(QPushButton) if w.text()]


def _offenders(widgets: list[tuple[str, object]]) -> list[str]:
    app = QApplication.instance()
    assert app is not None
    metrics = app.fontMetrics()
    offenders = []
    for key, widget in widgets:
        text = widget.text()
        if not text or getattr(widget, "wordWrap", lambda: False)():
            continue
        needed = metrics.horizontalAdvance(text) + 12
        if needed > widget.sizeHint().width() + 1:
            offenders.append(f"{key}: {text!r}")
    return offenders


def test_no_button_or_label_text_is_clipped(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    window = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(window)
    window.show()
    try:
        pages = [
            window.organize_page,
            window.watch_page,
            window.duplicates_page,
            window.history_page,
            window.settings_page,
        ]
        for page in pages:
            window.stack.setCurrentWidget(page)
            window.resize(1360, 780)
            QApplication.processEvents()
            assert _offenders(_visible_texts(page)) == []
            assert all(button.sizeHint().width() <= button.width() for button in window.nav_buttons)
            needed = page.minimumSizeHint().width()
            assert page.width() >= needed, f"{type(page).__name__} needs {needed}px but has {page.width()}px"
    finally:
        window.shutdown()



def test_multi_line_copy_uses_real_line_breaks() -> None:
    for key in ("organize.empty_body", "organize.confirm_body", "settings.about_text"):
        assert "\n" in EN[key]
        assert "\\n" not in EN[key], f"{key} would show a literal backslash-n"


def test_english_strings_are_used() -> None:
    assert tr("nav.history") == EN["nav.history"]
    assert tr("nav.history").isascii()


def test_theme_choice_survives_a_restart(qtbot, tmp_path: Path) -> None:
    first_folder = tmp_path / "first"
    first_folder.mkdir()
    settings, settings_path = make_settings_folder(first_folder)
    window = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(window)
    window.settings_page.theme_combo.setCurrentIndex(window.settings_page.theme_combo.findData("dark"))
    qtbot.waitUntil(lambda: settings.theme == "dark", timeout=5_000)
    window.shutdown()
    assert load_settings(settings_path).theme == "dark"
    second_folder = tmp_path / "second"
    second_folder.mkdir()
    again, again_path = make_settings_folder(second_folder, theme="dark")
    window2 = MainWindow(again, again_path, again_path.parent)
    qtbot.addWidget(window2)
    try:
        app = QApplication.instance()
        assert app is not None
        assert app.palette().window().color().name().upper() == "#0B1020"
    finally:
        window2.shutdown()


def test_pages_fit_inside_the_window(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    settings_page = SettingsPage(settings, settings_path, settings_path.parent)
    qtbot.addWidget(settings_page)
    settings_page.resize(1100, 700)
    settings_page.show()
    QApplication.processEvents()
    assert settings_page.rules_table.width() <= settings_page.width()
    assert settings_page.rules_table.columnCount() >= 2
    history = HistoryPage(settings, settings_path.parent / "journals")
    qtbot.addWidget(history)
    watch = WatchPage(settings, settings_path)
    qtbot.addWidget(watch)
    dups = DuplicatesPage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(dups)
    assert watch.table.columnCount() == 4
    assert dups.tree.columnCount() == 4

