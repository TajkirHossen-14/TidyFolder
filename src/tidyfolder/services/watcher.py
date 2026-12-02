"""Watch folders with watchdog and debounce bursts of file events."""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from tidyfolder.core.models import WatchFolder

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class WatchEvent:
    """Files that settled in one watched folder."""

    folder: WatchFolder
    paths: tuple[Path, ...]


@dataclass(slots=True)
class _Pending:
    folder: WatchFolder
    paths: set[Path] = field(default_factory=set)
    last_event: float = 0.0


class _Handler(FileSystemEventHandler):
    def __init__(self, service: WatchService, folder: WatchFolder) -> None:
        super().__init__()
        self.service = service
        self.folder = folder

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        if event.event_type not in ("created", "modified", "moved", "closed"):
            return
        raw = getattr(event, "dest_path", None) or event.src_path
        try:
            path = Path(os.fsdecode(raw))
        except (TypeError, ValueError):
            return
        self.service._note(self.folder, path)  # noqa: SLF001


class WatchService:
    """Owns one watchdog observer and debounces file changes into events.

    The service is Qt-free. The UI polls :meth:`drain` from a timer and
    starts an organize worker for each returned event.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, _Pending] = {}
        self._due: list[WatchEvent] = []
        self._settle = 10.0
        self._observer: Any | None = None
        self._worker: threading.Thread | None = None
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._folders: list[WatchFolder] = []

    @property
    def running(self) -> bool:
        return self._observer is not None

    def start(self, folders: list[WatchFolder], settle_seconds: int) -> None:
        self.stop()
        self._folders = list(folders)
        self._settle = max(1.0, float(settle_seconds))
        self._stop.clear()
        self._wake.clear()
        observer = Observer()
        scheduled = 0
        for folder in self._folders:
            if not folder.enabled or not folder.path.is_dir():
                continue
            try:
                observer.schedule(_Handler(self, folder), str(folder.path), recursive=folder.recursive)
                scheduled += 1
            except OSError:
                LOGGER.warning("Could not watch %s", folder.path, exc_info=True)
        if scheduled == 0:
            LOGGER.info("No watch folders are available; watcher stays idle")
            return
        observer.daemon = True
        observer.start()
        self._observer = observer
        self._worker = threading.Thread(target=self._loop, name="tidyfolder-watch", daemon=True)
        self._worker.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except RuntimeError:
                pass
            self._observer = None
        worker = self._worker
        self._worker = None
        if worker is not None and worker.is_alive():
            worker.join(timeout=2)
        with self._lock:
            self._pending.clear()
            self._due.clear()

    def update(self, folders: list[WatchFolder], settle_seconds: int) -> None:
        self.start(folders, settle_seconds)

    def _note(self, folder: WatchFolder, path: Path) -> None:
        now = time.monotonic()
        key = str(folder.path)
        with self._lock:
            pending = self._pending.get(key)
            if pending is None:
                pending = _Pending(folder=folder)
                self._pending[key] = pending
            pending.paths.add(path)
            pending.last_event = now
        self._wake.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            timeout = 0.5
            now = time.monotonic()
            with self._lock:
                due_keys = [key for key, item in self._pending.items() if now - item.last_event >= self._settle]
                for key in due_keys:
                    item = self._pending.pop(key)
                    self._due.append(WatchEvent(folder=item.folder, paths=tuple(sorted(item.paths, key=str))))
                if self._pending:
                    soonest = min(item.last_event for item in self._pending.values())
                    timeout = max(0.05, min(0.5, soonest + self._settle - now))
            self._wake.wait(timeout)
            self._wake.clear()

    def drain(self) -> list[WatchEvent]:
        """Return settled events and clear the queue."""
        with self._lock:
            events = list(self._due)
            self._due.clear()
            return events

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)
