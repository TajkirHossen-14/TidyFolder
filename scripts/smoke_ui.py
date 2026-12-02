"""Offscreen construction smoke test for the UI (not part of the app)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication

from tidyfolder.core.settings import Settings, save_settings
from tidyfolder.ui.main_window import MainWindow


def main() -> None:
    app = QApplication([])
    folder = Path(tempfile.mkdtemp(prefix="tidyfolder-ui-"))
    settings = Settings()
    settings_file = folder / "settings.json"
    save_settings(settings_file, settings)
    window = MainWindow(settings, settings_file, folder)
    window.show()
    app.processEvents()
    for index in range(5):
        window._switch_page(index)
        app.processEvents()
    print("window", window.windowTitle(), "pages", window.stack.count())
    window.shutdown()


if __name__ == "__main__":
    main()
