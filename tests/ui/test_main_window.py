"""Offscreen tests for the application shell."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox
from ui_helpers import make_settings_folder

from tidyfolder import __version__
from tidyfolder.core.journal import JournalWriter
from tidyfolder.core.models import OrganizeMode, WatchFolder
from tidyfolder.core.settings import load_settings
from tidyfolder.ui.i18n import EN, set_language, tr
from tidyfolder.ui.main_window import MainWindow


@pytest.fixture
def window(qtbot, tmp_path: Path):
    settings, settings_path = make_settings_folder(tmp_path)
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    yield win
    win.shutdown()
    set_language("en")


def test_window_builds_every_page(window: MainWindow) -> None:
    assert window.stack.count() == 5
    labels = [button.text() for button in window.nav_buttons]
    assert labels == [EN["nav.organize"], EN["nav.watch"], EN["nav.duplicates"], EN["nav.history"], EN["nav.settings"]]
    assert window.version_label.text() == EN["sidebar.version"].format(version=__version__)


def test_navigation_switches_pages(window: MainWindow) -> None:
    for index in range(5):
        window._switch_page(index)
        assert window.stack.currentIndex() == index
        assert window.nav_buttons[index].isChecked()
    window._switch_page(99)
    assert window.stack.currentIndex() == 4


def test_language_switch_updates_the_shell(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path, language="bn")
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    try:
        assert win.nav_buttons[0].text() != EN["nav.organize"]
        assert win.file_menu.title().replace("&", "")
        win.settings_page.language_changed.emit("en")
        assert win.nav_buttons[0].text() == EN["nav.organize"]
        assert win.organize_page.title_label.text() == EN["organize.title"]
    finally:
        win.shutdown()
        set_language("en")


def test_theme_is_applied_from_settings(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path, theme="dark")
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    try:
        app = QApplication.instance()
        assert app is not None
        background = app.palette().window().color().name().upper()
        assert background == "#101619"
        win.settings_page.theme_changed.emit("light")
        assert app.palette().window().color().name().upper() == "#F4F6F7"
    finally:
        win.shutdown()


def test_window_state_is_saved_on_shutdown(window: MainWindow, qtbot) -> None:
    window.resize(1100, 700)
    window.shutdown()
    reloaded = load_settings(window.settings_path)
    assert reloaded.window_geometry


def test_recovery_banner_appears_for_a_crashed_run(qtbot, tmp_path: Path) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    root = tmp_path / "messy"
    root.mkdir()
    source = root / "report.pdf"
    source.write_bytes(b"pdf")
    target = root / "PDFs"
    target.mkdir()
    moved = target / "report.pdf"
    writer = JournalWriter(settings_path.parent / "journals")
    writer.start(root, OrganizeMode.BY_TYPE)
    writer.mkdir(target)
    writer.intent(source, moved, 3, 0)
    source.rename(moved)  # the move happened, but the process died before "done"
    writer.close()

    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    try:
        assert win.history_page.banner.isHidden() is False
        assert EN["history.recovered"] == win.history_page.banner.text()
        assert win.history_page.model.rowCount() == 1
        summary = win.history_page.model.summary_at(0)
        assert summary is not None
        assert summary.moved == 1
    finally:
        win.shutdown()


def test_close_to_tray_hides_instead_of_quitting(qtbot, tmp_path: Path, monkeypatch) -> None:
    from PySide6.QtGui import QCloseEvent

    settings, settings_path = make_settings_folder(tmp_path, close_to_tray=True)
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    try:
        if win.tray is None:
            pytest.skip("system tray is not available in this environment")
        win.show()
        event = QCloseEvent()
        win.closeEvent(event)
        assert event.isAccepted() is False
        assert win.isHidden()
    finally:
        win.quit_application()


def test_quit_ignores_close_to_tray(qtbot, tmp_path: Path) -> None:
    from PySide6.QtGui import QCloseEvent

    settings, settings_path = make_settings_folder(tmp_path, close_to_tray=True)
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    win._quitting = True
    event = QCloseEvent()
    win.closeEvent(event)
    assert event.isAccepted()


def test_watch_folders_restart_the_watcher(qtbot, tmp_path: Path, monkeypatch) -> None:
    watched = tmp_path / "watched"
    watched.mkdir()
    settings, settings_path = make_settings_folder(tmp_path)
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    calls: list[tuple] = []
    monkeypatch.setattr(win.watch_controller, "restart", lambda: calls.append(("restart",)))
    try:
        win.settings.watch_folders.append(WatchFolder(path=watched))
        win._watch_folders_changed()
        assert calls == [("restart",)]
        assert win.status_label.text() == EN["status.watching"].format(count=1)
        win.settings.watch_folders.clear()
        win._watch_folders_changed()
        assert win.status_label.text() == EN["status.ready"]
    finally:
        win.shutdown()


def test_watch_organized_shows_a_notification(qtbot, tmp_path: Path, monkeypatch) -> None:
    settings, settings_path = make_settings_folder(tmp_path)
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)

    class _Result:
        moved = 3

    messages: list[tuple] = []

    class _Tray:
        def showMessage(self, *args):
            messages.append(args)

        def hide(self) -> None:
            return None

    monkeypatch.setattr(win, "tray", _Tray())
    try:
        win._watch_organized({"root": tmp_path / "downloads", "result": _Result()})
        assert messages
        assert messages[0][0] == EN["tray.notify_title"].format(folder="downloads")
        win._watch_organized("not a dict")
        win._watch_failed(str(tmp_path), "boom")
        assert win.status_label.text() == "boom"
    finally:
        win.shutdown()


def test_autostart_failure_is_reported(qtbot, tmp_path: Path, monkeypatch) -> None:
    settings, settings_path = make_settings_folder(tmp_path, start_with_system=False)
    win = MainWindow(settings, settings_path, settings_path.parent)
    qtbot.addWidget(win)
    warnings: list[tuple] = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        staticmethod(lambda *args, **kwargs: warnings.append(args) or QMessageBox.StandardButton.Ok),
    )
    monkeypatch.setattr("tidyfolder.ui.main_window.autostart.set_enabled", lambda enabled: False)
    try:
        win.settings.start_with_system = True
        win._defaults_changed()
        assert warnings
        assert warnings[0][2] == tr("settings.autostart_failed")
    finally:
        win.shutdown()


def test_about_dialog_uses_translated_text(window: MainWindow, monkeypatch) -> None:
    shown: list[tuple] = []
    monkeypatch.setattr(QMessageBox, "about", staticmethod(lambda *args: shown.append(args)))
    window._about()
    assert shown
    assert "TidyFolder" in shown[0][2]
