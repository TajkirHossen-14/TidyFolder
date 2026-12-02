from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.conftest import make_entry, make_file
from tidyfolder.core.models import DateSource, FileEntry, OrganizeMode, Rule
from tidyfolder.core.rules import (
    RuleError,
    choose_rule,
    destination_parts,
    extension_label,
    render_template,
    rule_matches,
    validate_rule,
    validate_template,
)


def entry(name: str, *, size: int = 10, mtime: datetime | None = None) -> FileEntry:
    stamp = int((mtime or datetime(2020, 1, 1)).timestamp() * 1e9)
    return FileEntry(Path("C:/files") / name, name, Path(name).suffix.lower(), size, stamp, None, False)


def test_rule_matches_extensions_case_insensitively() -> None:
    rule = Rule(id="img", name="Images", extensions=frozenset({".jpg", ".png"}))
    assert rule_matches(rule, entry("PHOTO.JPG"))
    assert not rule_matches(rule, entry("photo.gif"))


def test_disabled_rule_never_matches() -> None:
    rule = Rule(id="img", name="Images", enabled=False, extensions=frozenset({".jpg"}))
    assert not rule_matches(rule, entry("a.jpg"))


def test_glob_and_size_conditions() -> None:
    rule = Rule(id="big", name="Big invoices", name_glob="invoice*", min_size=100)
    assert rule_matches(rule, entry("invoice-2020.pdf", size=500))
    assert not rule_matches(rule, entry("invoice-2020.pdf", size=50))
    assert not rule_matches(rule, entry("report.pdf", size=500))


def test_age_conditions() -> None:
    now = datetime(2026, 1, 1)
    old = Rule(id="old", name="Old", older_than_days=30)
    fresh = Rule(id="fresh", name="Fresh", newer_than_days=2)
    ancient = entry("a.txt", mtime=now - timedelta(days=45))
    recent = entry("b.txt", mtime=now - timedelta(hours=2))
    assert rule_matches(old, ancient, now)
    assert not rule_matches(old, recent, now)
    assert rule_matches(fresh, recent, now)
    assert not rule_matches(fresh, ancient, now)


def test_choose_rule_first_match_wins() -> None:
    rules = [
        Rule(id="one", name="First", extensions=frozenset({".jpg"})),
        Rule(id="two", name="Second", extensions=frozenset({".jpg"})),
    ]
    chosen = choose_rule(entry("a.jpg"), rules)
    assert chosen is not None and chosen.name == "First"


def test_destination_by_type_uses_template_tokens() -> None:
    rule = Rule(id="img", name="Images", dest="Pictures/{year}")
    parts = destination_parts(rule, entry("a.jpg", mtime=datetime(2021, 3, 4)), OrganizeMode.BY_TYPE, DateSource.MODIFIED)
    assert parts == ("Pictures", "2021")


def test_destination_by_date() -> None:
    rule = Rule(id="img", name="Images", dest="Images")
    parts = destination_parts(rule, entry("a.jpg", mtime=datetime(2021, 3, 4)), OrganizeMode.BY_DATE, DateSource.MODIFIED)
    assert parts == ("2021", "03")


def test_destination_type_then_date() -> None:
    rule = Rule(id="img", name="Images", dest="{category}")
    parts = destination_parts(
        rule, entry("a.jpg", mtime=datetime(2021, 3, 4)), OrganizeMode.BY_TYPE_THEN_DATE, DateSource.MODIFIED
    )
    assert parts == ("Images", "2021", "03")


def test_destination_by_extension() -> None:
    rule = Rule(id="img", name="Images", dest="Images")
    parts = destination_parts(rule, entry("a.tar.gz"), OrganizeMode.BY_EXTENSION, DateSource.MODIFIED)
    assert parts == ("TAR.GZ",)
    assert extension_label("README") == "No Extension"
    no_ext = destination_parts(rule, entry("README"), OrganizeMode.BY_EXTENSION, DateSource.MODIFIED)
    assert no_ext == ("No Extension",)


def test_birth_time_falls_back_to_modified() -> None:
    rule = Rule(id="x", name="X", dest="{year}")
    created = entry("a.txt", mtime=datetime(2019, 5, 1))
    parts = destination_parts(rule, created, OrganizeMode.BY_TYPE, DateSource.CREATED)
    assert parts == ("2019",)


def test_render_template_rejects_escaping() -> None:
    with pytest.raises(RuleError):
        render_template("..", entry("a.txt"), "X", DateSource.MODIFIED)
    with pytest.raises(RuleError):
        render_template("   ", entry("a.txt"), "X", DateSource.MODIFIED)


def test_validate_template() -> None:
    assert validate_template("Images") == []
    assert validate_template("{year}/{month}") == []
    assert validate_template("C:/Windows")
    assert validate_template("/etc")
    assert validate_template("../outside")
    assert validate_template("CON")
    assert validate_template("")


def test_validate_rule() -> None:
    good = Rule(id="a", name="Images", extensions=frozenset({".jpg"}), dest="Images")
    assert validate_rule(good) == []
    bad_ext = Rule(id="a", name="Images", extensions=frozenset({"jpg"}), dest="Images")
    assert validate_rule(bad_ext)
    bad_sizes = Rule(id="a", name="Images", min_size=10, max_size=5, dest="Images")
    assert validate_rule(bad_sizes)
    no_name = Rule(id="a", name="  ", dest="Images")
    assert validate_rule(no_name)
    weird_ext = Rule(id="a", name="A", extensions=frozenset({".j?g"}), dest="Images")
    assert validate_rule(weird_ext)


def test_sanitizes_rendered_segments() -> None:
    rule = Rule(id="a", name="Images", dest="My:Folder")
    parts = destination_parts(rule, entry("a.jpg"), OrganizeMode.BY_TYPE, DateSource.MODIFIED)
    assert parts == ("MyFolder",)


def test_entry_without_extension_can_still_match_glob(tmp_path: Path, make_file) -> None:
    path = make_file("Makefile", data=b"x")
    rule = Rule(id="m", name="Build", name_glob="make*", dest="Build")
    assert rule_matches(rule, make_entry(path))
