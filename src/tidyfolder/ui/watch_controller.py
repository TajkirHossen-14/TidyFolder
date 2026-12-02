"""Connect the Qt-free watcher to automatic organize workers."""

from __future__ import annotations

from collections import deque
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from tidyfolder.core.models import WatchFolder
from tidyfolder.core.settings import Settings
from tidyfolder.services.watcher import WatchService
from tidyfolder.ui.i18n import tr
from tidyfolder.ui.workers import AutoOrganizeThread


class WatchController(QObject):
    organized = Signal(object)
    failed = Signal(str, str)
    activity = Signal(str)

    def __init__(self, settings: Settings, data_dir: Path) -> None:
        super().__init__()
        self.settings = settings
        self.data_dir = data_dir
        self.service = WatchService()
        self._queue: deque[WatchFolder] = deque()
        self._active: AutoOrganizeThread | None = None
        self._active_folder: Path | None = None
        self._running = False
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._poll)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.service.start(self.settings.watch_folders, self.settings.watch_settle_seconds)
        self.timer.start()

    def restart(self) -> None:
        self._queue.clear()
        enabled = [folder for folder in self.settings.watch_folders if folder.enabled and folder.path.is_dir()]
        if not enabled:
            self.timer.stop()
            self._running = False
            self.service.stop()
            return
        self._running = True
        self.service.start(self.settings.watch_folders, self.settings.watch_settle_seconds)
        self.timer.start()

    def shutdown(self) -> None:
        self._running = False
        self.timer.stop()
        self.service.stop()
        self._queue.clear()
        thread = self._active
        if thread is not None:
            thread.cancel()
            thread.wait(5000)
        self._active = None

    def _poll(self) -> None:
        for event in self.service.drain():
            if not event.folder.enabled:
                continue
            key = event.folder.path
            if self._active_folder == key or any(item.path == key for item in self._queue):
                continue
            self._queue.append(event.folder)
            self.activity.emit(tr("watch.activity", folder=event.folder.path.name))
        self._start_next()

    def _start_next(self) -> None:
        if self._active is not None or not self._queue:
            return
        folder = self._queue.popleft()
        thread = AutoOrganizeThread(folder.path, folder.mode, self.settings, self.data_dir)
        thread.completed.connect(self._organized)
        thread.failed.connect(self._failed)
        thread.finished.connect(self._finished)
        thread.finished.connect(thread.deleteLater)
        self._active = thread
        self._active_folder = folder.path
        thread.start()

    def _organized(self, payload: object) -> None:
        self.organized.emit(payload)

    def _failed(self, root: str, message: str) -> None:
        self.failed.emit(root, message)

    def _finished(self) -> None:
        self._active = None
        self._active_folder = None
        if self._running:
            self._start_next()
