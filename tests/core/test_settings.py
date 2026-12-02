from __future__ import annotations

import json
from pathlib import Path

import pytest

from tidyfolder.core.categories import default_rules
from tidyfolder.core.models import ConflictPolicy, DateSource, OrganizeMode, Rule, WatchFolder
from tidyfolder.core.settings import (
    Settings,
    export_rules,
    import_rules,
    load_settings,
    migrate,
    save_settings,
)


def test_defaults_are_sane() -> None:
    settings = Settings()
    assert settings.mode is OrganizeMode.BY_TYPE
    assert settings.conflict_policy is ConflictPolicy.RENAME
    assert settings.language in {"system", "en", "bn"}
    assert settings.rules
    assert settings.plan_options().fallback_folder == "Others"


def test_save_and_load_round_trip(tmp_path: Path) -> None:
    settings = Settings(
        language="bn",
        theme="dark",
        mode=OrganizeMode.BY_DATE,
        conflict_policy=ConflictPolicy.SKIP,
        include_subfolders=True,
        max_depth=7,
        date_source=DateSource.CREATED,
        ignore_patterns=["*.tmp"],
        rules=[Rule(id="a", name="Images", extensions=frozenset({".jpg"}), dest="Images")],
        recent_folders=["C:/one", "C:/two", "C:/one"],
        watch_folders=[WatchFolder(Path("C:/watch"), OrganizeMode.BY_TYPE)],
        window_geometry="abc",
    )
    path = tmp_path / "settings.json"
    save_settings(path, settings)
    loaded = load_settings(path)
    assert loaded.language == "bn"
    assert loaded.mode is OrganizeMode.BY_DATE
    assert loaded.conflict_policy is ConflictPolicy.SKIP
    assert loaded.include_subfolders
    assert loaded.max_depth == 7
    assert loaded.date_source is DateSource.CREATED
    assert loaded.ignore_patterns == ["*.tmp"]
    assert loaded.rules[0].extensions == frozenset({".jpg"})
    assert loaded.recent_folders == ["C:/one", "C:/two"]
    assert loaded.watch_folders[0].path == Path("C:/watch")
    assert loaded.window_geometry == "abc"


def test_load_missing_file_uses_defaults(tmp_path: Path) -> None:
    assert load_settings(tmp_path / "none.json").language == "system"


def test_corrupt_file_is_backed_up_and_replaced(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{definitely not json", encoding="utf-8")
    settings = load_settings(path)
    assert settings.language == "system"
    backups = list(tmp_path.glob("settings.corrupt-*.json"))
    assert backups and backups[0].read_text(encoding="utf-8") == "{definitely not json"


def test_invalid_values_are_coerced(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "mode": "nonsense",
                "conflict_policy": 42,
                "max_depth": -4,
                "min_age_seconds": 99999,
                "theme": "neon",
                "language": "fr",
                "ignore_patterns": ["ok", " "],
                "rules": [{"id": "bad"}],
                "recent_folders": "nope",
                "watch_folders": [{"path": "C:/x", "mode": "bad"}, "bad"],
            }
        ),
        encoding="utf-8",
    )
    loaded = load_settings(path)
    assert loaded.mode is OrganizeMode.BY_TYPE
    assert loaded.conflict_policy is ConflictPolicy.RENAME
    assert loaded.max_depth == 1
    assert loaded.min_age_seconds == 3600
    assert loaded.theme == "system"
    assert loaded.language == "system"
    assert loaded.ignore_patterns == ["ok"]
    assert loaded.rules == []
    assert loaded.recent_folders == []
    assert len(loaded.watch_folders) == 1


def test_migrate_old_schema() -> None:
    assert migrate({"schema_version": 0})["schema_version"] == 1
    assert migrate({"schema_version": 1})["schema_version"] == 1
    assert migrate({}) == {}
    assert migrate(None) == {}  # type: ignore[arg-type]


def test_export_and_import_rules() -> None:
    rules = default_rules()[:3]
    payload = export_rules(rules)
    restored = import_rules(payload)
    assert [rule.id for rule in restored] == [rule.id for rule in rules]
    assert restored[0].extensions == rules[0].extensions


def test_import_accepts_a_bare_list() -> None:
    payload = json.dumps([{"id": "a", "name": "Images", "extensions": [".jpg"], "dest": "Images"}])
    rules = import_rules(payload)
    assert len(rules) == 1 and rules[0].name == "Images"


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        json.dumps({"rules": "nope"}),
        json.dumps([]),
        json.dumps([{"id": "", "name": ""}]),
    ],
)
def test_import_bad_payloads(payload: str) -> None:
    with pytest.raises(ValueError):
        import_rules(payload)


def test_plan_options_snapshot() -> None:
    settings = Settings(include_subfolders=True, max_depth=9, min_age_seconds=0)
    options = settings.plan_options()
    assert options.include_subfolders
    assert options.max_depth == 9
    assert options.rules == tuple(settings.rules)
    assert options.min_age_seconds == 0
