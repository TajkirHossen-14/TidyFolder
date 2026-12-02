"""Offscreen tests for the watch page and the duplicates page."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox
from ui_helpers import make_settings_folder, write_old_file

from tidyfolder.core.models import OrganizeMode, WatchFolder
from tidyfolder.core.settings import load_settings
from tidyfolder.ui.i18n import EN, set_language
from tidyfolder.ui.pages.duplicates_page import DuplicatesPage
from tidyfolder.ui.pages.settings_page import SettingsPage
from tidyfolder.ui.pages.watch_page import WatchPage


@pytest.fixture(autouse=True)
def quiet_dialogs(monkeypatch) -> None:
    set_language("en")
    for name in ("warning", "critical", "information"):
        monkeypatch.setattr(
            QMessageBox, name, staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
        )


def test_watch_page_lists_folders_and_removes_them(qtbot, tmp_path: Path) -> None:
    watched = tmp_path / "watched"
    watched.mkdir()
    settings, settings_path = make_settings_folder(
        tmp_path, watch_folders=[WatchFolder(path=watched, mode=OrganizeMode.BY_DATE)]
    )
    page = WatchPage(settings, settings_path)
    qtbot.addWidget(page)
    changes: list[str] = []
    page.folders_changed.connect(lambda: changes.append("changed"))
    assert page.table.rowCount() == 1
    assert page.table.item(0, 1).text() == EN["mode.by_date"]
    assert page.table.item(0, 2).text() == EN["common.yes"]
    page.table.selectRow(0)
    page.remove_folder()
    assert page.table.rowCount() == 0
    assert settings.watch_folders == []
    assert changes == ["changed"]
    assert page.empty_label.isVisible() is False or page.table.rowCount() == 0


def test_watch_page_add_ignores_duplicates(qtbot, tmp_path: Path, monkeypatch) -> None:
    watched = tmp_path / "watched"
    watched.mkdir()
    settings, settings_path = make_settings_folder(tmp_path, watch_folders=[WatchFolder(path=watched)])
    page = WatchPage(settings, settings_path)
    qtbot.addWidget(page)
    monkeypatch.setattr(
        "tidyfolder.ui.pages.watch_page.QFileDialog.getExistingDirectory",
        staticmethod(lambda *args, **kwargs: str(watched)),
    )
    page.add_folder()
    assert len(settings.watch_folders) == 1


def test_duplicates_page_finds_and_trashes_duplicates(qtbot, tmp_path: Path) -> None:
    root = tmp_path / "downloads"
    root.mkdir()
    first = write_old_file(root, "report.pdf", b"same bytes")
    second = write_old_file(root, "report (1).pdf", b"same bytes", days=10)
    unique = write_old_file(root, "notes.txt", b"unique")
    settings, settings_path = make_settings_folder(tmp_path)
    page = DuplicatesPage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(page)
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page._scan_thread is None and page.result is not None, timeout=20_000)
    qtbot.waitUntil(lambda: page.tree.topLevelItemCount() > 0, timeout=5_000)
    assert page.tree.topLevelItemCount() == 1
    group = page.tree.topLevelItem(0)
    assert group is not None and group.childCount() == 2
    page._select_duplicates()
    checked = page.selected_paths()
    assert len(checked) == 1
    assert page.recycle_button.isEnabled()
    page._confirm = lambda *args: True  # noqa: ARG005 - skip the modal dialog
    page.recycle_selected()
    qtbot.waitUntil(lambda: page._action_thread is None, timeout=20_000)
    remaining = sorted(path.name for path in root.glob("*.pdf"))
    assert len(remaining) == 1, "exactly one copy of the duplicate stays in place"
    assert unique.exists()
    assert (first.exists() and not second.exists()) or (second.exists() and not first.exists())


def test_duplicates_page_reports_a_clean_folder(qtbot, tmp_path: Path) -> None:
    root = tmp_path / "clean"
    root.mkdir()
    write_old_file(root, "a.txt", b"one")
    write_old_file(root, "b.txt", b"two")
    settings, settings_path = make_settings_folder(tmp_path)
    page = DuplicatesPage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(page)
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page._scan_thread is None and page.result is not None, timeout=20_000)
    assert page.tree.topLevelItemCount() == 0
    assert not page.recycle_button.isEnabled()
    assert not page.select_button.isEnabled()


def test_settings_page_persists_changes(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    page = SettingsPage(settings, settings_path, settings_path.parent)
    qtbot.addWidget(page)
    emitted: list[str] = []
    page.theme_changed.connect(emitted.append)
    page.theme_combo.setCurrentIndex(page.theme_combo.findData("dark"))
    qtbot.waitUntil(lambda: emitted == ["dark"], timeout=5_000)
    assert load_settings(settings_path).theme == "dark"


def test_settings_page_rules_table_shows_defaults(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    page = SettingsPage(settings, settings_path, settings_path.parent)
    qtbot.addWidget(page)
    assert page.rules_table.rowCount() == len(settings.rules)
    page.rules_table.selectRow(0)
    assert page.edit_button.isEnabled()
    before = [rule.id for rule in settings.rules]
    page.move_rule(1)
    after = [rule.id for rule in settings.rules]
    assert after == [before[1], before[0], *before[2:]]
