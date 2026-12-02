"""Translation completeness and formatting checks."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tidyfolder.ui import i18n

SRC = Path(__file__).resolve().parents[1] / "src" / "tidyfolder"
CALL = re.compile(r'tr\(\s*"([^"]+)"')


def test_languages_share_the_same_keys() -> None:
    assert set(i18n.EN) == set(i18n.BN)
    assert i18n.EN


INTENTIONALLY_BLANK = {"organize.col_select"}  # checkbox column has no header text


def test_no_translation_is_empty() -> None:
    for key, text in i18n.EN.items():
        if key in INTENTIONALLY_BLANK:
            assert text == ""
            continue
        assert text.strip(), key
        assert i18n.BN[key].strip(), key


def test_bangla_is_really_bangla() -> None:
    bangla = [key for key, text in i18n.BN.items() if any("\u0980" <= char <= "\u09ff" for char in text)]
    assert len(bangla) >= len(i18n.BN) * 0.9


def test_placeholders_match_between_languages() -> None:
    pattern = re.compile(r"\{(\w+)\}")
    for key, text in i18n.EN.items():
        assert sorted(pattern.findall(text)) == sorted(pattern.findall(i18n.BN[key])), key


def test_every_key_used_in_the_ui_exists() -> None:
    missing: set[str] = set()
    for path in SRC.rglob("*.py"):
        for match in CALL.finditer(path.read_text(encoding="utf-8")):
            key = match.group(1)
            if key not in i18n.EN:
                missing.add(f"{path.name}: {key}")
    assert not missing, sorted(missing)


def test_every_mode_has_a_translation() -> None:
    for mode in ("by_type", "by_date", "by_type_then_date", "by_extension"):
        assert f"mode.{mode}" in i18n.EN
        assert f"mode.{mode}" in i18n.BN


@pytest.fixture
def restore_language():
    previous = i18n.current_language()
    yield
    i18n.set_language(previous)


def test_switch_language(restore_language) -> None:
    i18n.set_language("bn")
    assert i18n.tr("nav.organize") == i18n.BN["nav.organize"]
    i18n.set_language("en")
    assert i18n.tr("nav.organize") == i18n.EN["nav.organize"]


def test_unknown_language_falls_back_to_english(restore_language) -> None:
    assert i18n.set_language("xx") == "en"
    assert i18n.tr("nav.history") == i18n.EN["nav.history"]


def test_missing_key_returns_the_key(restore_language) -> None:
    i18n.set_language("en")
    assert i18n.tr("does.not.exist") == "does.not.exist"


def test_placeholders_are_filled(restore_language) -> None:
    i18n.set_language("en")
    assert "4" in i18n.tr("status.watching", count=4)
    assert i18n.tr("status.watching", wrong=4) == i18n.EN["status.watching"]


def test_reason_translation(restore_language) -> None:
    i18n.set_language("bn")
    assert i18n.translate_reason("Hidden file skipped") == i18n._REASONS["Hidden file skipped"]
    assert i18n.translate_reason("Folder could not be read: x").startswith(i18n._PREFIXES["Folder could not be read: "])
    assert i18n.translate_reason("Something new") == "Something new"
    assert i18n.translate_reason("") == ""
    i18n.set_language("en")
    assert i18n.translate_reason("Hidden file skipped") == "Hidden file skipped"


def test_status_translation(restore_language) -> None:
    i18n.set_language("en")
    assert i18n.translate_status("completed") == i18n.EN["history.status_completed"]
    assert i18n.translate_status("unknown") == i18n.EN["common.status"]


def test_language_for_system() -> None:
    assert i18n.language_for_system(True) == "bn"
    assert i18n.language_for_system(False) == "en"
