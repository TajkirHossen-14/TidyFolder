"""Qt table models for the preview and history tables."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

from tidyfolder.core.journal import RunSummary
from tidyfolder.core.models import ItemStatus, Plan, PlanItem
from tidyfolder.ui.formatting import format_datetime, format_timestamp_ns, human_size, mode_label
from tidyfolder.ui.i18n import tr, translate_reason


def _status_color(status: str) -> QColor:
    """Return the theme colour used for a run status label."""
    colors = getattr(QApplication.instance(), "tidyfolder_colors", None)
    if colors is not None:
        mapping = {
            "completed": getattr(colors, "success", None),
            "failed": getattr(colors, "danger", None),
            "cancelled": getattr(colors, "warning", None),
            "interrupted": getattr(colors, "warning", None),
        }
        value = mapping.get(status) or getattr(colors, "muted", None)
        if value:
            return QColor(value)
    return QColor(
        {
            "completed": "#047857",
            "failed": "#B42318",
            "cancelled": "#B54708",
            "interrupted": "#B54708",
        }.get(status, "#64748B")
    )


def _history_status_key(summary: RunSummary) -> str:
    """Pick the status label key; undo outcomes read differently from organize ones."""
    if summary.undone:
        return "history.status_undone"
    if summary.undo_status == "failed":
        return "history.status_undo_failed"
    if summary.undo_status == "cancelled":
        return "history.status_undo_cancelled"
    return f"history.status_{summary.status}"


class PlanTableModel(QAbstractTableModel):
    selection_changed = Signal()

    HEADERS = (
        "organize.col_select",
        "organize.col_name",
        "organize.col_category",
        "organize.col_size",
        "organize.col_modified",
        "organize.col_destination",
        "organize.col_status",
    )

    def __init__(self) -> None:
        super().__init__()
        self.plan: Plan | None = None

    def set_plan(self, plan: Plan | None) -> None:
        self.beginResetModel()
        self.plan = plan
        self.endResetModel()
        self.selection_changed.emit()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid() or self.plan is None:
            return 0
        return len(self.plan.items)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.HEADERS)

    def item_at(self, row: int) -> PlanItem | None:
        if self.plan is None or not (0 <= row < len(self.plan.items)):
            return None
        return self.plan.items[row]

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> object:  # noqa: N802
        if orientation is Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.HEADERS[section]) if section < len(self.HEADERS) else ""
        return None

    def flags(self, index: QModelIndex | QPersistentModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        base = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        item = self.item_at(index.row())
        if item is not None and item.status is ItemStatus.PLANNED:
            base |= Qt.ItemFlag.ItemIsUserCheckable
        return base

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        item = self.item_at(index.row()) if index.isValid() else None
        if item is None:
            return None
        column = index.column()
        if role == Qt.ItemDataRole.CheckStateRole and column == 0:
            if item.status is not ItemStatus.PLANNED:
                return None
            return Qt.CheckState.Checked if item.selected else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DisplayRole:
            if column == 0:
                return "" if item.status is ItemStatus.PLANNED else "—"
            if column == 1:
                return item.name
            if column == 2:
                return item.category
            if column == 3:
                return human_size(item.size)
            if column == 4:
                return format_timestamp_ns(item.mtime_ns)
            if column == 5:
                if item.status is ItemStatus.SKIPPED:
                    return "—"
                try:
                    relative = item.dest.relative_to(self.plan.root) if self.plan is not None else item.dest
                except ValueError:
                    relative = item.dest
                return str(relative)
            if column == 6:
                if item.status is ItemStatus.SKIPPED:
                    return translate_reason(item.reason or tr("organize.status_skipped"))
                if item.status is ItemStatus.DONE:
                    return tr("common.done")
                if item.status is ItemStatus.FAILED:
                    return tr("common.failed")
                return tr("organize.status_planned")
        if role == Qt.ItemDataRole.TextAlignmentRole and column == 3:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.ForegroundRole and item.status is ItemStatus.SKIPPED:
            return QApplication.palette().placeholderText().color()
        if role == Qt.ItemDataRole.FontRole and column == 1:
            font = QFont()
            font.setWeight(QFont.Weight.DemiBold)
            return font
        if role == Qt.ItemDataRole.ToolTipRole:
            lines = [str(item.src)]
            if item.status is ItemStatus.PLANNED:
                lines.append(f"→ {item.dest}")
            elif item.reason:
                lines.append(translate_reason(item.reason))
            return "\n".join(lines)
        if role == Qt.ItemDataRole.UserRole:
            return item
        return None

    def setData(  # noqa: N802
        self, index: QModelIndex | QPersistentModelIndex, value: object, role: int = Qt.ItemDataRole.EditRole
    ) -> bool:
        if role != Qt.ItemDataRole.CheckStateRole or index.column() != 0:
            return False
        item = self.item_at(index.row())
        if item is None or item.status is not ItemStatus.PLANNED:
            return False
        checked = value == Qt.CheckState.Checked.value or value == Qt.CheckState.Checked
        item.selected = bool(checked)
        self.dataChanged.emit(index, index)
        self.selection_changed.emit()
        return True


class HistoryTableModel(QAbstractTableModel):
    HEADERS = (
        "history.col_when",
        "history.col_folder",
        "history.col_mode",
        "history.col_status",
        "history.col_moved",
        "history.col_skipped",
        "history.col_failed",
        "history.col_source",
    )

    def __init__(self) -> None:
        super().__init__()
        self.summaries: list[RunSummary] = []

    def set_summaries(self, summaries: list[RunSummary]) -> None:
        self.beginResetModel()
        self.summaries = summaries
        self.endResetModel()

    def summary_at(self, row: int) -> RunSummary | None:
        if 0 <= row < len(self.summaries):
            return self.summaries[row]
        return None

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.summaries)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> object:  # noqa: N802
        if orientation is Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(self.HEADERS[section]) if section < len(self.HEADERS) else ""
        return None

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        summary = self.summary_at(index.row()) if index.isValid() else None
        if summary is None:
            return None
        column = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            if column == 0:
                return format_datetime(summary.started_at)
            if column == 1:
                return summary.root.name or str(summary.root)
            if column == 2:
                return mode_label(summary.mode)
            if column == 3:
                label_key = _history_status_key(summary)
                return tr(label_key) if label_key in _KNOWN_STATUS_KEYS else summary.status
            if column == 4:
                return str(summary.moved)
            if column == 5:
                return str(summary.skipped)
            if column == 6:
                return str(summary.failed)
            if column == 7:
                return tr({"manual": "history.source_manual", "watch": "history.source_watch", "cli": "history.source_cli"}.get(summary.source, "history.source_manual"))
        if role == Qt.ItemDataRole.TextAlignmentRole and column >= 4:
            return int(Qt.AlignmentFlag.AlignCenter)
        if role == Qt.ItemDataRole.ForegroundRole and column == 3:
            if summary.undone:
                return QApplication.palette().placeholderText().color()
            return _status_color(summary.status)
        if role == Qt.ItemDataRole.ToolTipRole:
            lines = [str(summary.path)]
            if summary.failures:
                lines.extend(f"{failure.get('path', '')}: {failure.get('message', '')}" for failure in summary.failures[:8])
            if summary.interrupted:
                lines.append(tr("history.recovered"))
            return "\n".join(lines)
        if role == Qt.ItemDataRole.UserRole:
            return summary
        return None


_KNOWN_STATUS_KEYS = {
    "history.status_completed",
    "history.status_failed",
    "history.status_cancelled",
    "history.status_interrupted",
    "history.status_undone",
    "history.status_undo_failed",
    "history.status_undo_cancelled",
}
