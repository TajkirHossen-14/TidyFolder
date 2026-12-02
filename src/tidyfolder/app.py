"""Qt application bootstrap, single instance and logging."""

from __future__ import annotations

import contextlib
import logging
import logging.handlers
import sys
from pathlib import Path
from types import TracebackType

from PySide6.QtCore import QLocale, QStandardPaths
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from tidyfolder import __version__
from tidyfolder.constants import APP_ID, APP_NAME, ORG_NAME
from tidyfolder.core.paths import ensure_data_dirs, log_dir, resolve_data_dir, settings_path
from tidyfolder.core.settings import load_settings
from tidyfolder.ui.i18n import set_language, tr
from tidyfolder.ui.main_window import MainWindow

LOGGER = logging.getLogger(__name__)

SERVER_NAME = APP_ID


def configure_logging(data_dir: Path) -> None:
    folder = log_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        folder / "tidyfolder.log",
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    logging.captureWarnings(True)


def _install_excepthook() -> None:
    def hook(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        LOGGER.error("Unhandled exception", exc_info=(exc_type, exc, tb))
        with contextlib.suppress(Exception):  # never recurse while handling a crash
            QMessageBox.critical(None, tr("dialog.error_title"), tr("dialog.unexpected"))

    sys.excepthook = hook


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:  # noqa: BLE001 - purely cosmetic
        LOGGER.debug("Could not set the Windows AppUserModelID", exc_info=True)


def _notify_running_instance() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(400):
        return False
    socket.write(b"show")
    socket.flush()
    socket.waitForBytesWritten(400)
    socket.disconnectFromServer()
    return True


def _listen_for_second_instance(window: MainWindow) -> QLocalServer | None:
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    if not server.listen(SERVER_NAME):
        LOGGER.warning("Could not create the single-instance socket: %s", server.errorString())
        return None

    def new_connection() -> None:
        connection = server.nextPendingConnection()
        if connection is not None:
            connection.readyRead.connect(lambda: connection.readAll())
            connection.disconnected.connect(connection.deleteLater)
        window.show_from_tray()

    server.newConnection.connect(new_connection)
    return server


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    minimized = "--minimized" in args
    qt_args = [arg for arg in args if arg != "--minimized"]

    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(ORG_NAME)
    QApplication.setApplicationVersion(__version__)
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle("Fusion")
    _set_windows_app_id()

    icon_path = Path(__file__).resolve().parent / "assets" / "icon.png"
    icon = QIcon(str(icon_path))
    app.setWindowIcon(icon)

    if _notify_running_instance():
        LOGGER.info("Another instance is already running; asked it to show")
        return 0

    requested = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    data_dir = resolve_data_dir(requested if requested else None)
    try:
        ensure_data_dirs(data_dir)
    except OSError:
        data_dir = Path.home() / "TidyFolder"
        ensure_data_dirs(data_dir)
    configure_logging(data_dir)
    LOGGER.info("Starting %s %s with data in %s", APP_NAME, __version__, data_dir)

    settings = load_settings(settings_path(data_dir))
    if settings.language == "system":
        set_language("bn" if QLocale.system().language() == QLocale.Language.Bengali else "en")
    else:
        set_language(settings.language)

    window = MainWindow(settings, settings_path(data_dir), data_dir)
    _install_excepthook()
    server = _listen_for_second_instance(window)
    app.aboutToQuit.connect(window.shutdown)
    if minimized and window.tray is not None:
        window.hide()
    else:
        window.show()
    exit_code = app.exec()
    if server is not None:
        server.close()
    return int(exit_code)


if __name__ == "__main__":
    sys.exit(main())
