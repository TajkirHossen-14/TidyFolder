from __future__ import annotations

import hashlib
import sys
from pathlib import Path

from tests.conftest import make_file
from tidyfolder.core.fsutil import (
    attributes_of_stat,
    can_open_for_read,
    ensure_absolute,
    file_attributes,
    has_reparse_flag,
    is_cloud_placeholder,
    is_relative_to,
    key,
    long_path,
    same_file,
    same_path,
    sha256_file,
)


def test_file_attributes_missing_path(tmp_path: Path) -> None:
    assert file_attributes(tmp_path / "missing") == 0


def test_file_attributes_of_real_file(tmp_path: Path, make_file) -> None:
    path = make_file("a.txt")
    assert file_attributes(path) >= 0
    assert attributes_of_stat(path.stat()) >= 0
    assert isinstance(has_reparse_flag(path.stat()), bool)
    assert not is_cloud_placeholder(path)


def test_key_and_same_path(tmp_path: Path) -> None:
    assert key("AbC") == ("abc" if sys.platform in {"win32", "darwin"} else "AbC")
    assert same_path(tmp_path / "A.txt", tmp_path / "a.txt") is (sys.platform in {"win32", "darwin"})


def test_long_path_supports_windows_prefix(tmp_path: Path) -> None:
    deep = tmp_path / ("x" * 120) / ("y" * 120) / "file.txt"
    text = long_path(deep)
    assert text.endswith("file.txt")
    if sys.platform == "win32":
        assert text.startswith("\\\\?\\")


def test_sha256_file_with_limit(tmp_path: Path, make_file) -> None:
    path = make_file("data.bin", data=b"abcdef" * 100)
    full = hashlib.sha256(path.read_bytes()).hexdigest()
    assert sha256_file(path) == full
    prefix = hashlib.sha256((b"abcdef" * 100)[:10]).hexdigest()
    assert sha256_file(path, limit=10) == prefix
    zero = make_file("empty.bin", data=b"")
    assert sha256_file(zero) == hashlib.sha256(b"").hexdigest()


def test_can_open_for_read(tmp_path: Path, make_file) -> None:
    path = make_file("a.txt")
    assert can_open_for_read(path)
    assert not can_open_for_read(tmp_path / "missing.txt")


def test_same_file(tmp_path: Path, make_file) -> None:
    path = make_file("a.txt")
    assert same_file(path, path)
    assert not same_file(path, tmp_path / "missing.txt")


def test_is_relative_to(tmp_path: Path) -> None:
    child = tmp_path / "one" / "two"
    assert is_relative_to(child, tmp_path)
    assert is_relative_to(child, child)
    assert not is_relative_to(tmp_path, child)
    assert not is_relative_to(child, tmp_path / "unrelated")


def test_ensure_absolute(tmp_path: Path, monkeypatch) -> None:
    assert ensure_absolute(tmp_path).is_absolute()
    monkeypatch.chdir(tmp_path)
    assert ensure_absolute(Path("relative.txt")) == tmp_path / "relative.txt"
