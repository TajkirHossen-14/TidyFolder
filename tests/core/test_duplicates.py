from __future__ import annotations

import sys
import types
from pathlib import Path

from tests.conftest import make_file
from tidyfolder.core import duplicates as duplicates_module
from tidyfolder.core.duplicates import (
    DuplicateGroup,
    find_duplicates,
    keep_in_folder,
    keep_newest,
    keep_oldest,
    keep_shortest_path,
    move_duplicates,
    trash_files,
)


def test_finds_identical_files(tmp_path: Path, make_file) -> None:
    first = make_file("a.txt", data=b"same content")
    second = make_file("copy.txt", data=b"same content")
    make_file("different.txt", data=b"other content")
    result = find_duplicates(tmp_path)
    assert len(result.groups) == 1
    assert set(result.groups[0].files) == {first, second}
    assert result.groups[0].wasted_bytes == len(b"same content")
    assert result.groups[0].copies == 2


def test_same_size_different_content_is_not_a_duplicate(tmp_path: Path, make_file) -> None:
    make_file("a.txt", data=b"aaaa")
    make_file("b.txt", data=b"bbbb")
    assert find_duplicates(tmp_path).groups == []


def test_non_recursive_ignores_subfolders(tmp_path: Path, make_file) -> None:
    make_file("a.txt", data=b"x")
    make_file("sub/b.txt", data=b"x")
    assert find_duplicates(tmp_path, recursive=False).groups == []


def test_min_size(tmp_path: Path, make_file) -> None:
    make_file("a.txt", data=b"tiny")
    make_file("b.txt", data=b"tiny")
    assert find_duplicates(tmp_path, min_size=10).groups == []


def test_cancellation(tmp_path: Path, make_file) -> None:
    import threading

    make_file("a.txt", data=b"x")
    cancel = threading.Event()
    cancel.set()
    result = find_duplicates(tmp_path, cancel_event=cancel)
    assert result.cancelled


def test_cloud_placeholders_are_never_hashed(tmp_path: Path, make_file, monkeypatch) -> None:
    make_file("a.txt", data=b"x")
    make_file("b.txt", data=b"x")
    monkeypatch.setattr(duplicates_module, "is_cloud_placeholder", lambda _path: True)
    result = find_duplicates(tmp_path)
    assert result.groups == []
    assert result.skipped == 2


def test_keep_helpers(tmp_path: Path, make_file) -> None:
    old = make_file("a.txt", data=b"old", age_days=10)
    new = make_file("sub/b.txt", data=b"new", age_days=1)
    group = DuplicateGroup(size=3, digest="d", files=(old, new))
    assert keep_newest(group) == new
    assert keep_oldest(group) == old
    assert keep_shortest_path(group) == old
    assert keep_in_folder(group, tmp_path / "sub") == new
    assert keep_in_folder(group, tmp_path / "elsewhere") is None


def test_trash_files_uses_recycle_bin(tmp_path: Path, make_file, monkeypatch) -> None:
    path = make_file("a.txt")
    calls: list[str] = []
    fake = types.SimpleNamespace(send2trash=lambda value: calls.append(str(value)))
    monkeypatch.setitem(sys.modules, "send2trash", fake)
    assert trash_files([path]) == []
    assert calls == [str(path)]


def test_trash_failure_is_reported(tmp_path: Path, make_file, monkeypatch) -> None:
    path = make_file("a.txt")

    def boom(_value: str) -> None:
        raise OSError("locked")

    fake = types.SimpleNamespace(send2trash=boom)
    monkeypatch.setitem(sys.modules, "send2trash", fake)
    failures = trash_files([path])
    assert failures and failures[0].path == path


def test_move_duplicates_never_overwrites(tmp_path: Path, make_file) -> None:
    source = make_file("a.txt", data=b"new")
    destination = tmp_path / "Duplicates"
    destination.mkdir()
    (destination / "a.txt").write_bytes(b"old")
    failures = move_duplicates([source], destination)
    assert failures == []
    assert (destination / "a.txt").read_bytes() == b"old"
    assert (destination / "a (1).txt").read_bytes() == b"new"
    assert not source.exists()
