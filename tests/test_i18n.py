"""English UI string completeness and formatting checks."""

from __future__ import annotations

import re
from pathlib import Path

from tidyfolder.ui import i18n

SRC = Path(__file__).resolve().parents[1] / "src" / "tidyfolder"
CALL = re.compile(r'tr\(\s*"([^"]+)"')

INTENTIONALLY_BLANK = {"organize.col_select"}  # checkbox column has no header text


def test_strings_are_not_empty() -> None:
    assert i18n.EN
    for key, text in i18n.EN.items():
        if key in INTENTIONALLY_BLANK:
            assert text == ""
            continue
        assert text.strip(), key


def test_no_bengali_text_remains() -> None:
    for key, text in i18n.EN.items():
        assert not any("\u0980" <= char <= "\u09ff" for char in text), key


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


def test_missing_key_returns_the_key() -> None:
    assert i18n.tr("does.not.exist") == "does.not.exist"


def test_placeholders_are_filled() -> None:
    assert "4" in i18n.tr("status.watching", count=4)
    assert i18n.tr("status.watching", wrong=4) == i18n.EN["status.watching"]


def test_reason_translation_is_identity() -> None:
    assert i18n.translate_reason("Hidden file skipped") == "Hidden file skipped"
    assert i18n.translate_reason("Folder could not be read: x") == "Folder could not be read: x"
    assert i18n.translate_reason("") == ""


def test_status_translation() -> None:
    assert i18n.translate_status("completed") == i18n.EN["history.status_completed"]
    assert i18n.translate_status("undo_failed") == i18n.EN["history.status_undo_failed"]
    assert i18n.translate_status("undo_cancelled") == i18n.EN["history.status_undo_cancelled"]
    assert i18n.translate_status("unknown") == i18n.EN["common.status"]
