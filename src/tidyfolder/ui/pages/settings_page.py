"""Settings, rules editor and about page."""

from __future__ import annotations

import re
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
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
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from tidyfolder import __version__
from tidyfolder.core.models import DateSource, FileEntry, OrganizeMode, Rule
from tidyfolder.core.planner import mode_choices
from tidyfolder.core.rules import rule_matches, validate_rule
from tidyfolder.core.settings import Settings, export_rules, import_rules, save_settings
from tidyfolder.ui.formatting import mode_label, update_mode_combo
from tidyfolder.ui.i18n import tr


def _spin(minimum: int, maximum: int, suffix: str = "") -> QSpinBox:
    box = QSpinBox()
    box.setRange(minimum, maximum)
    box.setMaximumWidth(150)
    if suffix:
        box.setSuffix(suffix)
    return box


class RuleDialog(QDialog):
    def __init__(self, rule: Rule | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original = rule
        self._result = rule
        self.setMinimumWidth(520)
        self._build()
        self.retranslate()
        if rule is not None:
            self._load(rule)
        self._test()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        self.heading = QLabel()
        self.heading.setObjectName("PageTitle")
        layout.addWidget(self.heading)
        self.enabled = QCheckBox()
        layout.addWidget(self.enabled)
        form = QFormLayout()
        form.setSpacing(8)
        self.name = QLineEdit()
        self.extensions = QLineEdit()
        self.pattern = QLineEdit()
        self.dest = QLineEdit()
        self.min_size = _spin(0, 2_000_000_000)
        self.min_size.setSpecialValueText("Any")
        self.max_size = _spin(0, 2_000_000_000)
        self.max_size.setSpecialValueText("Any")
        self.older = _spin(0, 36500)
        self.older.setSpecialValueText("Any")
        self.newer = _spin(0, 36500)
        self.newer.setSpecialValueText("Any")
        self.name_label = QLabel()
        self.ext_label = QLabel()
        self.pattern_label = QLabel()
        self.dest_label = QLabel()
        self.min_label = QLabel()
        self.max_label = QLabel()
        self.older_label = QLabel()
        self.newer_label = QLabel()
        form.addRow(self.name_label, self.name)
        form.addRow(self.ext_label, self.extensions)
        form.addRow(self.pattern_label, self.pattern)
        form.addRow(self.dest_label, self.dest)
        form.addRow(self.min_label, self.min_size)
        form.addRow(self.max_label, self.max_size)
        form.addRow(self.older_label, self.older)
        form.addRow(self.newer_label, self.newer)
        layout.addLayout(form)
        test_row = QHBoxLayout()
        self.test_label = QLabel()
        self.test_input = QLineEdit()
        self.test_result = QLabel()
        self.test_result.setObjectName("Hint")
        self.test_result.setWordWrap(True)
        test_row.addWidget(self.test_label)
        test_row.addWidget(self.test_input, 1)
        layout.addLayout(test_row)
        layout.addWidget(self.test_result)
        self.error_label = QLabel()
        self.error_label.setObjectName("Danger")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self._try_accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.test_input.textChanged.connect(self._test)
        self.extensions.textChanged.connect(self._test)
        self.pattern.textChanged.connect(self._test)

    def retranslate(self) -> None:
        self.setWindowTitle(tr("settings.rule_dialog_title"))
        self.heading.setText(tr("settings.rule_dialog_title"))
        self.enabled.setText(tr("settings.rule_enabled"))
        self.name_label.setText(tr("settings.rule_name_label"))
        self.ext_label.setText(tr("settings.rule_extensions_label"))
        self.pattern_label.setText(tr("settings.rule_pattern_label"))
        self.dest_label.setText(tr("settings.rule_dest_label"))
        self.min_label.setText(tr("settings.rule_min_size"))
        self.max_label.setText(tr("settings.rule_max_size"))
        self.older_label.setText(tr("settings.rule_older"))
        self.newer_label.setText(tr("settings.rule_newer"))
        self.test_label.setText(tr("settings.rule_test"))
        self.test_input.setPlaceholderText(tr("settings.rule_test_placeholder"))
        for spin in (self.min_size, self.max_size, self.older, self.newer):
            spin.setSpecialValueText(tr("common.any"))
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr("common.save"))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("common.cancel"))

    def _load(self, rule: Rule) -> None:
        self.enabled.setChecked(rule.enabled)
        self.name.setText(rule.name)
        self.extensions.setText(", ".join(sorted(rule.extensions)))
        self.pattern.setText(rule.name_glob or "")
        self.dest.setText(rule.dest)
        self.min_size.setValue(rule.min_size or 0)
        self.max_size.setValue(rule.max_size or 0)
        self.older.setValue(rule.older_than_days or 0)
        self.newer.setValue(rule.newer_than_days or 0)

    def _extensions(self) -> frozenset[str]:
        parts = [part for part in re.split(r"[,;\s]+", self.extensions.text().strip()) if part]
        normalized = set()
        for part in parts:
            value = part.casefold()
            normalized.add(value if value.startswith(".") else "." + value)
        return frozenset(normalized)

    def rule(self) -> Rule:
        original = self._original
        return Rule(
            id=original.id if original is not None else uuid4().hex[:10],
            name=self.name.text().strip(),
            enabled=self.enabled.isChecked(),
            extensions=self._extensions(),
            name_glob=self.pattern.text().strip() or None,
            min_size=self.min_size.value() or None,
            max_size=self.max_size.value() or None,
            older_than_days=self.older.value() or None,
            newer_than_days=self.newer.value() or None,
            dest=self.dest.text().strip(),
        )

    def _test(self, *_args: object) -> None:
        name = self.test_input.text().strip()
        if not name:
            self.test_result.setText(tr("settings.rule_test_empty"))
            return
        try:
            rule = self.rule()
        except Exception:
            return
        entry = FileEntry(
            path=Path(name),
            name=name,
            ext=Path(name).suffix.casefold(),
            size=max(1, self.min_size.value()),
            mtime_ns=0,
            birth_ns=None,
            hidden=False,
            cloud_placeholder=False,
        )
        matched = rule_matches(rule, entry)
        self.test_result.setText(
            tr("settings.rule_test_match", dest=rule.dest) if matched else tr("settings.rule_test_no_match")
        )

    def _try_accept(self) -> None:
        rule = self.rule()
        errors = validate_rule(rule)
        if errors:
            self.error_label.setText(tr("settings.rule_error") + "\n" + "\n".join(errors))
            self.error_label.show()
            return
        self._result = rule
        self.accept()

    def result_rule(self) -> Rule:
        if self._result is None:
            raise RuntimeError("The rule dialog was not accepted")
        return self._result


class SettingsPage(QWidget):
    defaults_changed = Signal()
    rules_changed = Signal()
    language_changed = Signal(str)
    theme_changed = Signal(str)
    activity = Signal(str)

    def __init__(self, settings: Settings, settings_path: Path, data_dir: Path) -> None:
        super().__init__()
        self.settings = settings
        self.settings_path = settings_path
        self.data_dir = data_dir
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._persist)
        self._build()
        self._sync_from_settings()
        self.retranslate()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 20)
        outer.setSpacing(12)
        header = QVBoxLayout()
        header.setSpacing(2)
        self.title_label = QLabel()
        self.title_label.setObjectName("PageTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("PageSubtitle")
        self.subtitle_label.setWordWrap(True)
        header.addWidget(self.title_label)
        header.addWidget(self.subtitle_label)
        outer.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general(), "")
        self.tabs.addTab(self._build_rules(), "")
        self.tabs.addTab(self._build_about(), "")
        outer.addWidget(self.tabs, 1)
        self.status_label = QLabel()
        self.status_label.setObjectName("Hint")
        outer.addWidget(self.status_label)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(lambda: self.status_label.setText(""))

    def _card(self, title_key: str, body_key: str = "") -> tuple[QFrame, QFormLayout]:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(6)
        title = QLabel()
        title.setObjectName("SectionTitle")
        title.setProperty("translation_key", title_key)
        title.setText(tr(title_key))
        layout.addWidget(title)
        if body_key:
            body = QLabel()
            body.setObjectName("Hint")
            body.setProperty("translation_key", body_key)
            body.setWordWrap(True)
            layout.addWidget(body)
        form = QFormLayout()
        form.setContentsMargins(0, 6, 0, 0)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(8)
        layout.addLayout(form)
        layout.addStretch(0)
        return frame, form

    def _build_general(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(2, 8, 12, 8)
        layout.setSpacing(12)

        appearance, form = self._card("settings.appearance")
        self.language_label = QLabel()
        self.language_combo = QComboBox()
        for code in ("system", "en", "bn"):
            self.language_combo.addItem("", code)
        self.language_combo.currentIndexChanged.connect(self._language_changed)
        self.theme_label = QLabel()
        self.theme_combo = QComboBox()
        for code in ("system", "light", "dark"):
            self.theme_combo.addItem("", code)
        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
        form.addRow(self.language_label, self.language_combo)
        form.addRow(self.theme_label, self.theme_combo)
        layout.addWidget(appearance)

        defaults, form = self._card("settings.defaults")
        self.mode_label = QLabel()
        self.mode_combo = QComboBox()
        for mode in mode_choices():
            self.mode_combo.addItem(mode_label(mode), mode.value)
        self.mode_combo.currentIndexChanged.connect(self._defaults_changed)
        self.include_check = QCheckBox()
        self.include_check.toggled.connect(self._defaults_changed)
        self.depth_label = QLabel()
        self.depth_spin = _spin(1, 50)
        self.depth_spin.valueChanged.connect(self._defaults_changed)
        self.date_label = QLabel()
        self.date_combo = QComboBox()
        self.date_combo.addItem("", DateSource.MODIFIED.value)
        self.date_combo.addItem("", DateSource.CREATED.value)
        self.date_combo.currentIndexChanged.connect(self._defaults_changed)
        self.fallback_label = QLabel()
        self.fallback_edit = QLineEdit()
        self.fallback_edit.editingFinished.connect(self._defaults_changed)
        form.addRow(self.mode_label, self.mode_combo)
        form.addRow("", self.include_check)
        form.addRow(self.depth_label, self.depth_spin)
        form.addRow(self.date_label, self.date_combo)
        form.addRow(self.fallback_label, self.fallback_edit)
        layout.addWidget(defaults)

        safety, form = self._card("settings.behaviour")
        self.confirm_check = QCheckBox()
        self.confirm_check.toggled.connect(self._behaviour_changed)
        self.threshold_label = QLabel()
        self.threshold_spin = _spin(1, 100000)
        self.threshold_spin.valueChanged.connect(self._behaviour_changed)
        self.min_age_label = QLabel()
        self.min_age_spin = _spin(0, 3600)
        self.min_age_spin.valueChanged.connect(self._behaviour_changed)
        self.close_tray_check = QCheckBox()
        self.close_tray_check.toggled.connect(self._behaviour_changed)
        self.autostart_check = QCheckBox()
        self.autostart_check.toggled.connect(self._behaviour_changed)
        self.watch_settle_label = QLabel()
        self.watch_settle_spin = _spin(1, 600)
        self.watch_settle_spin.valueChanged.connect(self._behaviour_changed)
        form.addRow("", self.confirm_check)
        form.addRow(self.threshold_label, self.threshold_spin)
        form.addRow(self.min_age_label, self.min_age_spin)
        form.addRow("", self.close_tray_check)
        form.addRow("", self.autostart_check)
        form.addRow(self.watch_settle_label, self.watch_settle_spin)
        layout.addWidget(safety)

        history, form = self._card("settings.history")
        self.runs_label = QLabel()
        self.runs_spin = _spin(1, 1000)
        self.runs_spin.valueChanged.connect(self._history_changed)
        self.days_label = QLabel()
        self.days_spin = _spin(1, 3650)
        self.days_spin.valueChanged.connect(self._history_changed)
        form.addRow(self.runs_label, self.runs_spin)
        form.addRow(self.days_label, self.days_spin)
        layout.addWidget(history)

        ignore, form = self._card("settings.ignore")
        self.ignore_edit = QPlainTextEdit()
        self.ignore_edit.setMinimumHeight(90)
        self.ignore_edit.textChanged.connect(self._defaults_changed)
        form.addRow(self.ignore_edit)
        layout.addWidget(ignore)
        layout.addStretch(1)
        scroll.setWidget(content)
        return scroll

    def _build_rules(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        self.rules_intro = QLabel()
        self.rules_intro.setObjectName("Hint")
        self.rules_intro.setWordWrap(True)
        layout.addWidget(self.rules_intro)
        self.rules_table = QTableWidget(0, 5)
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rules_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.verticalHeader().setDefaultSectionSize(32)
        self.rules_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.rules_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.rules_table.setColumnWidth(0, 55)
        self.rules_table.setColumnWidth(2, 220)
        self.rules_table.setColumnWidth(3, 170)
        self.rules_table.itemSelectionChanged.connect(self._rule_selection_changed)
        self.rules_table.doubleClicked.connect(lambda _index: self.edit_rule())
        layout.addWidget(self.rules_table, 1)
        self.rules_empty = QLabel()
        self.rules_empty.setObjectName("Muted")
        self.rules_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.rules_empty)
        buttons = QHBoxLayout()
        self.add_button = QPushButton()
        self.add_button.setProperty("role", "primary")
        self.add_button.clicked.connect(self.add_rule)
        self.edit_button = QPushButton()
        self.edit_button.clicked.connect(self.edit_rule)
        self.duplicate_button = QPushButton()
        self.duplicate_button.clicked.connect(self.duplicate_rule)
        self.delete_button = QPushButton()
        self.delete_button.setProperty("role", "danger")
        self.delete_button.clicked.connect(self.delete_rule)
        self.up_button = QPushButton("↑")
        self.up_button.setFixedWidth(34)
        self.up_button.clicked.connect(lambda: self.move_rule(-1))
        self.down_button = QPushButton("↓")
        self.down_button.setFixedWidth(34)
        self.down_button.clicked.connect(lambda: self.move_rule(1))
        self.import_button = QPushButton()
        self.import_button.clicked.connect(self.import_rules_file)
        self.export_button = QPushButton()
        self.export_button.clicked.connect(self.export_rules_file)
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self.reset_rules)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.edit_button)
        buttons.addWidget(self.duplicate_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.up_button)
        buttons.addWidget(self.down_button)
        buttons.addStretch(1)
        buttons.addWidget(self.import_button)
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.reset_button)
        layout.addLayout(buttons)
        return page

    def _build_about(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        self.about_label = QLabel()
        self.about_label.setWordWrap(True)
        self.about_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.about_label)
        self.open_data_button = QPushButton()
        self.open_data_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.data_dir))))
        layout.addWidget(self.open_data_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        return page

    # -- translation -----------------------------------------------------
    def retranslate(self) -> None:
        self.title_label.setText(tr("settings.title"))
        self.subtitle_label.setText(tr("settings.auto_saved"))
        self.tabs.setTabText(0, tr("settings.tab_general"))
        self.tabs.setTabText(1, tr("settings.tab_rules"))
        self.tabs.setTabText(2, tr("settings.tab_about"))
        for widget in self.findChildren(QLabel):
            key = widget.property("translation_key")
            if key:
                widget.setText(tr(str(key)))
        self.language_label.setText(tr("settings.language"))
        self.theme_label.setText(tr("settings.theme"))
        self.language_combo.setItemText(0, tr("settings.lang_system"))
        self.language_combo.setItemText(1, tr("settings.lang_en"))
        self.language_combo.setItemText(2, tr("settings.lang_bn"))
        self.theme_combo.setItemText(0, tr("settings.theme_system"))
        self.theme_combo.setItemText(1, tr("settings.theme_light"))
        self.theme_combo.setItemText(2, tr("settings.theme_dark"))
        self.mode_label.setText(tr("settings.mode"))
        update_mode_combo(self.mode_combo)
        self.date_label.setText(tr("settings.date_source"))
        self.include_check.setText(tr("settings.include_subfolders"))
        self.depth_label.setText(tr("settings.max_depth"))
        self.fallback_label.setText(tr("settings.fallback"))
        self.date_combo.setItemText(0, tr("settings.date_modified"))
        self.date_combo.setItemText(1, tr("settings.date_created"))
        self.confirm_check.setText(tr("settings.confirm"))
        self.threshold_label.setText(tr("settings.confirm_threshold"))
        self.min_age_label.setText(tr("settings.min_age"))
        self.close_tray_check.setText(tr("settings.close_to_tray"))
        self.autostart_check.setText(tr("settings.start_with_system"))
        self.watch_settle_label.setText(tr("settings.watch_settle"))
        self.runs_label.setText(tr("settings.retention_runs"))
        self.days_label.setText(tr("settings.retention_days"))
        self.rules_intro.setText(tr("settings.rules_intro"))
        self.rules_table.setHorizontalHeaderLabels([
            tr("settings.rule_enabled"),
            tr("settings.rule_name"),
            tr("settings.rule_extensions"),
            tr("settings.rule_pattern"),
            tr("settings.rule_dest"),
        ])
        self.rules_empty.setText(tr("settings.rules_empty"))
        self.add_button.setText(tr("settings.add_rule"))
        self.edit_button.setText(tr("settings.edit_rule"))
        self.duplicate_button.setText(tr("settings.duplicate_rule"))
        self.delete_button.setText(tr("settings.delete_rule"))
        self.import_button.setText(tr("settings.import_rules"))
        self.export_button.setText(tr("settings.export_rules"))
        self.reset_button.setText(tr("settings.reset_rules"))
        self.about_label.setText(tr("settings.about_text", version=__version__, data=self.data_dir))
        self.open_data_button.setText(tr("settings.open_data"))
        self.status_label.setText("")
        if self.settings.language != "system":
            index = self.language_combo.findData(self.settings.language)
            if index >= 0:
                with QSignalBlocker(self.language_combo):
                    self.language_combo.setCurrentIndex(index)
        self._refresh_rules()

    # -- synchronisation -------------------------------------------------
    def _sync_from_settings(self) -> None:
        s = self.settings
        controls = [
            self.language_combo,
            self.theme_combo,
            self.mode_combo,
            self.include_check,
            self.depth_spin,
            self.date_combo,
            self.fallback_edit,
            self.confirm_check,
            self.threshold_spin,
            self.min_age_spin,
            self.close_tray_check,
            self.autostart_check,
            self.watch_settle_spin,
            self.runs_spin,
            self.days_spin,
            self.ignore_edit,
        ]
        blockers = [QSignalBlocker(widget) for widget in controls]
        self._set_combo(self.language_combo, s.language)
        self._set_combo(self.theme_combo, s.theme)
        self._set_combo(self.mode_combo, s.mode.value)
        self._set_combo(self.date_combo, s.date_source.value)
        self.include_check.setChecked(s.include_subfolders)
        self.depth_spin.setValue(s.max_depth)
        self.depth_spin.setEnabled(s.include_subfolders)
        self.fallback_edit.setText(s.fallback_folder)
        self.confirm_check.setChecked(s.confirm_before_run)
        self.threshold_spin.setValue(s.confirm_threshold)
        self.threshold_spin.setEnabled(s.confirm_before_run)
        self.min_age_spin.setValue(s.min_age_seconds)
        self.close_tray_check.setChecked(s.close_to_tray)
        self.autostart_check.setChecked(s.start_with_system)
        self.watch_settle_spin.setValue(s.watch_settle_seconds)
        self.runs_spin.setValue(s.history_retention_runs)
        self.days_spin.setValue(s.history_retention_days)
        self.ignore_edit.setPlainText("\n".join(s.ignore_patterns))
        del blockers
        self._refresh_rules()

    @staticmethod
    def _set_combo(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    # -- general handlers ------------------------------------------------
    def _language_changed(self, *_args: object) -> None:
        code = self.language_combo.currentData()
        if not isinstance(code, str):
            return
        self.settings.language = code
        self._persist()
        self.language_changed.emit(code)

    def _theme_changed(self, *_args: object) -> None:
        code = self.theme_combo.currentData()
        if not isinstance(code, str):
            return
        self.settings.theme = code
        self._persist()
        self.theme_changed.emit(code)

    def _defaults_changed(self, *_args: object) -> None:
        self.settings.mode = OrganizeMode(self.mode_combo.currentData())
        self.settings.include_subfolders = self.include_check.isChecked()
        self.settings.max_depth = self.depth_spin.value()
        self.settings.date_source = DateSource(self.date_combo.currentData())
        fallback = self.fallback_edit.text().strip()
        self.settings.fallback_folder = fallback or "Others"
        self.settings.ignore_patterns = [line.strip() for line in self.ignore_edit.toPlainText().splitlines() if line.strip()]
        self.depth_spin.setEnabled(self.include_check.isChecked())
        self._schedule_save()
        self.defaults_changed.emit()

    def _behaviour_changed(self, *_args: object) -> None:
        self.settings.confirm_before_run = self.confirm_check.isChecked()
        self.settings.confirm_threshold = self.threshold_spin.value()
        self.settings.min_age_seconds = self.min_age_spin.value()
        self.settings.close_to_tray = self.close_tray_check.isChecked()
        self.settings.start_with_system = self.autostart_check.isChecked()
        self.settings.watch_settle_seconds = self.watch_settle_spin.value()
        self.threshold_spin.setEnabled(self.confirm_check.isChecked())
        self._schedule_save()
        self.defaults_changed.emit()

    def _history_changed(self, *_args: object) -> None:
        self.settings.history_retention_runs = self.runs_spin.value()
        self.settings.history_retention_days = self.days_spin.value()
        self._schedule_save()

    def _schedule_save(self) -> None:
        self._save_timer.start()

    def _persist(self) -> None:
        self._save_timer.stop()
        try:
            save_settings(self.settings_path, self.settings)
        except OSError as exc:
            QMessageBox.warning(self, tr("common.warning"), str(exc))
            return
        self.status_label.setText(tr("settings.saved"))
        self._status_timer.start(2500)
        self.activity.emit(tr("settings.saved"))

    # -- rules -----------------------------------------------------------
    def _refresh_rules(self) -> None:
        rules = self.settings.rules
        self.rules_table.setRowCount(0)
        self.rules_table.setRowCount(len(rules))
        for row, rule in enumerate(rules):
            values = (
                tr("common.yes") if rule.enabled else tr("common.no"),
                rule.name,
                ", ".join(sorted(rule.extensions)) or "—",
                rule.name_glob or "—",
                rule.dest,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.rules_table.setItem(row, column, item)
        self.rules_empty.setVisible(not rules)
        self.rules_table.setVisible(bool(rules))
        self._rule_selection_changed()

    def _selected_rule_index(self) -> int:
        rows = self.rules_table.selectionModel().selectedRows() if self.rules_table.selectionModel() else []
        return rows[0].row() if rows else -1

    def _rule_selection_changed(self) -> None:
        index = self._selected_rule_index()
        count = len(self.settings.rules)
        self.edit_button.setEnabled(index >= 0)
        self.duplicate_button.setEnabled(index >= 0)
        self.delete_button.setEnabled(index >= 0)
        self.up_button.setEnabled(index > 0)
        self.down_button.setEnabled(0 <= index < count - 1)

    def _save_rules(self) -> None:
        self._persist()
        self._refresh_rules()
        self.rules_changed.emit()
        self.defaults_changed.emit()

    def add_rule(self) -> None:
        dialog = RuleDialog(None, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.rules.append(dialog.result_rule())
            self._save_rules()
            self.rules_table.selectRow(len(self.settings.rules) - 1)

    def edit_rule(self) -> None:
        index = self._selected_rule_index()
        if not (0 <= index < len(self.settings.rules)):
            return
        dialog = RuleDialog(self.settings.rules[index], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings.rules[index] = dialog.result_rule()
            self._save_rules()
            self.rules_table.selectRow(index)

    def duplicate_rule(self) -> None:
        index = self._selected_rule_index()
        if not (0 <= index < len(self.settings.rules)):
            return
        original = self.settings.rules[index]
        copy = Rule(
            id=uuid4().hex[:10],
            name=original.name + " copy",
            enabled=original.enabled,
            extensions=original.extensions,
            name_glob=original.name_glob,
            min_size=original.min_size,
            max_size=original.max_size,
            older_than_days=original.older_than_days,
            newer_than_days=original.newer_than_days,
            dest=original.dest,
        )
        self.settings.rules.insert(index + 1, copy)
        self._save_rules()
        self.rules_table.selectRow(index + 1)

    def delete_rule(self) -> None:
        index = self._selected_rule_index()
        if not (0 <= index < len(self.settings.rules)):
            return
        if not self._confirm(tr("settings.delete_rule"), tr("settings.delete_rule_confirm", name=self.settings.rules[index].name)):
            return
        del self.settings.rules[index]
        self._save_rules()
        self.rules_table.selectRow(min(index, len(self.settings.rules) - 1))

    def move_rule(self, delta: int) -> None:
        index = self._selected_rule_index()
        target = index + delta
        if not (0 <= index < len(self.settings.rules)) or not (0 <= target < len(self.settings.rules)):
            return
        rules = self.settings.rules
        rules[index], rules[target] = rules[target], rules[index]
        self._save_rules()
        self.rules_table.selectRow(target)

    def import_rules_file(self) -> None:
        filename, _filter = QFileDialog.getOpenFileName(self, tr("settings.import_title"), str(Path.home()), "JSON (*.json)")
        if not filename:
            return
        try:
            payload = Path(filename).read_text(encoding="utf-8")
            rules = import_rules(payload)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, tr("common.warning"), tr("settings.import_failed", message=str(exc)))
            return
        self.settings.rules.extend(rules)
        self._save_rules()
        QMessageBox.information(self, tr("settings.import_title"), tr("settings.import_done", count=len(rules)))

    def export_rules_file(self) -> None:
        filename, _filter = QFileDialog.getSaveFileName(self, tr("settings.export_title"), str(Path.home() / "tidyfolder-rules.json"), "JSON (*.json)")
        if not filename:
            return
        try:
            Path(filename).write_text(export_rules(self.settings.rules), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, tr("common.warning"), tr("settings.export_failed", message=str(exc)))
            return
        QMessageBox.information(self, tr("settings.export_title"), tr("settings.import_done", count=len(self.settings.rules)))

    def reset_rules(self) -> None:
        if not self._confirm(tr("settings.reset_rules"), tr("settings.reset_rules_confirm")):
            return
        from tidyfolder.core.categories import default_rules

        self.settings.rules = default_rules()
        self._save_rules()

    def _confirm(self, title: str, body: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(body)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        return box.exec() == QMessageBox.StandardButton.Yes

    def apply_settings(self) -> None:
        self._sync_from_settings()
        self._refresh_rules()
