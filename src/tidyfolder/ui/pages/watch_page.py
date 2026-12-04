"""Watch folders: keep a folder tidy automatically."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tidyfolder.core.models import OrganizeMode, WatchFolder
from tidyfolder.core.planner import mode_choices
from tidyfolder.core.settings import Settings, save_settings
from tidyfolder.ui.formatting import mode_label
from tidyfolder.ui.i18n import tr
from tidyfolder.ui.icons import empty_folder_icon


class WatchDialog(QDialog):
    def __init__(self, folder: WatchFolder | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original = folder
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        self.heading = QLabel()
        self.heading.setObjectName("PageTitle")
        layout.addWidget(self.heading)
        form = QFormLayout()
        form.setSpacing(8)
        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.browse = QPushButton()
        self.browse.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(self.browse)
        self.path_label = QLabel()
        form.addRow(self.path_label, path_row)
        self.mode_label = QLabel()
        self.mode_combo = QComboBox()
        for mode in mode_choices():
            self.mode_combo.addItem(mode_label(mode), mode.value)
        form.addRow(self.mode_label, self.mode_combo)
        self.enabled = QCheckBox()
        self.recursive = QCheckBox()
        form.addRow("", self.enabled)
        form.addRow("", self.recursive)
        layout.addLayout(form)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.setWindowTitle(tr("settings.watch_add"))
        self.heading.setText(tr("settings.watch_add"))
        self.path_label.setText(tr("settings.watch_path"))
        self.browse.setText(tr("common.browse"))
        self.mode_label.setText(tr("settings.watch_mode"))
        self.enabled.setText(tr("settings.watch_enabled"))
        self.enabled.setChecked(True)
        self.recursive.setText(tr("settings.watch_recursive"))
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr("common.save"))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("common.cancel"))
        if folder is not None:
            self.path_edit.setText(str(folder.path))
            self.path_edit.setEnabled(False)
            self.enabled.setChecked(folder.enabled)
            self.recursive.setChecked(folder.recursive)
            index = self.mode_combo.findData(folder.mode.value)
            if index >= 0:
                self.mode_combo.setCurrentIndex(index)
            self.setWindowTitle(tr("settings.watch_edit"))
            self.heading.setText(tr("settings.watch_edit"))

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, tr("common.choose_folder"), self.path_edit.text() or str(Path.home()))
        if chosen:
            self.path_edit.setText(chosen)

    def _accept(self) -> None:
        path = Path(self.path_edit.text().strip()).expanduser()
        if not path.is_dir():
            QMessageBox.warning(self, tr("common.warning"), tr("settings.watch_invalid"))
            return
        self._result = WatchFolder(
            path=path,
            mode=OrganizeMode(self.mode_combo.currentData()),
            enabled=self.enabled.isChecked(),
            recursive=self.recursive.isChecked(),
        )
        self.accept()

    def result_folder(self) -> WatchFolder:
        return self._result


class WatchPage(QWidget):
    folders_changed = Signal()
    activity = Signal(str)

    def __init__(self, settings: Settings, settings_path: Path) -> None:
        super().__init__()
        self.settings = settings
        self.settings_path = settings_path
        self._build()
        self.retranslate()
        self._refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 20)
        outer.setSpacing(14)
        header = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("PageSubtitle")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setMaximumWidth(520)
        self.subtitle_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        text.addWidget(self.title_label)
        text.addWidget(self.subtitle_label)
        header.addLayout(text)
        header.addStretch(1)
        self.add_button = QPushButton()
        self.add_button.setProperty("role", "primary")
        self.add_button.setMinimumHeight(38)
        self.add_button.clicked.connect(self.add_folder)
        header.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(header)
        self.table = QTableWidget(0, 4)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 150)
        self.table.setColumnWidth(2, 80)
        self.table.setColumnWidth(3, 110)
        self.table.doubleClicked.connect(lambda _index: self.edit_folder())
        outer.addWidget(self.table, 1)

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

        buttons = QHBoxLayout()
        self.edit_button = QPushButton()
        self.edit_button.clicked.connect(self.edit_folder)
        self.remove_button = QPushButton()
        self.remove_button.clicked.connect(self.remove_folder)
        self.settle_label = QLabel()
        self.settle_label.setObjectName("Hint")
        self.settle_spin = QSpinBox()
        self.settle_spin.setRange(1, 3600)
        self.settle_spin.setFixedWidth(92)
        self.settle_spin.setValue(int(self.settings.watch_settle_seconds))
        self.settle_spin.valueChanged.connect(self._settle_changed)
        buttons.setSpacing(8)
        for button in (self.edit_button, self.remove_button):
            button.setMinimumHeight(38)
        self.settle_label.setWordWrap(False)
        buttons.addWidget(self.edit_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(self.settle_label)
        self.settle_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        buttons.addStretch(1)
        outer.addLayout(buttons)
        self.table.itemSelectionChanged.connect(self._selection_changed)

    def retranslate(self) -> None:
        self.title_label.setText(tr("settings.tab_watch"))
        self.subtitle_label.setText(tr("settings.watch_intro"))
        self.table.setHorizontalHeaderLabels([
            tr("settings.watch_path"),
            tr("settings.watch_mode"),
            tr("settings.watch_enabled"),
            tr("settings.watch_recursive"),
        ])
        self.empty_label.setText(tr("settings.watch_empty"))
        self.empty_hint.setText(tr("settings.watch_empty_hint"))
        self.add_button.setText(tr("settings.watch_add"))
        self.edit_button.setText(tr("common.edit"))
        self.remove_button.setText(tr("settings.watch_remove"))
        self.settle_label.setText(tr("settings.watch_settle"))
        self._refresh()

    def _refresh(self) -> None:
        folders = self.settings.watch_folders
        self.table.setRowCount(len(folders))
        for row, folder in enumerate(folders):
            path_item = QTableWidgetItem(str(folder.path))
            path_item.setData(Qt.ItemDataRole.UserRole, str(folder.path))
            self.table.setItem(row, 0, path_item)
            self.table.setItem(row, 1, QTableWidgetItem(mode_label(folder.mode)))
            enabled = QTableWidgetItem(tr("common.yes") if folder.enabled else tr("common.no"))
            enabled.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, enabled)
            recursive = QTableWidgetItem(tr("common.yes") if folder.recursive else tr("common.no"))
            recursive.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, recursive)
        self.empty_state.setVisible(not folders)
        self.empty_label.setVisible(not folders)
        self.empty_hint.setVisible(not folders)
        self.table.setVisible(bool(folders))
        self._selection_changed()

    def apply_colors(self, colors: object) -> None:
        muted = getattr(colors, "muted", "#667085")
        accent = getattr(colors, "accent", "#1E3A8A")
        self.empty_icon.setPixmap(empty_folder_icon(muted, accent))

    def _selected_index(self) -> int:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return rows[0].row() if rows else -1

    def _selection_changed(self) -> None:
        index = self._selected_index()
        self.edit_button.setEnabled(index >= 0)
        self.remove_button.setEnabled(index >= 0)

    def _settle_changed(self, value: int) -> None:
        if int(self.settings.watch_settle_seconds) == value:
            return
        self.settings.watch_settle_seconds = value
        try:
            save_settings(self.settings_path, self.settings)
        except OSError as exc:
            QMessageBox.warning(self, tr("common.warning"), str(exc))

    def _save(self) -> None:
        try:
            save_settings(self.settings_path, self.settings)
        except OSError as exc:
            QMessageBox.warning(self, tr("common.warning"), str(exc))
        self._refresh()
        self.folders_changed.emit()

    def add_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, tr("common.choose_folder"), str(Path.home()))
        if not chosen:
            return
        path = Path(chosen)
        if any(folder.path == path for folder in self.settings.watch_folders):
            QMessageBox.information(self, tr("common.warning"), tr("settings.watch_duplicate"))
            return
        self.settings.watch_folders.append(WatchFolder(path=path))
        self._save()
        self.table.selectRow(len(self.settings.watch_folders) - 1)
        self.activity.emit(tr("settings.watch_added", path=str(path)))

    def edit_folder(self) -> None:
        index = self._selected_index()
        if not (0 <= index < len(self.settings.watch_folders)):
            return
        dialog = WatchDialog(self.settings.watch_folders[index], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.watch_folders[index] = dialog.result_folder()
            self._save()
            self.table.selectRow(index)

    def remove_folder(self) -> None:
        index = self._selected_index()
        if not (0 <= index < len(self.settings.watch_folders)):
            return
        del self.settings.watch_folders[index]
        self._save()
        self.activity.emit(tr("settings.watch_remove"))
