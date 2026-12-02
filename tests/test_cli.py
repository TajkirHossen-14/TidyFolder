from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import make_file
from tidyfolder.cli import EXIT_OK, EXIT_USAGE, human_size, main
from tidyfolder.constants import DATA_DIR_ENV


def test_version_flag(capsys) -> None:
    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    assert "TidyFolder" in capsys.readouterr().out


def test_dry_run_json_changes_nothing(tmp_path: Path, make_file, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    work = tmp_path / "work"
    work.mkdir()
    make_file("report.pdf", folder=work)
    make_file("photo.jpg", folder=work)
    code = main(["organize", str(work), "--dry-run", "--json"])
    assert code == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["planned"] == 2
    assert {item["category"] for item in payload["items"]} == {"PDFs", "Images"}
    assert (work / "report.pdf").exists()
    assert not (work / "PDFs").exists()


def test_dry_run_human_output(tmp_path: Path, make_file, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    work = tmp_path / "work"
    work.mkdir()
    make_file("report.pdf", folder=work)
    assert main(["organize", str(work), "--dry-run"]) == EXIT_OK
    output = capsys.readouterr().out
    assert "report.pdf" in output and "PDFs" in output


def test_organize_then_history_then_undo(tmp_path: Path, make_file, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    work = tmp_path / "work"
    work.mkdir()
    source = make_file("report.pdf", data=b"payload", folder=work)
    code = main(["organize", str(work), "--yes", "--json"])
    assert code == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert payload["moved"] == 1
    assert (work / "PDFs" / "report.pdf").read_bytes() == b"payload"

    capsys.readouterr()
    assert main(["history", "--json"]) == EXIT_OK
    history = json.loads(capsys.readouterr().out)
    assert history and history[0]["moved"] == 1

    assert main(["undo", payload["run_id"], "--json"]) == EXIT_OK
    undo_payload = json.loads(capsys.readouterr().out)
    assert undo_payload["restored"] == 1
    assert source.read_bytes() == b"payload"


def test_undo_without_runs_is_usage_error(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    assert main(["undo", "--json"]) == EXIT_USAGE
    assert "No run to undo" in capsys.readouterr().err


def test_missing_folder_is_usage_error(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    assert main(["organize", str(tmp_path / "missing"), "--dry-run"]) == EXIT_USAGE
    assert "not a folder" in capsys.readouterr().err


def test_home_folder_is_blocked(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    assert main(["organize", str(Path.home()), "--dry-run"]) == EXIT_USAGE
    assert capsys.readouterr().err


def test_rules_reset_export_import(tmp_path: Path, make_file, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    assert main(["rules", "--reset"]) == EXIT_OK
    export = tmp_path / "rules.json"
    assert main(["rules", "--export", str(export)]) == EXIT_OK
    assert export.exists()
    assert main(["rules", "--import", str(export)]) == EXIT_OK
    assert "Imported" in capsys.readouterr().out


def test_import_bad_rules_file(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert main(["rules", "--import", str(bad)]) == EXIT_USAGE
    assert "Cannot import" in capsys.readouterr().err


def test_human_size() -> None:
    assert human_size(0) == "0 B"
    assert human_size(1024) == "1.0 KB"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"
