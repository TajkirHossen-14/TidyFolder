"""Background QThreads. All file-system work happens off the UI thread."""

from __future__ import annotations

import logging
import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

from tidyfolder.core.duplicates import DuplicateScanResult, find_duplicates, move_duplicates, trash_files
from tidyfolder.core.executor import execute
from tidyfolder.core.journal import JournalWriter
from tidyfolder.core.models import OrganizeMode, Plan
from tidyfolder.core.planner import build_plan
from tidyfolder.core.safety import SafetyLevel, check_folder
from tidyfolder.core.scanner import ScanOptions, scan
from tidyfolder.core.settings import Settings
from tidyfolder.core.undo import UndoResult, undo_run

LOGGER = logging.getLogger(__name__)


class ScanThread(QThread):
    progress = Signal(int)
    scanned = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, root: Path, settings: Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.root = root
        self.settings = settings
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        options = self.settings.plan_options()
        scan_options = ScanOptions(
            include_subfolders=options.include_subfolders,
            max_depth=options.max_depth,
            skip_hidden=options.skip_hidden,
            skip_shortcuts=options.skip_shortcuts,
            ignore_patterns=options.ignore_patterns,
        )
        skipped: list = []
        try:
            entries = list(
                scan(
                    self.root,
                    scan_options,
                    cancel_event=self.cancel_event,
                    on_progress=self.progress.emit,
                    skipped=skipped,
                )
            )
            if self.cancel_event.is_set():
                self.cancelled.emit()
                return
            plan = build_plan(
                entries,
                self.root,
                options,
                skipped=skipped,
                cancel_event=self.cancel_event,
                on_progress=self.progress.emit,
            )
        except Exception as exc:  # noqa: BLE001 - report any engine failure to the UI
            LOGGER.exception("Scan failed for %s", self.root)
            if self.cancel_event.is_set():
                self.cancelled.emit()
            else:
                self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        if self.cancel_event.is_set():
            self.cancelled.emit()
        else:
            self.scanned.emit(plan)


class ExecuteThread(QThread):
    progress = Signal(int, int, str)
    completed = Signal(object, str)
    failed = Signal(str)

    def __init__(self, plan: Plan, journal_dir: Path, source: str = "manual") -> None:
        super().__init__()
        self.plan = plan
        self.journal_dir = journal_dir
        self.source = source
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        writer = JournalWriter(self.journal_dir, source=self.source)
        try:
            result = execute(
                self.plan,
                writer,
                on_progress=lambda done, total, path, _bytes: self.progress.emit(
                    done, total, path.name if path is not None else ""
                ),
                cancel_event=self.cancel_event,
            )
        except Exception as exc:  # noqa: BLE001 - never let a worker crash silently
            LOGGER.exception("Organize run failed")
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        finally:
            writer.close()
        self.completed.emit(result, str(writer.path))


class UndoThread(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, journal_path: Path) -> None:
        super().__init__()
        self.journal_path = journal_path
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            result = undo_run(self.journal_path, cancel_event=self.cancel_event)
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Undo failed for %s", self.journal_path)
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        self.completed.emit(result)


class AutoOrganizeThread(QThread):
    completed = Signal(object)
    failed = Signal(str, str)

    def __init__(self, root: Path, mode: OrganizeMode, settings: Settings, data_dir: Path) -> None:
        super().__init__()
        self.root = root
        self.mode = mode
        self.settings = settings
        self.data_dir = data_dir
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            report = check_folder(self.root, data_dir=self.data_dir, count_files=False)
            if report.level is SafetyLevel.BLOCK:
                self.failed.emit(str(self.root), "; ".join(report.reasons))
                return
            options = replace(
                self.settings.plan_options(),
                mode=self.mode,
                include_subfolders=False,
            )
            entries = list(
                scan(
                    self.root,
                    ScanOptions(
                        include_subfolders=False,
                        skip_hidden=options.skip_hidden,
                        skip_shortcuts=options.skip_shortcuts,
                        ignore_patterns=options.ignore_patterns,
                    ),
                    cancel_event=self.cancel_event,
                )
            )
            plan = build_plan(entries, self.root, options, cancel_event=self.cancel_event)
            if self.cancel_event.is_set() or not plan.active_items:
                return
            writer = JournalWriter(self.data_dir / "journals", source="watch")
            try:
                result = execute(plan, writer, cancel_event=self.cancel_event)
            finally:
                writer.close()
            self.completed.emit(
                {"root": str(self.root), "result": result, "journal": str(writer.path), "planned": len(plan.active_items)}
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Automatic organize failed for %s", self.root)
            self.failed.emit(str(self.root), str(exc) or exc.__class__.__name__)


class DuplicateThread(QThread):
    progress = Signal(int, int)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, root: Path, recursive: bool, cancel_event: threading.Event | None = None) -> None:
        super().__init__()
        self.root = root
        self.recursive = recursive
        self.cancel_event = cancel_event or threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            result: DuplicateScanResult = find_duplicates(
                self.root,
                recursive=self.recursive,
                cancel_event=self.cancel_event,
                on_progress=self.progress.emit,
            )
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Duplicate scan failed for %s", self.root)
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        self.completed.emit(result)


class DuplicateActionThread(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(
        self, paths: list[Path], destination: Path | None, cancel_event: threading.Event | None = None
    ) -> None:
        super().__init__()
        self.paths = paths
        self.destination = destination
        self.cancel_event = cancel_event or threading.Event()

    def run(self) -> None:
        try:
            if self.destination is None:
                failures = trash_files(self.paths, cancel_event=self.cancel_event)
            else:
                failures = move_duplicates(self.paths, self.destination, cancel_event=self.cancel_event)
        except Exception as exc:  # noqa: BLE001
            LOGGER.exception("Duplicate action failed")
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        self.completed.emit(failures)


def describe_undo(result: UndoResult) -> tuple[int, int, int, int, bool]:
    """Return counts used by the History page toast."""
    return result.restored, result.conflicts, result.skipped, result.modified, result.cancelled
