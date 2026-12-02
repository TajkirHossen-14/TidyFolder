from __future__ import annotations

from pathlib import Path

from tidyfolder.constants import DATA_DIR_ENV, JOURNAL_DIRNAME, LOG_DIRNAME, PORTABLE_FLAG
from tidyfolder.core import paths


def test_env_override_wins(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "custom"))
    assert paths.resolve_data_dir(tmp_path / "qt") == tmp_path / "custom"


def test_qt_dir_is_used_without_override(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv(DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(paths, "portable_dir", lambda: None)
    assert paths.resolve_data_dir(tmp_path / "qt") == tmp_path / "qt"


def test_portable_flag(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / PORTABLE_FLAG).write_text("", encoding="utf-8")
    monkeypatch.delenv(DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(paths, "_portable_roots", lambda: (tmp_path,))
    assert paths.portable_dir() == tmp_path
    assert paths.resolve_data_dir() == tmp_path / "tidyfolder-data"


def test_data_folders(tmp_path: Path) -> None:
    paths.ensure_data_dirs(tmp_path)
    assert paths.journal_dir(tmp_path).name == JOURNAL_DIRNAME
    assert paths.log_dir(tmp_path).name == LOG_DIRNAME
    assert paths.journal_dir(tmp_path).is_dir()
    assert paths.settings_path(tmp_path).name == "settings.json"
