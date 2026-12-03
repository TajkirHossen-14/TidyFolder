"""Small formatting helpers shared by the pages."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QComboBox

from tidyfolder.core.models import OrganizeMode
from tidyfolder.core.planner import mode_choices
from tidyfolder.ui.i18n import tr


def human_size(size: int) -> str:
    value = float(max(0, size))
    units = ("B", "KB", "MB", "GB", "TB")
    for index, unit in enumerate(units):
        if value < 1024 or index == len(units) - 1:
            if index == 0:
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}" if value < 10 else f"{value:.0f} {unit}"
        value /= 1024
    return f"{int(value)} B"


def format_timestamp_ns(value: int) -> str:
    try:
        moment = datetime.fromtimestamp(value / 1_000_000_000)
        return moment.strftime("%Y-%m-%d %H:%M") if moment.year != datetime.now().year else moment.strftime("%b %d, %H:%M")
    except (OSError, OverflowError, ValueError):
        return ""


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    try:
        moment = value.astimezone()
    except (OSError, OverflowError, ValueError):
        moment = value
    return moment.strftime("%Y-%m-%d %H:%M") if moment.year != datetime.now().year else moment.strftime("%b %d, %H:%M")


MODE_VALUES = frozenset({"by_type", "by_date", "by_type_then_date", "by_extension"})


def mode_label(mode: OrganizeMode | str) -> str:
    """Translated label for an organize mode."""
    return tr(f"mode.{OrganizeMode(mode).value}")


def mode_choices_localized() -> list[tuple[OrganizeMode, str]]:
    """Every mode in UI order, paired with its translated label."""
    return [(mode, tr(f"mode.{mode.value}")) for mode in mode_choices()]


def update_mode_combo(combo: QComboBox) -> None:
    """Refresh the mode labels in place."""
    for index in range(combo.count()):
        data = combo.itemData(index)
        if isinstance(data, str) and data in MODE_VALUES:
            combo.setItemText(index, tr(f"mode.{data}"))


def display_path(path: Path) -> str:
    text = str(path)
    return text if len(text) <= 110 else "…" + text[-109:]


def folder_name(path: Path) -> str:
    return path.name or str(path)
