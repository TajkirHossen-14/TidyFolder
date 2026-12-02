from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

from tidyfolder.core.models import SkippedItem
from tidyfolder.core.scanner import ScanOptions, scan


def names(entries) -> list[str]:
    return sorted(entry.name for entry in entries)


def test_non_recursive_scan_only_lists_top_level(tmp_path: Path, make_file) -> None:
    make_file("top.txt")
    make_file("sub/nested.txt")
    entries = list(scan(tmp_path))
    assert names(entries) == ["top.txt"]


def test_recursive_scan_lists_nested_files(tmp_path: Path, make_file) -> None:
    make_file("top.txt")
    make_file("sub/nested.txt")
    make_file("sub/deep/deeper.txt")
    entries = list(scan(tmp_path, ScanOptions(include_subfolders=True, max_depth=3)))
    assert names(entries) == ["deeper.txt", "nested.txt", "top.txt"]


def test_max_depth_limits_recursion(tmp_path: Path, make_file) -> None:
    make_file("a.txt")
    make_file("one/b.txt")
    make_file("one/two/c.txt")
    entries = list(scan(tmp_path, ScanOptions(include_subfolders=True, max_depth=1)))
    assert names(entries) == ["a.txt", "b.txt"]


def test_hidden_files_are_reported_as_skipped(tmp_path: Path, make_file) -> None:
    make_file(".hidden.txt")
    visible = make_file("visible.txt")
    skipped: list[SkippedItem] = []
    entries = list(scan(tmp_path, ScanOptions(skip_hidden=True), skipped=skipped))
    assert [entry.name for entry in entries] == ["visible.txt"]
    assert any(item.name == ".hidden.txt" for item in skipped)
    assert visible.exists()


def test_shortcuts_are_skipped(tmp_path: Path, make_file) -> None:
    make_file("link.lnk")
    skipped: list[SkippedItem] = []
    entries = list(scan(tmp_path, ScanOptions(skip_shortcuts=True), skipped=skipped))
    assert entries == []
    assert skipped and skipped[0].name == "link.lnk"


def test_ignore_patterns_filter_files(tmp_path: Path, make_file) -> None:
    make_file("debug.log")
    make_file("keep.txt")
    entries = list(scan(tmp_path, ScanOptions(ignore_patterns=("*.log",))))
    assert names(entries) == ["keep.txt"]


def test_excluded_directories_are_not_entered(tmp_path: Path, make_file) -> None:
    make_file("Images/old.jpg")
    make_file("docs/readme.txt")
    entries = list(
        scan(
            tmp_path,
            ScanOptions(include_subfolders=True, max_depth=3, exclude_dirs=frozenset({"images"})),
        )
    )
    assert names(entries) == ["readme.txt"]


def test_cancellation_returns_immediately(tmp_path: Path, make_file) -> None:
    make_file("a.txt")
    cancel = threading.Event()
    cancel.set()
    assert list(scan(tmp_path, cancel_event=cancel)) == []


def test_progress_callback_receives_monotonic_counts(tmp_path: Path, make_file) -> None:
    for index in range(250):
        make_file(f"file{index}.txt")
    seen: list[int] = []
    list(scan(tmp_path, on_progress=seen.append))
    assert seen == sorted(seen)
    assert seen[-1] > 0


def test_symlinks_are_never_followed(tmp_path: Path, make_file) -> None:
    target = make_file("target.txt")
    link = tmp_path / "link.txt"
    try:
        os.symlink(target, link)
    except OSError:
        pytest.skip("Creating symlinks needs developer mode on this machine")
    skipped: list[SkippedItem] = []
    entries = list(scan(tmp_path, skipped=skipped))
    assert names(entries) == ["target.txt"]
    assert any("link" in item.reason.casefold() for item in skipped)


def test_missing_folder_is_reported_not_raised(tmp_path: Path) -> None:
    skipped: list[SkippedItem] = []
    entries = list(scan(tmp_path / "nope", skipped=skipped))
    assert entries == []
    assert skipped


def test_entry_metadata(tmp_path: Path, make_file) -> None:
    path = make_file("photo.JPG", data=b"12345")
    entry = next(scan(tmp_path))
    assert entry.path == path
    assert entry.size == 5
    assert entry.ext == ".jpg"
    assert entry.mtime_ns == path.stat().st_mtime_ns
    assert entry.birth_ns is not None
    assert not entry.hidden
