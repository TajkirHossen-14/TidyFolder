from __future__ import annotations

import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from tests.conftest import fixed_now, make_entry, make_file, make_options
from tidyfolder.core.models import ConflictPolicy, FileEntry, ItemStatus, OrganizeMode, Rule
from tidyfolder.core.planner import apply_row_destination, build_plan, mode_choices, select_all


def dest_names(plan) -> list[str]:
    return [item.dest.relative_to(plan.root).as_posix() for item in plan.items]


def test_plan_is_deterministic_and_sorted(tmp_path: Path, make_file) -> None:
    first = make_file("beta.pdf")
    second = make_file("alpha.jpg")
    entries = [make_entry(first), make_entry(second)]
    plan = build_plan(entries, tmp_path, make_options(), now=fixed_now())
    assert [item.src.name for item in plan.items] == ["alpha.jpg", "beta.pdf"]
    assert dest_names(plan) == ["Images/alpha.jpg", "PDFs/beta.pdf"]
    assert all(item.status is ItemStatus.PLANNED for item in plan.items)
    assert plan.mode is OrganizeMode.BY_TYPE


def test_existing_destination_is_renamed_not_overwritten(tmp_path: Path, make_file) -> None:
    make_file("PDFs/report.pdf", data=b"old")
    report = make_file("report.pdf", data=b"new")
    plan = build_plan([make_entry(report)], tmp_path, make_options(), now=fixed_now())
    item = plan.items[0]
    assert item.dest == tmp_path / "PDFs" / "report (1).pdf"
    assert item.dest.name != report.name


def test_collision_between_two_sources_is_resolved_in_one_plan(tmp_path: Path, make_file) -> None:
    a = make_file("a/report.pdf", data=b"a")
    b = make_file("b/report.pdf", data=b"b")
    plan = build_plan([make_entry(a), make_entry(b)], tmp_path, make_options(), now=fixed_now())
    assert [item.dest.name for item in plan.items] == ["report.pdf", "report (1).pdf"]


def test_skip_policy(tmp_path: Path, make_file) -> None:
    make_file("PDFs/report.pdf")
    report = make_file("report.pdf", data=b"different")
    opts = make_options(conflict_policy=ConflictPolicy.SKIP)
    plan = build_plan([make_entry(report)], tmp_path, opts, now=fixed_now())
    item = plan.items[0]
    assert item.status is ItemStatus.SKIPPED
    assert "already exists" in (item.reason or "")
    assert plan.skipped[0].name == "report.pdf"


def test_skip_if_identical(tmp_path: Path, make_file) -> None:
    make_file("PDFs/same.pdf", data=b"same-bytes")
    same = make_file("same.pdf", data=b"same-bytes")
    opts = make_options(conflict_policy=ConflictPolicy.SKIP_IF_IDENTICAL)
    plan = build_plan([make_entry(same)], tmp_path, opts, now=fixed_now())
    assert plan.items[0].status is ItemStatus.SKIPPED
    assert "identical" in (plan.items[0].reason or "")


def test_skip_if_identical_keeps_different_files(tmp_path: Path, make_file) -> None:
    make_file("PDFs/same.pdf", data=b"old-bytes")
    same = make_file("same.pdf", data=b"new-bytes")
    opts = make_options(conflict_policy=ConflictPolicy.SKIP_IF_IDENTICAL)
    plan = build_plan([make_entry(same)], tmp_path, opts, now=fixed_now())
    assert plan.items[0].status is ItemStatus.PLANNED
    assert plan.items[0].dest.name == "same (1).pdf"


def test_fallback_folder_for_unknown_extension(tmp_path: Path, make_file) -> None:
    path = make_file("Makefile")
    plan = build_plan([make_entry(path)], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].category == "Others"
    assert plan.items[0].dest == tmp_path / "Others" / "Makefile"


def test_recent_files_are_skipped(tmp_path: Path, make_file) -> None:
    path = make_file("fresh.pdf", age_days=0)
    plan = build_plan([make_entry(path)], tmp_path, make_options(), now=datetime.now())
    assert plan.items[0].status is ItemStatus.SKIPPED
    assert "recently" in (plan.items[0].reason or "")


def test_hidden_files_are_skipped(tmp_path: Path) -> None:
    entry = FileEntry(tmp_path / ".env", ".env", "", 5, 0, None, hidden=True)
    plan = build_plan([entry], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].status is ItemStatus.SKIPPED
    assert "Hidden" in (plan.items[0].reason or "")


def test_partial_downloads_are_skipped(tmp_path: Path) -> None:
    entry = FileEntry(tmp_path / "movie.mkv.crdownload", "movie.mkv.crdownload", ".crdownload", 5, 0, None, False)
    plan = build_plan([entry], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].status is ItemStatus.SKIPPED


def test_ignore_patterns(tmp_path: Path, make_file) -> None:
    path = make_file("debug.log")
    opts = make_options(ignore_patterns=("*.log",))
    plan = build_plan([make_entry(path)], tmp_path, opts, now=fixed_now())
    assert plan.items[0].status is ItemStatus.SKIPPED


def test_shortcuts_are_skipped(tmp_path: Path, make_file) -> None:
    path = make_file("link.lnk")
    plan = build_plan([make_entry(path)], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].status is ItemStatus.SKIPPED


def test_already_organized_file_is_skipped(tmp_path: Path, make_file) -> None:
    make_file("Images/photo.jpg")
    path = tmp_path / "Images" / "photo.jpg"
    plan = build_plan([make_entry(path)], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].status is ItemStatus.SKIPPED
    assert "Already organized" in (plan.items[0].reason or "")


def test_category_name_clash_with_a_file_gets_a_folder_suffix(tmp_path: Path, make_file) -> None:
    (tmp_path / "Images").write_text("not a folder", encoding="utf-8")
    photo = make_file("photo.jpg")
    plan = build_plan([make_entry(photo)], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].dest == tmp_path / "Images (folder)" / "photo.jpg"


def test_custom_rule_date_template(tmp_path: Path, make_file) -> None:
    photo = make_file("photo.jpg")
    rule = Rule(id="dated", name="Images", extensions=frozenset({".jpg"}), dest="Pictures/{year}/{month}")
    opts = make_options(rules=(rule,))
    stamped = replace(make_entry(photo), mtime_ns=int(datetime(2020, 1, 2).timestamp() * 1e9))
    plan = build_plan([stamped], tmp_path, opts, now=fixed_now())
    assert dest_names(plan) == ["Pictures/2020/01/photo.jpg"]


def test_cancelled_plan_is_empty(tmp_path: Path, make_file) -> None:
    photo = make_file("photo.jpg")
    cancel = threading.Event()
    cancel.set()
    plan = build_plan([make_entry(photo)], tmp_path, make_options(), cancel_event=cancel)
    assert plan.items == []


def test_progress_callback_is_called(tmp_path: Path) -> None:
    entries = [
        FileEntry(tmp_path / f"file{index}.pdf", f"file{index}.pdf", ".pdf", 1, 0, None, False)
        for index in range(450)
    ]
    seen: list[int] = []
    build_plan(entries, tmp_path, make_options(), now=fixed_now(), on_progress=seen.append)
    assert seen == [200, 400]


def test_stats_count_selected_planned_files(tmp_path: Path, make_file) -> None:
    a = make_file("a.pdf", data=b"1234")
    b = make_file("b.jpg", data=b"12")
    plan = build_plan([make_entry(a), make_entry(b)], tmp_path, make_options(), now=fixed_now())
    stats = plan.stats()
    assert stats.files == 2
    assert stats.total_bytes == 6


def test_select_all_only_touches_planned_rows(tmp_path: Path, make_file) -> None:
    a = make_file("a.pdf")
    recent = make_file("recent.pdf", age_days=0)
    plan = build_plan([make_entry(a), make_entry(recent)], tmp_path, make_options(), now=datetime.now())
    select_all(plan, False)
    assert not any(item.selected for item in plan.items)
    select_all(plan, True)
    planned = [item for item in plan.items if item.status is ItemStatus.PLANNED]
    assert all(item.selected for item in planned)
    assert all(not item.selected for item in plan.items if item.status is ItemStatus.SKIPPED)


def test_apply_row_destination_renames_safely(tmp_path: Path, make_file) -> None:
    photo = make_file("photo.jpg")
    make_file("Pictures/photo.jpg", data=b"existing")
    plan = build_plan([make_entry(photo)], tmp_path, make_options(), now=fixed_now())
    rule = Rule(id="pics", name="Pictures", dest="Pictures")
    apply_row_destination(plan.items[0], rule, tmp_path)
    assert plan.items[0].dest == tmp_path / "Pictures" / "photo (1).jpg"
    assert plan.items[0].category == "Pictures"


def test_mode_choices_cover_every_mode() -> None:
    assert set(mode_choices()) == set(OrganizeMode)
