"""Bootstrap tests: logging, the crash hook and the single-instance socket."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from tidyfolder import app


class _StubWindow:
    def __init__(self) -> None:
        self.shown = 0

    def show_from_tray(self) -> None:
        self.shown += 1


def test_configure_logging_writes_a_rotating_file(tmp_path: Path) -> None:
    logger = logging.getLogger("tidyfolder.test.app")
    logger.setLevel(logging.INFO)
    root = logging.getLogger()
    before = list(root.handlers)
    app.configure_logging(tmp_path)
    try:
        logger.info("hello from the bootstrap test")
        for handler in logging.getLogger().handlers:
            handler.flush()
        log_file = tmp_path / "logs" / "tidyfolder.log"
        assert log_file.exists()
        assert "hello from the bootstrap test" in log_file.read_text(encoding="utf-8")
    finally:
        for handler in list(root.handlers):
            if handler not in before:
                root.removeHandler(handler)
                handler.close()


def test_single_instance_socket_round_trip(qtbot) -> None:
    window = _StubWindow()
    server = app._listen_for_second_instance(window)  # noqa: SLF001
    assert server is not None
    try:
        assert app._notify_running_instance() is True  # noqa: SLF001
        qtbot.waitUntil(lambda: window.shown == 1, timeout=5_000)
    finally:
        server.close()


def test_notify_without_a_server_returns_false(qtbot) -> None:
    from PySide6.QtNetwork import QLocalServer

    QLocalServer.removeServer(app.SERVER_NAME)
    assert app._notify_running_instance() is False  # noqa: SLF001


def test_excepthook_logs_and_never_raises(monkeypatch) -> None:
    shown: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "critical", staticmethod(lambda *args, **kwargs: shown.append(args[2]))
    )
    original = sys.excepthook
    try:
        app._install_excepthook()  # noqa: SLF001
        hook = sys.excepthook
        try:
            raise ValueError("boom")
        except ValueError:
            hook(*sys.exc_info())  # type: ignore[arg-type]
        assert shown, "a message box is offered for unexpected errors"
        hook(KeyboardInterrupt, KeyboardInterrupt(), None)
    finally:
        sys.excepthook = original
