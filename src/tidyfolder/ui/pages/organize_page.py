"""Preview and run a folder organization."""

from __future__ import annotations

import contextlib
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from tidyfolder.core.models import ItemStatus, Plan, RunResult
from tidyfolder.core.planner import apply_row_destination, mode_choices, select_all
from tidyfolder.core.safety import SafetyLevel, check_folder
from tidyfolder.core.settings import Settings, save_settings
from tidyfolder.ui.formatting import human_size, mode_label, update_mode_combo
from tidyfolder.ui.i18n import tr
from tidyfolder.ui.icons import empty_folder_icon
from tidyfolder.ui.models import PlanTableModel
from tidyfolder.ui.workers import ExecuteThread, ScanThread, UndoThread


class OrganizePage(QWidget):
    activity = Signal(str)
    history_changed = Signal()
    recents_changed = Signal()

    def __init__(self, settings: Settings, data_dir: Path, settings_path: Path) -> None:
        super().__init__()
        self.settings = settings
        self.data_dir = data_dir
        self.settings_path = settings_path
        self.plan: Plan | None = None
        self.last_journal: Path | None = None
        self._scan_thread: ScanThread | None = None
        self._execute_thread: ExecuteThread | None = None
        self._undo_thread: UndoThread | None = None
        self._busy_kind = ""
        self.setAcceptDrops(True)
        self._build()
        self.retranslate()
        self._populate_folder_history()

    # -- construction -----------------------------------------------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 26, 32, 22)
        outer.setSpacing(16)

        header = QHBoxLayout()
        header_text = QVBoxLayout()
        header_text.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("PageSubtitle")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setFixedWidth(600)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        header_text.addWidget(self.title_label)
        header_text.addWidget(self.subtitle_label)
        header.addLayout(header_text)
        header.addStretch(1)
        self.badge_label = self._badge()
        self.badge_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.badge_label.setMinimumWidth(self.badge_label.sizeHint().width())
        self.badge_label.setWordWrap(False)
        header.addWidget(self.badge_label, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(header)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)
        self.folder_label = QLabel()
        self.folder_label.setObjectName("SectionTitle")
        card_layout.addWidget(self.folder_label)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        self.folder_combo = QComboBox()
        self.folder_combo.setEditable(True)
        self.folder_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.folder_combo.setMinimumWidth(320)
        folder_edit = self.folder_combo.lineEdit()
        if folder_edit is not None:
            folder_edit.setClearButtonEnabled(True)
            folder_edit.returnPressed.connect(self.start_scan)
        self.browse_button = QPushButton()
        self.browse_button.clicked.connect(self.browse)
        self.scan_button = QPushButton()
        self.scan_button.setProperty("role", "primary")
        self.scan_button.clicked.connect(self.start_scan)
        folder_row.addWidget(self.folder_combo, 1)
        folder_row.addWidget(self.browse_button)
        folder_row.addWidget(self.scan_button)
        card_layout.addLayout(folder_row)

        options_row = QHBoxLayout()
        options_row.setSpacing(12)
        self.mode_label = QLabel()
        self.mode_label.setObjectName("Muted")
        self.mode_combo = QComboBox()
        for mode in mode_choices():
            self.mode_combo.addItem(mode_label(mode), mode.value)
        self.include_check = QCheckBox()
        self.include_check.toggled.connect(self._depth_enabled)
        self.depth_label = QLabel()
        self.depth_label.setObjectName("Muted")
        self.depth_spin = QSpinBox()
        self.depth_spin.setRange(1, 50)
        self.depth_spin.setFixedWidth(92)
        options_row.addWidget(self.mode_label)
        options_row.addWidget(self.mode_combo)
        options_row.addSpacing(6)
        options_row.addWidget(self.include_check)
        options_row.addWidget(self.depth_label)
        options_row.addWidget(self.depth_spin)
        options_row.addStretch(1)
        self.cancel_button = QPushButton()
        self.cancel_button.setProperty("role", "ghost")
        self.cancel_button.clicked.connect(self.cancel_work)
        self.cancel_button.hide()
        options_row.addWidget(self.cancel_button)
        card_layout.addLayout(options_row)
        outer.addWidget(card)

        self.banner = QFrame()
        self.banner.setObjectName("Card")
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(14, 10, 14, 10)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        self.banner_undo = QPushButton()
        self.banner_undo.setProperty("role", "primary")
        self.banner_undo.clicked.connect(self.undo_last_run)
        self.banner_close = QPushButton("×")
        self.banner_close.setProperty("role", "ghost")
        self.banner_close.setFixedWidth(32)
        self.banner_close.clicked.connect(lambda: self.banner.hide())
        banner_layout.addWidget(self.banner_text, 1)
        banner_layout.addWidget(self.banner_undo)
        banner_layout.addWidget(self.banner_close)
        self.banner.hide()
        outer.addWidget(self.banner)

        summary_row = QHBoxLayout()
        summary_row.setSpacing(10)
        self.summary_label = QLabel()
        self.summary_label.setObjectName("SectionTitle")
        self.skipped_label = QLabel()
        self.skipped_label.setObjectName("Badge")
        self.skipped_label.hide()
        self.select_all_button = QPushButton()
        self.select_all_button.clicked.connect(self.toggle_select_all)
        self.deselect_button = QPushButton()
        self.deselect_button.clicked.connect(self.deselect_rows)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.hide()
        summary_row.addWidget(self.summary_label)
        summary_row.addWidget(self.skipped_label)
        summary_row.addWidget(self.progress, 1)
        summary_row.addStretch(0)
        summary_row.addWidget(self.select_all_button)
        summary_row.addWidget(self.deselect_button)
        outer.addLayout(summary_row)

        self.model = PlanTableModel()
        self.model.selection_changed.connect(self._update_summary)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.ExtendedSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setFixedHeight(38)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 40)
        for column in (1, 2, 4, 6):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(1, 250)
        self.table.setColumnWidth(2, 125)
        self.table.setColumnWidth(3, 80)
        self.table.setColumnWidth(4, 140)
        self.table.setColumnWidth(6, 96)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.doubleClicked.connect(self._edit_destination)

        self.empty = QWidget()
        empty_layout = QVBoxLayout(self.empty)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.addStretch(1)
        self.empty_icon = QLabel()
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_icon.setContentsMargins(0, 0, 0, 8)
        empty_layout.addWidget(self.empty_icon)
        self.empty_title = QLabel()
        self.empty_title.setObjectName("PageTitle")
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_body = QLabel()
        self.empty_body.setObjectName("Muted")
        self.empty_body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_body.setWordWrap(True)
        empty_layout.addWidget(self.empty_title)
        empty_layout.addWidget(self.empty_body)
        empty_layout.addStretch(2)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.table)
        outer.addWidget(self.stack, 1)

        footer = QHBoxLayout()
        self.note_label = QLabel()
        self.note_label.setObjectName("Hint")
        self.note_label.setWordWrap(True)
        self.run_button = QPushButton()
        self.run_button.setProperty("role", "primary")
        self.run_button.setMinimumHeight(44)
        self.run_button.clicked.connect(self.run_plan)
        self.run_button.setEnabled(False)
        footer.addWidget(self.note_label, 1)
        footer.addWidget(self.run_button)
        outer.addLayout(footer)

    @staticmethod
    def _badge() -> QLabel:
        badge = QLabel()
        badge.setObjectName("Badge")
        badge.setText(tr("organize.badge"))
        return badge

    def apply_colors(self, colors: object) -> None:
        muted = getattr(colors, "muted", "#64748B")
        accent = getattr(colors, "accent", "#1E3A8A")
        self.empty_icon.setPixmap(empty_folder_icon(muted, accent))

    def _depth_enabled(self) -> None:
        self.depth_spin.setEnabled(self.include_check.isChecked())
        self.depth_label.setEnabled(self.include_check.isChecked())

    # -- translation -----------------------------------------------------
    def retranslate(self) -> None:
        self.title_label.setText(tr("organize.title"))
        self.subtitle_label.setText(tr("organize.subtitle"))
        self.badge_label.setText(tr("organize.badge"))
        update_mode_combo(self.mode_combo)
        self.folder_label.setText(tr("organize.folder_label"))
        folder_edit = self.folder_combo.lineEdit()
        if folder_edit is not None:
            folder_edit.setPlaceholderText(tr("organize.folder_placeholder"))
        self.browse_button.setText(tr("common.browse"))
        self.scan_button.setText(tr("organize.scan"))
        self.mode_label.setText(tr("common.mode"))
        self.include_check.setText(tr("organize.include_subfolders"))
        self.depth_label.setText(tr("organize.depth"))
        self.cancel_button.setText(tr("common.cancel"))
        self.select_all_button.setText(tr("organize.select_all"))
        self.deselect_button.setText(tr("organize.deselect_all"))
        self.empty_title.setText(tr("organize.empty_title"))
        self.empty_body.setText(tr("organize.empty_body"))
        self.note_label.setText(tr("organize.checked_note"))
        self.banner_undo.setText(tr("organize.undo_now"))
        self._update_run_label()
        self._update_summary()
        if self.model.rowCount():
            self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, self.model.columnCount() - 1)
        self._sync_selected_mode()

    def _sync_selected_mode(self) -> None:
        index = self.mode_combo.findData(self.settings.mode.value)
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)
        self.include_check.blockSignals(True)
        self.include_check.setChecked(self.settings.include_subfolders)
        self.include_check.blockSignals(False)
        self.depth_spin.setValue(self.settings.max_depth)
        self.depth_spin.setEnabled(self.settings.include_subfolders)
        self.depth_label.setEnabled(self.settings.include_subfolders)

    def apply_settings(self) -> None:
        self._sync_selected_mode()

    # -- folder selection ------------------------------------------------
    def _populate_folder_history(self) -> None:
        current = self.folder_combo.currentText()
        self.folder_combo.blockSignals(True)
        self.folder_combo.clear()
        for folder in self.settings.recent_folders:
            self.folder_combo.addItem(folder)
        self.folder_combo.setCurrentText(current)
        self.folder_combo.blockSignals(False)

    def _remember_folder(self, root: Path) -> None:
        text = str(root)
        self.settings.recent_folders = [text, *[item for item in self.settings.recent_folders if item != text]][:10]
        with contextlib.suppress(OSError):
            save_settings(self.settings_path, self.settings)
        self._populate_folder_history()
        self.recents_changed.emit()

    def browse(self) -> None:
        start = self._folder() or Path.home()
        chosen = QFileDialog.getExistingDirectory(self, tr("common.choose_folder"), str(start))
        if chosen:
            self.folder_combo.setCurrentText(chosen)
            self.start_scan()

    def _folder(self) -> Path | None:
        text = self.folder_combo.currentText().strip().strip('"')
        if not text:
            return None
        return Path(text).expanduser()

    # -- scanning --------------------------------------------------------
    def start_scan(self) -> None:
        if self._busy_kind:
            return
        root = self._folder()
        if root is None:
            self._warn(tr("organize.select_folder_first"))
            return
        if not root.exists() or not root.is_dir():
            self._warn(tr("organize.scan_failed", message=tr("common.choose_folder")))
            return
        report = check_folder(root, data_dir=self.data_dir, count_files=False)
        if report.level is SafetyLevel.BLOCK:
            self._error(tr("organize.blocked_title"), "\n".join(report.reasons))
            return
        if report.level is SafetyLevel.WARN and not self.confirm(
            tr("organize.warn_title"), "\n".join(report.warnings), tr("organize.scan")
        ):
            return
        self.banner.hide()
        self.plan = None
        self.model.set_plan(None)
        self.stack.setCurrentWidget(self.empty)
        self._remember_folder(root)
        self._set_busy("scanning")
        thread = ScanThread(root, self.settings, self)
        thread.progress.connect(self._scan_progress)
        thread.scanned.connect(self._scan_done)
        thread.failed.connect(self._scan_failed)
        thread.cancelled.connect(self._scan_cancelled)
        thread.finished.connect(thread.deleteLater)
        self._scan_thread = thread
        thread.start()

    def _scan_progress(self, count: int) -> None:
        self.summary_label.setText(tr("organize.summary", files=count, size="…", categories="…"))

    def _scan_done(self, plan: Plan) -> None:
        self._scan_thread = None
        self._set_busy("")
        self.plan = plan
        self.model.set_plan(plan)
        self.stack.setCurrentWidget(self.table if plan.items else self.empty)
        if not plan.items:
            self.empty_title.setText(tr("organize.already_organized"))
            self.empty_body.setText(tr("organize.empty_body"))
        self._update_summary()
        self.activity.emit(tr("status.ready"))

    def _scan_cancelled(self) -> None:
        self._scan_thread = None
        self._set_busy("")
        self.activity.emit(tr("status.ready"))

    def _scan_failed(self, message: str) -> None:
        self._scan_thread = None
        self._set_busy("")
        self._error(tr("organize.blocked_title"), tr("organize.scan_failed", message=message))

    def _update_summary(self) -> None:
        if self.plan is None:
            self.summary_label.setText(tr("organize.empty_title"))
            self.skipped_label.hide()
            self.run_button.setEnabled(False)
            self._update_run_label()
            return
        stats = self.plan.stats()
        self.summary_label.setText(
            tr(
                "organize.summary",
                files=stats.files,
                size=human_size(stats.total_bytes),
                categories=len(stats.categories),
            )
        )
        skipped = sum(1 for item in self.plan.items if item.status is ItemStatus.SKIPPED)
        if skipped:
            self.skipped_label.setText(tr("organize.summary_skipped", count=skipped))
            self.skipped_label.show()
        else:
            self.skipped_label.hide()
        self._update_run_label()
        self.run_button.setEnabled(bool(stats.files) and not self._busy_kind)

    def _update_run_label(self) -> None:
        count = len(self.plan.active_items) if self.plan is not None else 0
        self.run_button.setText(tr("organize.run_count", count=count) if count else tr("organize.run"))

    def toggle_select_all(self) -> None:
        if self.plan is None:
            return
        select_all(self.plan, True)
        self._refresh_rows()

    def deselect_rows(self) -> None:
        if self.plan is None:
            return
        select_all(self.plan, False)
        self._refresh_rows()

    def _refresh_rows(self) -> None:
        if self.model.rowCount():
            self.model.dataChanged.emit(
                self.model.index(0, 0),
                self.model.index(self.model.rowCount() - 1, 0),
                [Qt.ItemDataRole.CheckStateRole],
            )
        self.model.selection_changed.emit()

    # -- row actions -----------------------------------------------------
    def _selected_rows(self) -> list:
        rows = []
        selection = self.table.selectionModel()
        for index in selection.selectedRows() if selection is not None else []:
            item = self.model.item_at(index.row())
            if item is not None and item.status is ItemStatus.PLANNED:
                rows.append(item)
        return rows

    def _context_menu(self, position) -> None:
        if self.plan is None:
            return
        menu = QMenu(self)
        move_menu = menu.addMenu(tr("organize.change_dest"))
        rules = [rule for rule in self.plan.options.rules if rule.enabled]
        if rules:
            for rule in rules:
                action = QAction(rule.name, move_menu)
                action.triggered.connect(lambda _checked=False, chosen=rule: self._move_selected(chosen))
                move_menu.addAction(action)
        else:
            move_menu.addAction(tr("organize.no_rules")).setEnabled(False)
        menu.addSeparator()
        deselect = menu.addAction(tr("organize.deselect"))
        deselect.triggered.connect(self._deselect_selected)
        menu.exec(self.table.viewport().mapToGlobal(position))

    def _move_selected(self, rule) -> None:
        if self.plan is None:
            return
        for item in self._selected_rows():
            apply_row_destination(item, rule, self.plan.root)
        self._refresh_rows()

    def _deselect_selected(self) -> None:
        for item in self._selected_rows():
            item.selected = False
        self._refresh_rows()

    def _edit_destination(self, index) -> None:
        item = self.model.item_at(index.row())
        if item is None or self.plan is None or item.status is not ItemStatus.PLANNED:
            return
        self.table.selectRow(index.row())
        self._move_menu_at_cursor()

    def _move_menu_at_cursor(self) -> None:
        position = self.table.viewport().mapFromGlobal(self.table.cursor().pos())
        self._context_menu(position)

    # -- running ---------------------------------------------------------
    def run_plan(self) -> None:
        if self.plan is None or self._busy_kind:
            return
        count = len(self.plan.active_items)
        if count == 0:
            self._warn(tr("organize.no_selection"))
            return
        if self.settings.confirm_before_run:
            body = tr("organize.confirm_body", root=str(self.plan.root))
            if count >= max(1, self.settings.confirm_threshold):
                body += "\n\n" + tr("organize.confirm_large")
            if not self.confirm(tr("organize.confirm_title", count=count), body, tr("organize.run_count", count=count)):
                return
        self.banner.hide()
        self._set_busy("organizing")
        self.progress.setRange(0, count)
        thread = ExecuteThread(self.plan, self.data_dir / "journals")
        thread.progress.connect(self._move_progress)
        thread.completed.connect(self._run_done)
        thread.failed.connect(self._run_failed)
        thread.finished.connect(thread.deleteLater)
        self._execute_thread = thread
        thread.start()

    def _move_progress(self, done: int, total: int, name: str) -> None:
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        self.activity.emit(tr("organize.moving", done=done, total=total, name=name))

    def _run_done(self, result: RunResult, journal: str) -> None:
        self._execute_thread = None
        self._set_busy("")
        self.last_journal = Path(journal)
        self.banner_text.setText(tr("organize.run_done_body", moved=result.moved, skipped=result.skipped, failed=result.failed))
        self.banner_undo.setVisible(result.moved > 0)
        self.banner.show()
        self.model.layoutChanged.emit()
        self._update_summary()
        self.activity.emit(tr("status.ready"))
        self.history_changed.emit()

    def _run_failed(self, message: str) -> None:
        self._execute_thread = None
        self._set_busy("")
        self._error(tr("dialog.error_title"), message)

    def undo_last_run(self) -> None:
        if self.last_journal is None or self._busy_kind:
            return
        self._set_busy("undoing")
        thread = UndoThread(self.last_journal)
        thread.completed.connect(self._undo_done)
        thread.failed.connect(self._undo_failed)
        thread.finished.connect(thread.deleteLater)
        self._undo_thread = thread
        thread.start()

    def _undo_done(self, result) -> None:
        self._undo_thread = None
        self._set_busy("")
        self.plan = None
        self.model.set_plan(None)
        self.stack.setCurrentWidget(self.empty)
        self.banner_text.setText(tr("organize.undo_done", restored=result.restored))
        self.banner_undo.hide()
        self.banner.show()
        self.summary_label.setText(tr("organize.empty_title"))
        self.last_journal = None
        self.history_changed.emit()

    def _undo_failed(self, message: str) -> None:
        self._undo_thread = None
        self._set_busy("")
        self._error(tr("dialog.error_title"), message)

    def cancel_work(self) -> None:
        if self._scan_thread is not None:
            self._scan_thread.cancel()
        if self._execute_thread is not None:
            self._execute_thread.cancel()
        if self._undo_thread is not None:
            self._undo_thread.cancel()
        self.cancel_button.setEnabled(False)

    def _set_busy(self, kind: str) -> None:
        self._busy_kind = kind
        busy = bool(kind)
        self.folder_combo.setEnabled(not busy)
        self.browse_button.setEnabled(not busy)
        self.scan_button.setEnabled(not busy)
        self.mode_combo.setEnabled(not busy)
        self.include_check.setEnabled(not busy)
        self.depth_spin.setEnabled(not busy and self.include_check.isChecked())
        self.select_all_button.setEnabled(not busy)
        self.deselect_button.setEnabled(not busy)
        self.cancel_button.setVisible(busy)
        self.cancel_button.setEnabled(busy)
        if busy:
            if kind == "scanning":
                self.progress.setRange(0, 0)
                self.summary_label.setText(tr("organize.scanning"))
                self.activity.emit(tr("status.scanning"))
            elif kind == "organizing":
                self.summary_label.setText(tr("organize.organizing"))
                self.activity.emit(tr("status.organizing"))
            else:
                self.activity.emit(tr("status.undoing"))
            self.progress.show()
            self.scan_button.setEnabled(False)
        else:
            self.progress.hide()
            self.scan_button.setEnabled(True)
            self.scan_button.setText(tr("organize.rescan") if self.plan is not None else tr("organize.scan"))
            self._update_summary()

    # -- feedback --------------------------------------------------------
    def confirm(self, title: str, body: str, accept_text: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(body)
        accept = box.addButton(accept_text, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("common.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is accept

    def _warn(self, text: str) -> None:
        QMessageBox.warning(self, tr("common.warning"), text)

    def _error(self, title: str, text: str) -> None:
        QMessageBox.critical(self, title, text)

    # -- drag and drop ---------------------------------------------------
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.is_dir():
                self.folder_combo.setCurrentText(str(path))
                self.start_scan()
                event.acceptProposedAction()
                return

    # -- helpers for tests -----------------------------------------------
    def set_folder(self, path: Path) -> None:
        self.folder_combo.setCurrentText(str(path))

    def selected_count(self) -> int:
        return len(self.plan.active_items) if self.plan is not None else 0

    def format_plan_summary(self) -> str:
        return self.summary_label.text()
