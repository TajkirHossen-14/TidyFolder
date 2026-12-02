from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tidyfolder.core.safety import SafetyLevel, check_folder, is_unc_path


def test_normal_temp_folder_is_ok(tmp_path: Path, make_file) -> None:
    make_file("a.txt")
    report = check_folder(tmp_path)
    assert report.level is SafetyLevel.OK
    assert not report.blocked
    assert not report.needs_acknowledgement


def test_nonexistent_folder_is_blocked(tmp_path: Path) -> None:
    report = check_folder(tmp_path / "missing")
    assert report.level is SafetyLevel.BLOCK
    assert report.reasons


def test_a_file_is_not_a_folder(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("x", encoding="utf-8")
    report = check_folder(path)
    assert report.blocked


def test_drive_root_is_blocked() -> None:
    root = Path(Path.cwd().drive + os.sep)
    report = check_folder(root, count_files=False)
    assert report.blocked


@pytest.mark.skipif(sys.platform != "win32", reason="Windows system folders")
def test_windows_system_root_is_blocked() -> None:
    system_root = os.environ.get("SYSTEMROOT")
    if not system_root or not Path(system_root).is_dir():
        pytest.skip("No SYSTEMROOT available")
    report = check_folder(Path(system_root), count_files=False)
    assert report.blocked


def test_home_folder_is_blocked() -> None:
    report = check_folder(Path.home(), count_files=False)
    assert report.blocked


def test_app_data_folder_is_blocked(tmp_path: Path) -> None:
    data = tmp_path / "appdata"
    data.mkdir()
    report = check_folder(data, data_dir=data, count_files=False)
    assert report.blocked
    nested = data / "deep" / "folder"
    nested.mkdir(parents=True)
    assert check_folder(nested, data_dir=data, count_files=False).blocked


def test_python_install_folder_is_blocked() -> None:
    install = Path(sys.executable).resolve().parent
    report = check_folder(install, count_files=False)
    assert report.blocked


def test_project_folder_only_warns(tmp_path: Path, make_file) -> None:
    (tmp_path / ".git").mkdir()
    make_file("code.py")
    report = check_folder(tmp_path)
    assert report.level is SafetyLevel.WARN
    assert any("project" in warning.casefold() for warning in report.warnings)


def test_cloud_folder_warns(tmp_path: Path) -> None:
    cloud = tmp_path / "OneDrive" / "Documents"
    cloud.mkdir(parents=True)
    report = check_folder(cloud)
    assert report.level is SafetyLevel.WARN
    assert any("sync" in warning.casefold() or "cloud" in warning.casefold() for warning in report.warnings)


def test_large_folder_warns(tmp_path: Path, make_file) -> None:
    for index in range(5):
        make_file(f"f{index}.txt")
    report = check_folder(tmp_path, max_files=2)
    assert report.level is SafetyLevel.WARN
    assert any("more than 2" in warning for warning in report.warnings)


def test_network_path_detection() -> None:
    assert is_unc_path(r"\\server\share\folder")
    assert not is_unc_path(r"C:\Users")
