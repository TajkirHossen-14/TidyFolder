from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import fixed_now, make_entry, make_file, make_options
from tidyfolder.core import safety as safety_module
from tidyfolder.core.models import DateSource, FileEntry, Rule
from tidyfolder.core.planner import build_plan
from tidyfolder.core.rules import RuleError, render_template, validate_dest_folder, validate_rule
from tidyfolder.core.scanner import ScanOptions, scan
from tidyfolder.core.settings import Settings, import_rules, load_settings, save_settings


def test_scan_file_root_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("x", encoding="utf-8")
    skipped: list = []
    assert list(scan(path, skipped=skipped)) == []
    assert skipped and "could not be read" in skipped[0].reason


def test_exclude_dirs_only_applies_at_the_root(tmp_path: Path, make_file) -> None:
    make_file("sub/Images/photo.jpg")
    names = [entry.name for entry in scan(tmp_path, ScanOptions(include_subfolders=True, exclude_dirs=frozenset({"images"})))]
    assert names == ["photo.jpg"]


def test_scan_progress_on_empty_folder(tmp_path: Path) -> None:
    seen: list[int] = []
    list(scan(tmp_path, on_progress=seen.append))
    assert seen == [0]


def test_validate_rule_edge_cases() -> None:
    assert validate_rule(Rule(id="x", name="X", extensions=frozenset({".x"}), min_size=-1))
    assert validate_rule(Rule(id="x", name="X", extensions=frozenset({".x"}), older_than_days=-1))
    assert validate_rule(Rule(id="x", name="X", extensions=frozenset({".x"}), newer_than_days=-1))
    assert validate_rule(Rule(id="x", name="X", extensions=frozenset({".x"}), dest="/absolute"))


def test_validate_dest_folder_raises() -> None:
    validate_dest_folder(Path("ok/place"))
    with pytest.raises(RuleError):
        validate_dest_folder(Path(".."))


def test_unknown_token_becomes_a_folder_name() -> None:
    stamp = int(datetime(2020, 1, 1).timestamp() * 1e9)
    entry = FileEntry(Path("C:/a.txt"), "a.txt", ".txt", 1, stamp, None, False)
    assert render_template("{unknown}", entry, "Docs", DateSource.MODIFIED) == ["{unknown}"]


def test_category_folder_clash_escalates(tmp_path: Path, make_file) -> None:
    (tmp_path / "Images").write_text("file", encoding="utf-8")
    (tmp_path / "Images (folder)").write_text("file", encoding="utf-8")
    photo = make_file("photo.jpg")
    plan = build_plan([make_entry(photo)], tmp_path, make_options(), now=fixed_now())
    assert plan.items[0].dest == tmp_path / "Images (2)" / "photo.jpg"


def test_dropbox_folder_warns(tmp_path: Path) -> None:
    cloud = tmp_path / "Dropbox" / "Work"
    cloud.mkdir(parents=True)
    report = safety_module.check_folder(cloud)
    assert report.level is safety_module.SafetyLevel.WARN
    assert any("Dropbox" in warning for warning in report.warnings)


def test_network_drive_warns(tmp_path: Path, monkeypatch) -> None:
    fake_ctypes = SimpleNamespace(
        windll=SimpleNamespace(kernel32=SimpleNamespace(GetDriveTypeW=lambda _root: 4))
    )
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
    monkeypatch.setattr(safety_module, "IS_WINDOWS", True)
    report = safety_module.check_folder(tmp_path)
    assert any("network drive" in warning for warning in report.warnings)


def test_non_dict_json_uses_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_settings(path).language == "system"


def test_save_creates_parent_folders(tmp_path: Path) -> None:
    path = tmp_path / "deep" / "nested" / "settings.json"
    save_settings(path, Settings(theme="dark"))
    assert load_settings(path).theme == "dark"


def test_import_mixed_rules_reports_errors() -> None:
    payload = json.dumps(
        [
            {"id": "ok", "name": "Images", "extensions": [".jpg"], "dest": "Images"},
            {"id": "bad", "name": "Bad", "extensions": ["jpg"], "dest": "Images"},
        ]
    )
    with pytest.raises(ValueError):
        import_rules(payload)
