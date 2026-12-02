from __future__ import annotations

from tidyfolder.core.categories import default_rules
from tidyfolder.core.models import FileEntry
from tidyfolder.core.rules import choose_rule, matched_extension


def entry(name: str) -> FileEntry:
    from pathlib import Path

    return FileEntry(Path("C:/tmp") / name, name, "", 10, 0, None, False)


def category_for(name: str) -> str | None:
    rule = choose_rule(entry(name), default_rules())
    return rule.name if rule else None


def test_default_category_lookup() -> None:
    assert category_for("photo.JPG") == "Images"
    assert category_for("movie.mkv") == "Videos"
    assert category_for("report.pdf") == "PDFs"
    assert category_for("archive.tar.gz") == "Archives"
    assert category_for("setup.exe") == "Installers & Apps"
    assert category_for("notes.unknown") is None


def test_typescript_is_not_video() -> None:
    assert category_for("app.ts") == "Code & Data"
    assert category_for("clip.ts") == "Code & Data"


def test_longest_suffix_wins() -> None:
    extensions = frozenset({".gz", ".tar.gz"})
    assert matched_extension("backup.tar.gz", extensions) == ".tar.gz"
    assert matched_extension("plain.gz", extensions) == ".gz"


def test_every_rule_has_unique_id_and_destination() -> None:
    rules = default_rules()
    assert len({rule.id for rule in rules}) == len(rules)
    assert len({rule.dest for rule in rules}) == len(rules)
    assert all(rule.extensions for rule in rules)


def test_no_extension_goes_to_fallback() -> None:
    assert category_for("Makefile") is None
