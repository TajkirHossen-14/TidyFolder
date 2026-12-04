"""Offscreen tests for the preview, organize and undo flow."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox
from ui_helpers import make_settings_folder

from tidyfolder.ui.pages.organize_page import OrganizePage


@pytest.fixture(autouse=True)
def english(monkeypatch) -> None:
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "critical", staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *args, **kwargs: QMessageBox.StandardButton.Ok))


def _page(qtbot, tmp_path: Path, settings, settings_path: Path) -> OrganizePage:
    page = OrganizePage(settings, settings_path.parent, settings_path)
    qtbot.addWidget(page)
    return page


def test_scan_builds_a_preview_without_touching_files(qtbot, tmp_path: Path, make_file) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    make_file("report.pdf", folder=root)
    make_file("photo.jpg", folder=root)
    make_file("archive.tar.gz", folder=root)
    settings, settings_path = make_settings_folder(tmp_path, confirm_before_run=False)
    page = _page(qtbot, tmp_path, settings, settings_path)
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page.plan is not None and not page._busy_kind, timeout=10_000)
    assert page.plan is not None
    assert page.model.rowCount() >= 3
    assert page.stack.currentWidget() is page.table
    assert page.run_button.isEnabled()
    assert (root / "report.pdf").exists(), "preview must not move anything"


def test_preview_first_badge_explains_the_preview_flow(qtbot, tmp_path: Path, monkeypatch) -> None:
    shown: list[tuple] = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        staticmethod(lambda *args: shown.append(args) or QMessageBox.StandardButton.Ok),
    )
    settings, settings_path = make_settings_folder(tmp_path)
    page = _page(qtbot, tmp_path, settings, settings_path)
    assert page.preview_help_button is page.badge_label
    assert page.badge_label.text() == "PREVIEW FIRST"

    page.preview_help_button.click()

    assert len(shown) == 1
    _, title, body = shown[0]
    assert title == "Preview first"
    assert "Scan folder" in body
    assert "Organize N files" in body
    assert chr(92) + "n" not in body
    assert chr(10) in body


def test_organize_and_undo_round_trip(qtbot, tmp_path: Path, make_file) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    report = make_file("report.pdf", folder=root)
    song = make_file("song.mp3", folder=root)
    settings, settings_path = make_settings_folder(tmp_path, confirm_before_run=False)
    page = _page(qtbot, tmp_path, settings, settings_path)
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page.plan is not None and not page._busy_kind, timeout=10_000)

    page.run_plan()
    qtbot.waitUntil(lambda: not page._busy_kind and page.last_journal is not None, timeout=10_000)
    assert not report.exists()
    assert not song.exists()
    assert (root / "PDFs" / "report.pdf").exists()
    assert (root / "Audio" / "song.mp3").exists()
    assert page.banner.isHidden() is False

    page.undo_last_run()
    qtbot.waitUntil(lambda: not page._busy_kind and page.last_journal is None, timeout=10_000)
    assert report.exists()
    assert song.exists()
    assert not (root / "PDFs").exists()
    assert page.last_journal is None


def test_deselect_prevents_a_move(qtbot, tmp_path: Path, make_file) -> None:
    root = tmp_path / "messy"
    root.mkdir()
    file = make_file("report.pdf", folder=root)
    settings, settings_path = make_settings_folder(tmp_path, confirm_before_run=False)
    page = _page(qtbot, tmp_path, settings, settings_path)
    page.set_folder(root)
    page.start_scan()
    qtbot.waitUntil(lambda: page.plan is not None and not page._busy_kind, timeout=10_000)
    page.deselect_rows()
    assert page.selected_count() == 0
    page.run_plan()  # nothing selected: asks the user, never moves
    assert file.exists()


def test_drop_sets_the_folder(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    page = _page(qtbot, tmp_path, settings, settings_path)

    class _Url:
        def __init__(self, path: Path) -> None:
            self.path = path

        def isLocalFile(self) -> bool:
            return True

        def toLocalFile(self) -> str:
            return str(self.path)

    class _Mime:
        def __init__(self, path: Path) -> None:
            self.path = path

        def hasUrls(self) -> bool:
            return True

        def urls(self) -> list[_Url]:
            return [_Url(self.path)]

    class _Event:
        def __init__(self, path: Path) -> None:
            self.mime = _Mime(path)
            self.accepted = False

        def mimeData(self):
            return self.mime

        def acceptProposedAction(self) -> None:
            self.accepted = True

    target = tmp_path / "dropme"
    target.mkdir()
    event = _Event(target)
    page.dropEvent(event)
    assert page.folder_combo.currentText() == str(target)
    assert event.accepted
    qtbot.waitUntil(lambda: not page._busy_kind, timeout=10_000)


def test_scan_failure_is_reported(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    page = _page(qtbot, tmp_path, settings, settings_path)
    page.folder_combo.setCurrentText(str(tmp_path / "missing"))
    page.start_scan()
    # No worker is started for a missing folder; the page stays idle.
    assert page._scan_thread is None
    assert not page.run_button.isEnabled()
