"""Table-model and formatting tests, including a 20k-row preview."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path

from PySide6.QtCore import QModelIndex, Qt

from tidyfolder.core.journal import RunSummary
from tidyfolder.core.models import ItemStatus, OrganizeMode, Plan, PlanItem, PlanOptions
from tidyfolder.ui.formatting import (
    display_path,
    folder_name,
    format_datetime,
    format_timestamp_ns,
    human_size,
    mode_label,
)
from tidyfolder.ui.i18n import EN
from tidyfolder.ui.models import HistoryTableModel, PlanTableModel


def _item(root: Path, index: int, **overrides) -> PlanItem:
    src = root / f"file-{index:07d}.pdf"
    values: dict = {
        "src": src,
        "dest": root / "PDFs" / src.name,
        "rule_id": "pdf",
        "category": "PDFs",
        "size": 1024 + index,
        "mtime_ns": 1_700_000_000_000_000_000,
    }
    values.update(overrides)
    return PlanItem(**values)


def _plan(root: Path, count: int) -> Plan:
    items = [_item(root, index) for index in range(count)]
    return Plan(
        root=root,
        mode=OrganizeMode.BY_TYPE,
        items=items,
        skipped=[],
        options=PlanOptions(),
        created_at=datetime.now(UTC),
    )


def test_plan_model_virtualizes_twenty_thousand_rows(tmp_path: Path) -> None:
    plan = _plan(tmp_path, 20_000)
    model = PlanTableModel()
    started = time.monotonic()
    model.set_plan(plan)
    assert model.rowCount() == 20_000
    assert model.columnCount() == 7
    for row in (0, 999, 19_999):
        assert model.data(model.index(row, 1)) == f"file-{row:07d}.pdf"
        assert model.data(model.index(row, 2)) == "PDFs"
    assert model.data(model.index(19_999, 6)) == EN["organize.status_planned"]
    assert time.monotonic() - started < 5
    model.set_plan(None)
    assert model.rowCount() == 0


def test_plan_model_checkbox_updates_selection(tmp_path: Path) -> None:
    model = PlanTableModel()
    model.set_plan(_plan(tmp_path, 3))
    changes: list[int] = []
    model.selection_changed.connect(lambda: changes.append(1))
    index = model.index(1, 0)
    assert model.flags(index) & Qt.ItemFlag.ItemIsUserCheckable
    assert model.setData(index, Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
    item = model.item_at(1)
    assert item is not None and item.selected is False
    assert changes == [1]
    assert model.data(index, Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Unchecked
    assert not model.setData(model.index(0, 1), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)


def test_plan_model_skipped_rows_are_not_checkable(tmp_path: Path) -> None:
    skipped = _item(tmp_path, 0, status=ItemStatus.SKIPPED, reason="Already organized", dest=tmp_path / "x.pdf")
    plan = Plan(tmp_path, OrganizeMode.BY_TYPE, [skipped], [], PlanOptions(), datetime.now(UTC))
    model = PlanTableModel()
    model.set_plan(plan)
    index = model.index(0, 0)
    assert not model.flags(index) & Qt.ItemFlag.ItemIsUserCheckable
    assert model.data(index, Qt.ItemDataRole.CheckStateRole) is None
    assert model.data(model.index(0, 6)) == "Already organized"
    assert model.data(model.index(0, 5)) == "—"
    assert not model.setData(index, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)


def test_plan_model_headers_are_english(tmp_path: Path) -> None:
    model = PlanTableModel()
    model.set_plan(_plan(tmp_path, 1))
    assert model.headerData(1, Qt.Orientation.Horizontal) == EN["organize.col_name"]


def _summary(tmp_path: Path, **overrides) -> RunSummary:
    values: dict = {
        "run_id": "run-1",
        "path": tmp_path / "journals" / "run-1.jsonl",
        "root": tmp_path / "Download",
        "mode": "by_type",
        "source": "manual",
        "started_at": datetime(2030, 7, 15, 12, 0, tzinfo=UTC),
        "status": "completed",
        "moved": 3,
        "failed": 0,
        "skipped": 1,
        "interrupted": False,
        "undone": False,
        "record_count": 8,
    }
    values.update(overrides)
    return RunSummary(**values)


def test_history_model_shows_status_source_and_tooltip(tmp_path: Path) -> None:
    model = HistoryTableModel()
    failed = _summary(
        tmp_path,
        run_id="run-2",
        status="failed",
        source="watch",
        failures=[{"path": "report.pdf", "message": "Access denied"}],
    )
    model.set_summaries([_summary(tmp_path), failed, _summary(tmp_path, run_id="run-3", undone=True)])
    assert model.rowCount() == 3
    assert model.data(model.index(0, 1)) == "Download"
    assert model.data(model.index(0, 2)) == EN["mode.by_type"]
    assert model.data(model.index(0, 3)) == EN["history.status_completed"]
    assert model.data(model.index(1, 7)) == EN["history.source_watch"]
    assert "Access denied" in model.data(model.index(1, 0), Qt.ItemDataRole.ToolTipRole)
    assert model.data(model.index(2, 3)) == EN["history.status_undone"]
    assert model.data(model.index(0, 3)) == EN["history.status_completed"]
    assert model.data(QModelIndex()) is None
    assert model.summary_at(9) is None
    assert model.summary_at(0) is not None and model.summary_at(0).run_id == "run-1"


def test_history_model_labels_undo_results(tmp_path: Path) -> None:
    model = HistoryTableModel()
    model.set_summaries(
        [
            _summary(tmp_path, run_id="run-4", status="failed", undo_status="failed", failed=0, undo_failed=2),
            _summary(tmp_path, run_id="run-5", status="cancelled", undo_status="cancelled"),
            _summary(tmp_path, run_id="run-6", status="completed", undo_status="undone", undone=True),
        ]
    )
    assert model.data(model.index(0, 3)) == EN["history.status_undo_failed"]
    assert model.data(model.index(1, 3)) == EN["history.status_undo_cancelled"]
    assert model.data(model.index(2, 3)) == EN["history.status_undone"]
    # The Failed column still counts organize failures, not undo failures.
    assert model.data(model.index(0, 6)) == "0"


def test_formatting_helpers() -> None:
    assert human_size(0) == "0 B"
    assert human_size(999) == "999 B"
    assert human_size(1024) == "1.0 KB"
    assert human_size(10 * 1024 * 1024) == "10 MB"
    assert human_size(-5) == "0 B"
    assert format_timestamp_ns(1_700_000_000_000_000_000)
    assert format_timestamp_ns(10**30) == ""
    assert format_datetime(None) == ""
    assert format_datetime(datetime(2030, 7, 15, 12, 0))
    assert mode_label(OrganizeMode.BY_DATE) == EN["mode.by_date"]
    long_path = Path("C:/" + "x" * 200)
    assert len(display_path(long_path)) == 110
    assert display_path(long_path).startswith("\u2026")
    assert folder_name(Path("C:/Users/Example")) == "Example"
