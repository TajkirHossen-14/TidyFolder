"""History: every run, with safe undo."""

from __future__ import annotations

import contextlib
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from tidyfolder.core.journal import RunSummary, iter_summaries, prune_journals
from tidyfolder.core.settings import Settings
from tidyfolder.ui.components import NoticeCard
from tidyfolder.ui.formatting import format_datetime
from tidyfolder.ui.i18n import tr, translate_status
from tidyfolder.ui.icons import empty_clock_icon
from tidyfolder.ui.models import HistoryTableModel
from tidyfolder.ui.workers import UndoThread


class HistoryPage(QWidget):
    activity = Signal(str)

    def __init__(self, settings: Settings, journal_dir: Path) -> None:
        super().__init__()
        self.settings = settings
        self.journal_dir = journal_dir
        self._undo_thread: UndoThread | None = None
        self._build()
        self.retranslate()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 26, 32, 22)
        outer.setSpacing(16)

        header = QHBoxLayout()
        header_text = QVBoxLayout()
        self.title_label = QLabel()
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("PageSubtitle")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setMaximumWidth(540)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        header_text.addWidget(self.title_label)
        header_text.addWidget(self.subtitle_label)
        header.addLayout(header_text)
        self.refresh_button = QPushButton()
        self.refresh_button.clicked.connect(self.refresh)
        self.open_button = QPushButton()
        self.open_button.clicked.connect(self.open_selected_folder)
        self.undo_button = QPushButton()
        self.undo_button.setProperty("role", "primary")
        self.undo_button.clicked.connect(self.undo_selected)
        self.undo_button.setEnabled(False)
        for button in (self.refresh_button, self.open_button, self.undo_button):
            button.setMinimumHeight(38)
        header.addStretch(1)
        header.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignTop)
        header.addWidget(self.open_button, 0, Qt.AlignmentFlag.AlignTop)
        header.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(header)

        self.banner = NoticeCard()
        outer.addWidget(self.banner)

        self.empty_state = QFrame()
        self.empty_state.setObjectName("Card")
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setSpacing(2)
        empty_layout.addStretch(1)
        self.empty_icon = QLabel()
        self.empty_icon.setFixedSize(88, 88)
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_label = QLabel()
        self.empty_label.setObjectName("EmptyTitle")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        empty_layout.addWidget(self.empty_label)
        self.empty_hint = QLabel()
        self.empty_hint.setObjectName("Muted")
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_hint.setWordWrap(True)
        self.empty_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.empty_hint.setFixedWidth(520)
        hint_row = QHBoxLayout()
        hint_row.addStretch(1)
        hint_row.addWidget(self.empty_hint)
        hint_row.addStretch(1)
        empty_layout.addLayout(hint_row)
        empty_layout.addStretch(2)
        outer.addWidget(self.empty_state, 1)

        splitter = QSplitter(Qt.Orientation.Vertical)
        self.model = HistoryTableModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(0, 135)
        self.table.setColumnWidth(1, 190)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 120)
        for column in (4, 5, 6):
            self.table.setColumnWidth(column, 68)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table.selectionModel().selectionChanged.connect(self._selection_changed)
        self.table.doubleClicked.connect(lambda _index: self.open_selected_folder())
        splitter.addWidget(self.table)

        details = QFrame()
        details.setObjectName("Card")
        details_layout = QVBoxLayout(details)
        details_layout.setContentsMargins(12, 10, 12, 10)
        self.details_title = QLabel()
        self.details_title.setObjectName("SectionTitle")
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlaceholderText("")
        details_layout.addWidget(self.details_title)
        details_layout.addWidget(self.details, 1)
        splitter.addWidget(details)
        splitter.setSizes([350, 230])
        self.splitter = splitter
        outer.addWidget(splitter, 1)
        self.empty_label.hide()
        self.empty_hint.hide()
        self.empty_state.hide()
        splitter.hide()

    def retranslate(self) -> None:
        self.title_label.setText(tr("history.title"))
        self.subtitle_label.setText(tr("history.subtitle"))
        self.refresh_button.setText(tr("common.refresh"))
        self.open_button.setText(tr("history.open_root"))
        self.undo_button.setText(tr("history.undo_selected"))
        self.empty_label.setText(tr("history.empty"))
        self.empty_hint.setText(tr("history.empty_hint"))
        self.details_title.setText(tr("history.details"))
        self.banner.close_button.setToolTip(tr("common.close"))
        self.banner.close_button.setAccessibleName(tr("common.close"))
        if self.model.rowCount():
            self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.model.columnCount() - 1)
        self._render_details()

    def refresh(self) -> None:
        summaries = iter_summaries(self.journal_dir)
        self.model.set_summaries(summaries)
        has_runs = bool(summaries)
        self.splitter.setVisible(has_runs)
        self.empty_state.setVisible(not has_runs)
        self.empty_label.setVisible(not has_runs)
        self.empty_hint.setVisible(not has_runs)
        with contextlib.suppress(OSError):
            prune_journals(
                self.journal_dir,
                self.settings.history_retention_runs,
                self.settings.history_retention_days,
            )
        self._selection_changed()

    def apply_colors(self, colors: object) -> None:
        self.banner.apply_colors(colors)
        muted = getattr(colors, "muted", "#667085")
        accent = getattr(colors, "accent", "#1E3A8A")
        self.empty_icon.setPixmap(empty_clock_icon(muted, accent))

    def set_recovered(self, count: int) -> None:
        if count:
            self.banner.show_notice(
                "warning",
                tr("history.recovered_title"),
                tr("history.recovered"),
            )
        else:
            self.banner.hide()

    def _selected(self) -> RunSummary | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        return self.model.summary_at(rows[0].row())

    def _selection_changed(self) -> None:
        summary = self._selected()
        self.undo_button.setEnabled(summary is not None and not summary.undone and self._undo_thread is None)
        self.open_button.setEnabled(summary is not None and bool(str(summary.root)))
        self._render_details()

    def _render_details(self) -> None:
        summary = self._selected()
        if summary is None:
            self.details.setPlainText("")
            return
        status_key = "undone" if summary.undone else summary.status
        if not summary.undone and summary.undo_status in {"failed", "cancelled"}:
            status_key = f"undo_{summary.undo_status}"
        lines = [
            f"{tr('common.folder')}: {summary.root}",
            f"{tr('common.date')}: {format_datetime(summary.started_at)}",
            f"{tr('common.status')}: {translate_status(status_key)}",
            f"{tr('history.col_moved')}: {summary.moved}    {tr('history.col_skipped')}: {summary.skipped}    {tr('history.col_failed')}: {summary.failed}",
        ]
        if summary.undo_status:
            lines.append(
                tr(
                    "history.undo_counts",
                    restored=summary.undo_restored,
                    skipped=summary.undo_skipped,
                    failed=summary.undo_failed,
                )
            )
        if summary.failures:
            lines.append("")
            lines.extend(f"{failure.get('path', '')}\n  {failure.get('message', '')}" for failure in summary.failures)
        elif not summary.interrupted and not summary.undo_failed:
            lines.append("")
            lines.append(tr("history.details_empty"))
        self.details.setPlainText("\n".join(lines))

    def select_run(self, row: int) -> None:
        if 0 <= row < self.model.rowCount():
            self.table.selectRow(row)

    def open_selected_folder(self) -> None:
        summary = self._selected()
        if summary is None:
            return
        root = summary.root
        if root.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))

    def undo_selected(self) -> None:
        summary = self._selected()
        if summary is None:
            QMessageBox.information(self, tr("common.undo"), tr("history.select_run"))
            return
        if summary.undone:
            QMessageBox.information(self, tr("common.undo"), tr("history.undo_nothing"))
            return
        count = summary.moved
        if not self.confirm(
            tr("history.confirm_undo"),
            tr("history.confirm_body", count=count, root=str(summary.root)),
            tr("common.undo"),
        ):
            return
        self.undo_button.setEnabled(False)
        self.activity.emit(tr("status.undoing"))
        thread = UndoThread(summary.path)
        thread.completed.connect(self._undo_done)
        thread.failed.connect(self._undo_failed)
        thread.finished.connect(thread.deleteLater)
        self._undo_thread = thread
        thread.start()

    def _undo_done(self, result) -> None:
        self._undo_thread = None
        self.activity.emit(tr("status.ready"))
        notes = [tr("history.undo_done", restored=result.restored)]
        if result.already_undone:
            notes = [tr("history.undo_nothing")]
        if result.conflicts:
            notes.append(tr("history.undo_conflicts", count=result.conflicts))
        if result.skipped:
            notes.append(tr("history.undo_missing", count=result.skipped))
        if result.modified:
            notes.append(tr("history.undo_modified", count=result.modified))
        QMessageBox.information(self, tr("dialog.undo_title"), "\n".join(notes))
        self.refresh()

    def _undo_failed(self, message: str) -> None:
        self._undo_thread = None
        self.undo_button.setEnabled(True)
        QMessageBox.critical(self, tr("dialog.error_title"), message)

    def confirm(self, title: str, body: str, accept_text: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(body)
        accept = box.addButton(accept_text, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("common.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is accept

    def is_busy(self) -> bool:
        return self._undo_thread is not None

    def cancel_work(self) -> None:
        if self._undo_thread is not None:
            self._undo_thread.cancel()
