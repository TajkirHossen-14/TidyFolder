"""Find and safely remove duplicate files."""

from __future__ import annotations

import contextlib
import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tidyfolder.core.duplicates import (
    DuplicateGroup,
    DuplicateScanResult,
    keep_newest,
    keep_oldest,
    keep_shortest_path,
)
from tidyfolder.core.safety import SafetyLevel, check_folder
from tidyfolder.core.settings import Settings, save_settings
from tidyfolder.ui.formatting import human_size
from tidyfolder.ui.i18n import tr
from tidyfolder.ui.icons import empty_duplicates_icon
from tidyfolder.ui.workers import DuplicateActionThread, DuplicateThread

PATH_ROLE = Qt.ItemDataRole.UserRole


class DuplicatesPage(QWidget):
    activity = Signal(str)

    def __init__(self, settings: Settings, data_dir: Path, settings_path: Path) -> None:
        super().__init__()
        self.settings = settings
        self.data_dir = data_dir
        self.settings_path = settings_path
        self.result: DuplicateScanResult | None = None
        self._scan_thread: DuplicateThread | None = None
        self._action_thread: DuplicateActionThread | None = None
        self._feedback = ""
        self._action_paths: list[Path] = []
        self._action_destination: Path | None = None
        self._cancel_event = threading.Event()
        self._build()
        self.retranslate()
        self._populate_history()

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
        self.subtitle_label.setMaximumWidth(500)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        header_text.addWidget(self.title_label)
        header_text.addWidget(self.subtitle_label)
        header.addLayout(header_text)
        header.addStretch(1)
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
        self.strategy_label = QLabel()
        self.strategy_label.setObjectName("Muted")
        self.strategy_combo = QComboBox()
        self.strategy_combo.addItem("", "newest")
        self.strategy_combo.addItem("", "oldest")
        self.strategy_combo.addItem("", "shortest")
        self.strategy_combo.currentIndexChanged.connect(self._strategy_changed)
        self.keep_hint = QLabel()
        self.keep_hint.setObjectName("Hint")
        self.keep_hint.setWordWrap(True)
        self.keep_hint.setMinimumWidth(0)
        self.cancel_button = QPushButton()
        self.cancel_button.setProperty("role", "ghost")
        self.cancel_button.clicked.connect(self.cancel_work)
        self.cancel_button.hide()
        options_row.addWidget(self.strategy_label)
        options_row.addWidget(self.strategy_combo)
        options_row.addWidget(self.keep_hint, 1)
        options_row.addWidget(self.cancel_button)
        card_layout.addLayout(options_row)
        outer.addWidget(card)

        self.feedback = QLabel()
        self.feedback.setObjectName("WarningBanner")
        self.feedback.setWordWrap(True)
        self.feedback.hide()
        outer.addWidget(self.feedback)

        self.summary_bar = QWidget()
        summary_row = QHBoxLayout(self.summary_bar)
        summary_row.setContentsMargins(0, 0, 0, 0)
        self.summary_label = QLabel()
        self.summary_label.setObjectName("SectionTitle")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 0)
        self.progress.hide()
        summary_row.addWidget(self.summary_label)
        summary_row.addWidget(self.progress, 1)
        outer.addWidget(self.summary_bar)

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
        self.empty_hint.setFixedWidth(540)
        hint_row = QHBoxLayout()
        hint_row.addStretch(1)
        hint_row.addWidget(self.empty_hint)
        hint_row.addStretch(1)
        empty_layout.addLayout(hint_row)
        empty_layout.addStretch(2)
        outer.addWidget(self.empty_state, 1)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.setAlternatingRowColors(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tree.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tree.header().setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(1, 80)
        self.tree.setColumnWidth(2, 80)
        self.tree.setColumnWidth(3, 300)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.hide()
        outer.addWidget(self.tree, 1)

        self.footer = QWidget()
        footer = QVBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(10)
        self.note_label = QLabel()
        self.note_label.setObjectName("Hint")
        self.note_label.setWordWrap(True)
        actions = QHBoxLayout()
        actions.setSpacing(7)
        self.recycle_button = QPushButton()
        self.recycle_button.setProperty("role", "danger")
        self.recycle_button.clicked.connect(self.recycle_selected)
        self.recycle_button.setEnabled(False)
        self.move_button = QPushButton()
        self.move_button.clicked.connect(self.move_selected)
        self.select_button = QPushButton()
        self.select_button.clicked.connect(self._select_duplicates)
        self.select_button.setEnabled(False)
        self.move_button.setEnabled(False)
        for button in (self.select_button, self.move_button, self.recycle_button):
            button.setMinimumHeight(38)
        footer.addWidget(self.note_label)
        actions.addStretch(1)
        actions.addWidget(self.select_button)
        actions.addWidget(self.move_button)
        actions.addWidget(self.recycle_button)
        footer.addLayout(actions)
        outer.addWidget(self.footer)
        self.summary_bar.hide()
        self.footer.hide()

    def apply_colors(self, colors: object) -> None:
        muted = getattr(colors, "muted", "#667085")
        accent = getattr(colors, "accent", "#1E3A8A")
        self.empty_icon.setPixmap(empty_duplicates_icon(muted, accent))

    def retranslate(self) -> None:
        self.title_label.setText(tr("duplicates.title"))
        self.subtitle_label.setText(tr("duplicates.subtitle"))
        self.folder_label.setText(tr("duplicates.folder"))
        folder_edit = self.folder_combo.lineEdit()
        if folder_edit is not None:
            folder_edit.setPlaceholderText(tr("organize.folder_placeholder"))
        self.browse_button.setText(tr("common.browse"))
        self.scan_button.setText(tr("duplicates.scan"))
        self.strategy_label.setText(tr("duplicates.keep"))
        self.strategy_combo.setItemText(0, tr("duplicates.keep_newest"))
        self.strategy_combo.setItemText(1, tr("duplicates.keep_oldest"))
        self.strategy_combo.setItemText(2, tr("duplicates.keep_shortest"))
        self.keep_hint.setText(tr("duplicates.keep_hint"))
        self.cancel_button.setText(tr("common.cancel"))
        self.empty_label.setText(tr("duplicates.empty"))
        self.empty_hint.setText(tr("duplicates.empty_hint"))
        if self.result is None:
            self.empty_label.setText(tr("duplicates.idle_title"))
            self.empty_hint.setText(tr("duplicates.idle_hint"))
        self.note_label.setText(tr("duplicates.action_hint"))
        self.recycle_button.setText(tr("duplicates.recycle"))
        self.move_button.setText(tr("duplicates.move"))
        self.select_button.setText(tr("duplicates.select_copies"))
        self.tree.setHeaderLabels([tr("common.file"), tr("common.size"), tr("common.status"), tr("common.folder")])
        self._update_summary()

    def _populate_history(self) -> None:
        current = self.folder_combo.currentText()
        self.folder_combo.blockSignals(True)
        self.folder_combo.clear()
        for folder in self.settings.recent_folders:
            self.folder_combo.addItem(folder)
        self.folder_combo.setCurrentText(current)
        self.folder_combo.blockSignals(False)

    def _folder(self) -> Path | None:
        text = self.folder_combo.currentText().strip().strip('"')
        return Path(text).expanduser() if text else None

    def browse(self) -> None:
        start = self._folder() or Path.home()
        chosen = QFileDialog.getExistingDirectory(self, tr("common.choose_folder"), str(start))
        if chosen:
            self.folder_combo.setCurrentText(chosen)
            self.start_scan()

    def _remember(self, root: Path) -> None:
        text = str(root)
        self.settings.recent_folders = [text, *[item for item in self.settings.recent_folders if item != text]][:10]
        with contextlib.suppress(OSError):
            save_settings(self.settings_path, self.settings)
        self._populate_history()

    def start_scan(self) -> None:
        if self._scan_thread is not None or self._action_thread is not None:
            return
        root = self._folder()
        if root is None or not root.is_dir():
            QMessageBox.warning(self, tr("common.warning"), tr("organize.select_folder_first"))
            return
        report = check_folder(root, data_dir=self.data_dir, count_files=False)
        if report.level is SafetyLevel.BLOCK:
            QMessageBox.critical(self, tr("organize.blocked_title"), "\n".join(report.reasons))
            return
        self._remember(root)
        self._feedback = ""
        self.feedback.hide()
        self.summary_label.setText(tr("duplicates.scanning"))
        self.summary_bar.show()
        self.empty_state.hide()
        self.tree.hide()
        self.footer.hide()
        self.progress.setRange(0, 0)
        self.progress.show()
        self.scan_button.setEnabled(False)
        self.cancel_button.show()
        self.recycle_button.setEnabled(False)
        self.move_button.setEnabled(False)
        self.activity.emit(tr("status.scanning"))
        self._cancel_event = threading.Event()
        thread = DuplicateThread(root, recursive=True, cancel_event=self._cancel_event)
        thread.progress.connect(self._scan_progress)
        thread.completed.connect(self._scan_done)
        thread.failed.connect(self._scan_failed)
        thread.finished.connect(thread.deleteLater)
        self._scan_thread = thread
        thread.start()

    def _scan_progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, max(1, total))
        self.progress.setValue(done)
        self.summary_bar.show()
        self.summary_label.setText(tr("duplicates.hashing", done=done, total=total))

    def _scan_done(self, result: DuplicateScanResult) -> None:
        self._scan_thread = None
        self.result = result
        self.progress.hide()
        self.scan_button.setEnabled(True)
        self.cancel_button.hide()
        self._rebuild_tree()
        self.activity.emit(tr("status.ready"))

    def _scan_failed(self, message: str) -> None:
        self._scan_thread = None
        self.result = None
        self.progress.hide()
        self.scan_button.setEnabled(True)
        self.cancel_button.hide()
        self.summary_bar.hide()
        self.footer.hide()
        self.tree.hide()
        self.empty_state.show()
        self.empty_label.setText(tr("duplicates.idle_title"))
        self.empty_hint.setText(tr("duplicates.idle_hint"))
        QMessageBox.critical(self, tr("organize.blocked_title"), message)

    def _keep_for(self, group: DuplicateGroup) -> Path:
        strategy = self.strategy_combo.currentData()
        if strategy == "oldest":
            return keep_oldest(group)
        if strategy == "shortest":
            return keep_shortest_path(group)
        return keep_newest(group)

    def _rebuild_tree(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        result = self.result
        if result is None or not result.groups:
            self.tree.blockSignals(False)
            self.tree.hide()
            self.empty_state.show()
            self.empty_label.setText(tr("duplicates.empty"))
            self.empty_hint.setText(tr("duplicates.empty_hint"))
            self.recycle_button.setEnabled(False)
            self.move_button.setEnabled(False)
            self._update_summary()
            return
        self.empty_state.hide()
        self.tree.show()
        self.summary_bar.show()
        self.footer.show()
        for group in result.groups:
            keep = self._keep_for(group)
            top = QTreeWidgetItem(self.tree)
            top.setText(0, f"{len(group.files)} × {group.files[0].name}")
            top.setText(1, human_size(group.size * len(group.files)))
            top.setExpanded(True)
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            top.setFlags(Qt.ItemFlag.ItemIsEnabled)
            for path in group.files:
                child = QTreeWidgetItem(top)
                child.setText(0, path.name)
                child.setText(1, human_size(group.size))
                child.setData(0, PATH_ROLE, str(path))
                child.setText(3, str(path.parent))
                if path == keep:
                    child.setText(2, tr("duplicates.keep"))
                    child.setFlags(Qt.ItemFlag.ItemIsEnabled)
                    keep_font = child.font(0)
                    keep_font.setBold(True)
                    child.setFont(0, keep_font)
                else:
                    child.setText(2, tr("duplicates.copy"))
                    child.setFlags(
                        Qt.ItemFlag.ItemIsEnabled
                        | Qt.ItemFlag.ItemIsUserCheckable
                        | Qt.ItemFlag.ItemIsSelectable
                    )
                    child.setCheckState(0, Qt.CheckState.Checked)
        self.tree.expandAll()
        self.tree.blockSignals(False)
        self._update_summary()

    def _select_duplicates(self) -> None:
        """Re-check every row that the keep strategy marks as a removable copy."""
        for index in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(index)
            if top is None:
                continue
            for child_index in range(top.childCount()):
                child = top.child(child_index)
                if child is None or not child.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                    continue
                child.setCheckState(0, Qt.CheckState.Checked)
        self._update_summary()

    def _strategy_changed(self) -> None:
        if self.result is not None:
            self._rebuild_tree()

    def _graveyard_items(self) -> list[QTreeWidgetItem]:
        items: list[QTreeWidgetItem] = []
        for index in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(index)
            if top is None:
                continue
            for child_index in range(top.childCount()):
                child = top.child(child_index)
                if (
                    child is not None
                    and child.flags() & Qt.ItemFlag.ItemIsUserCheckable
                    and child.checkState(0) == Qt.CheckState.Checked
                ):
                    items.append(child)
        return items

    def selected_paths(self) -> list[Path]:
        return [Path(item.data(0, PATH_ROLE)) for item in self._graveyard_items()]

    def _update_summary(self) -> None:
        result = self.result
        if result is None or not result.groups:
            self.summary_bar.hide()
            self.footer.hide()
            self.recycle_button.setEnabled(False)
            self.move_button.setEnabled(False)
            self.select_button.setEnabled(False)
            return
        self.summary_bar.show()
        self.footer.show()
        duplicate_count = sum(len(group.files) - 1 for group in result.groups)
        self.summary_label.setText(
            tr(
                "duplicates.groups",
                groups=len(result.groups),
                files=duplicate_count,
                size=human_size(sum(group.size * (len(group.files) - 1) for group in result.groups)),
            )
        )
        selected = len(self.selected_paths())
        idle = self._scan_thread is None and self._action_thread is None
        self.recycle_button.setEnabled(selected > 0 and idle)
        self.move_button.setEnabled(selected > 0 and idle)
        self.select_button.setEnabled(bool(result.groups) and idle)

    def _item_changed(self, _item: QTreeWidgetItem, _column: int) -> None:
        self._update_summary()

    def recycle_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            QMessageBox.information(self, tr("common.warning"), tr("duplicates.none_selected"))
            return
        if not self._confirm(
            tr("duplicates.confirm_recycle", count=len(paths)),
            tr("duplicates.recycle_body"),
            tr("duplicates.recycle"),
        ):
            return
        self._start_action(paths, None)

    def move_selected(self) -> None:
        paths = self.selected_paths()
        if not paths:
            QMessageBox.information(self, tr("common.warning"), tr("duplicates.none_selected"))
            return
        chosen = QFileDialog.getExistingDirectory(self, tr("duplicates.choose_dest"), str(Path.home()))
        if not chosen:
            return
        destination = Path(chosen)
        if not self._confirm(
            tr("duplicates.confirm_move", count=len(paths)),
            tr("duplicates.move_body") + f"\n\n{destination}",
            tr("common.move"),
        ):
            return
        self._start_action(paths, destination)

    def _start_action(self, paths: list[Path], destination: Path | None) -> None:
        self._feedback = ""
        self.recycle_button.setEnabled(False)
        self.move_button.setEnabled(False)
        self.scan_button.setEnabled(False)
        self.cancel_button.show()
        self.cancel_button.setEnabled(True)
        self.progress.setRange(0, 0)
        self.progress.show()
        self._action_paths = list(paths)
        self._action_destination = destination
        self._cancel_event = threading.Event()
        thread = DuplicateActionThread(paths, destination, cancel_event=self._cancel_event)
        thread.completed.connect(self._action_done)
        thread.failed.connect(self._action_failed)
        thread.finished.connect(thread.deleteLater)
        self._action_thread = thread
        self.activity.emit(tr("duplicates.recycle") if destination is None else tr("duplicates.move"))
        thread.start()

    def _action_done(self, failures: list) -> None:
        self._action_thread = None
        self.progress.hide()
        self.cancel_button.hide()
        self.cancel_button.setEnabled(True)
        self.scan_button.setEnabled(True)
        failed_paths = {failure.path for failure in failures}
        removed = [path for path in self._action_paths if path not in failed_paths]
        if self.result is not None and removed:
            removed_set = set(removed)
            updated = []
            for group in self.result.groups:
                remaining = tuple(path for path in group.files if path not in removed_set)
                if len(remaining) >= 2:
                    updated.append(replace(group, files=remaining))
            self.result.groups = updated
        self._rebuild_tree()
        self._feedback = tr(
            "duplicates.done_recycle" if self._action_destination is None else "duplicates.done_move",
            moved=len(removed),
        )
        self.feedback.setText(self._feedback)
        self.feedback.show()
        if failures:
            QMessageBox.warning(
                self,
                tr("common.warning"),
                tr("duplicates.failed", count=len(failures)) + "\n" + "\n".join(str(f.message) for f in failures[:5]),
            )
        self.activity.emit(tr("status.ready"))

    def _action_failed(self, message: str) -> None:
        self._action_thread = None
        self.progress.hide()
        self.cancel_button.hide()
        self.cancel_button.setEnabled(True)
        self.scan_button.setEnabled(True)
        QMessageBox.critical(self, tr("dialog.error_title"), message)

    def cancel_work(self) -> None:
        self._cancel_event.set()
        if self._scan_thread is not None:
            self._scan_thread.cancel()
            self.cancel_button.setEnabled(False)

    def _confirm(self, title: str, body: str, accept_text: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(body)
        accept = box.addButton(accept_text, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("common.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is accept

    def set_folder(self, path: Path) -> None:
        self.folder_combo.setCurrentText(str(path))
