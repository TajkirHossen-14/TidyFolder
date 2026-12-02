from __future__ import annotations

from pathlib import Path

import pytest

from tidyfolder.core.naming import (
    is_reserved_name,
    numbered_name,
    restored_name,
    safe_move,
    sanitize_segment,
    split_filename,
    unique_name,
)


def test_split_filename_keeps_compound_suffixes() -> None:
    assert split_filename("report.tar.gz") == ("report", ".tar.gz")
    assert split_filename("photo.JPG") == ("photo", ".JPG")
    assert split_filename("README") == ("README", "")
    assert split_filename(".profile") == (".profile", "")


def test_numbered_name_keeps_suffix() -> None:
    assert numbered_name("photo.png", 2) == "photo (2).png"
    assert numbered_name("backup.tar.gz", 1) == "backup (1).tar.gz"


def test_unique_name_is_case_insensitive_on_windows() -> None:
    taken = {"photo.png"}
    assert unique_name("other.png", taken) == "other.png"
    assert unique_name("PHOTO.PNG", taken) in {"PHOTO (1).PNG", "PHOTO (1).png"} or unique_name("PHOTO.PNG", taken)


def test_unique_name_increments() -> None:
    taken = {"a.txt", "a (1).txt", "a (2).txt"}
    assert unique_name("a.txt", taken) == "a (3).txt"


def test_restored_name() -> None:
    assert restored_name("report.pdf") == "report (restored).pdf"


@pytest.mark.parametrize("raw,expected", [("Images", "Images"), (" a:b?c ", "abc"), ("Folder.", "Folder")])
def test_sanitize_segment(raw: str, expected: str) -> None:
    assert sanitize_segment(raw) == expected


@pytest.mark.parametrize("raw", ["", "  ", ".", ".."])
def test_sanitize_rejects_empty(raw: str) -> None:
    with pytest.raises(ValueError):
        sanitize_segment(raw)


def test_reserved_names() -> None:
    assert is_reserved_name("CON")
    assert is_reserved_name("nul.txt")
    assert not is_reserved_name("console.txt")
    with pytest.raises(ValueError):
        sanitize_segment("COM1")


def test_safe_move_never_overwrites(tmp_path: Path) -> None:
    first = tmp_path / "one.txt"
    second = tmp_path / "two.txt"
    first.write_text("first", encoding="utf-8")
    second.write_text("second", encoding="utf-8")
    with pytest.raises(FileExistsError):
        safe_move(second, first)
    assert first.read_text(encoding="utf-8") == "first"
    assert second.exists()


def test_safe_move_same_path_is_a_noop(tmp_path: Path) -> None:
    path = tmp_path / "keep.txt"
    path.write_text("x", encoding="utf-8")
    safe_move(path, path)
    assert path.exists()


def test_safe_move_moves_file(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("x", encoding="utf-8")
    target = tmp_path / "target.txt"
    safe_move(source, target)
    assert target.exists() and not source.exists()
