"""Rule matching, destination templates and template validation."""

from __future__ import annotations

import fnmatch
import re
from datetime import datetime, timedelta
from pathlib import Path

from tidyfolder.core.models import DateSource, FileEntry, OrganizeMode, Rule
from tidyfolder.core.naming import sanitize_segment, split_filename

DEST_TOKENS = ("{year}", "{month}", "{ext}", "{category}")
_TOKEN_RE = re.compile(r"\{(year|month|ext|category)\}")
_ABSOLUTE_RE = re.compile(r"^(?:[A-Za-z]:[/\\]|[/\\]|~)")


class RuleError(ValueError):
    """A rule (or one of its fields) cannot produce a safe destination."""


def matched_extension(name: str, extensions: frozenset[str]) -> str | None:
    """Return the longest configured suffix matching ``name`` (case-insensitive)."""
    lowered = name.casefold()
    best: str | None = None
    for ext in extensions:
        candidate = ext.casefold()
        if lowered.endswith(candidate) and (best is None or len(candidate) > len(best)):
            best = candidate
    return best


def extension_label(name: str) -> str:
    """Human folder label for ``BY_EXTENSION`` mode."""
    _stem, suffix = split_filename(name)
    if not suffix:
        return "No Extension"
    return suffix.lstrip(".").upper()


def date_for(entry: FileEntry, source: DateSource) -> datetime:
    """Use the requested timestamp, falling back to mtime when birth time is absent."""
    if source is DateSource.CREATED and entry.birth_ns is not None:
        return datetime.fromtimestamp(entry.birth_ns / 1e9)
    return datetime.fromtimestamp(entry.mtime_ns / 1e9)


def rule_matches(rule: Rule, entry: FileEntry, now: datetime | None = None) -> bool:
    """True when every non-empty condition on ``rule`` matches ``entry``."""
    if not rule.enabled:
        return False
    if rule.extensions and matched_extension(entry.name, rule.extensions) is None:
        return False
    if rule.name_glob and not fnmatch.fnmatchcase(entry.name.casefold(), rule.name_glob.casefold()):
        return False
    if rule.min_size is not None and entry.size < rule.min_size:
        return False
    if rule.max_size is not None and entry.size > rule.max_size:
        return False
    if rule.older_than_days is not None or rule.newer_than_days is not None:
        reference = now or datetime.now()
        modified = datetime.fromtimestamp(entry.mtime_ns / 1e9)
        if rule.older_than_days is not None and modified > reference - timedelta(days=rule.older_than_days):
            return False
        if rule.newer_than_days is not None and modified < reference - timedelta(days=rule.newer_than_days):
            return False
    return True


def choose_rule(entry: FileEntry, rules: tuple[Rule, ...] | list[Rule], now: datetime | None = None) -> Rule | None:
    """First enabled matching rule wins."""
    for rule in rules:
        if rule_matches(rule, entry, now):
            return rule
    return None


def validate_template(template: str) -> list[str]:
    """Return a list of human readable problems; empty means valid."""
    errors: list[str] = []
    text = template.strip()
    if not text:
        return ["Destination folder is required."]
    if _ABSOLUTE_RE.match(text):
        errors.append("Destination must be relative to the chosen folder, not an absolute path.")
        return errors
    normalized = text.replace("\\", "/")
    raw_parts = [part for part in normalized.split("/") if part not in {"", "."}]
    if not raw_parts:
        return ["Destination folder is required."]
    if any(part == ".." for part in raw_parts):
        errors.append("Destination cannot contain two dots as a folder.")
        return errors
    for part in raw_parts:
        probe = _TOKEN_RE.sub("x", part)
        try:
            sanitize_segment(probe)
        except ValueError as exc:
            errors.append(str(exc))
    return errors


def validate_rule(rule: Rule) -> list[str]:
    """Validate every field that can make the rule unusable."""
    errors: list[str] = []
    if not rule.name.strip():
        errors.append("Rule name is required.")
    if not rule.extensions and not rule.name_glob:
        errors.append("Add at least one extension or a file name pattern.")
    errors.extend(validate_template(rule.dest))
    for ext in sorted(rule.extensions):
        if not ext.startswith(".") or len(ext) < 2:
            errors.append(f"Extension {ext!r} must start with a dot.")
        elif ext != ext.strip() or any(ch in ext for ch in "<>:/|?*"):
            errors.append(f"Extension {ext!r} contains invalid characters.")
    if rule.min_size is not None and rule.min_size < 0:
        errors.append("Minimum size cannot be negative.")
    if rule.max_size is not None and rule.max_size < 0:
        errors.append("Maximum size cannot be negative.")
    if rule.min_size is not None and rule.max_size is not None and rule.min_size > rule.max_size:
        errors.append("Minimum size cannot be larger than maximum size.")
    if rule.older_than_days is not None and rule.older_than_days < 0:
        errors.append("Age cannot be negative.")
    if rule.newer_than_days is not None and rule.newer_than_days < 0:
        errors.append("Age cannot be negative.")
    return errors


def render_template(template: str, entry: FileEntry, category: str, date_source: DateSource) -> list[str]:
    """Render a folder template to safe path segments."""
    when = date_for(entry, date_source)
    ext = extension_label(entry.name)
    values = {
        "{year}": f"{when.year:04d}",
        "{month}": f"{when.month:02d}",
        "{ext}": "" if ext == "No Extension" else ext,
        "{category}": category,
    }
    segments: list[str] = []
    for raw in template.replace("\\", "/").split("/"):
        if raw in {"", "."}:
            continue
        if raw == "..":
            raise RuleError("Destination cannot contain two dots as a folder.")
        rendered = raw
        for token, value in values.items():
            rendered = rendered.replace(token, value)
        if not rendered.strip():
            continue
        segments.append(sanitize_segment(rendered))
    if not segments:
        raise RuleError("Destination folder is empty after rendering.")
    return segments


def destination_parts(
    rule: Rule,
    entry: FileEntry,
    mode: OrganizeMode,
    date_source: DateSource,
    fallback: str = "Others",
) -> tuple[str, ...]:
    """Compute the destination folder segments (relative to the root)."""
    when = date_for(entry, date_source)
    year = f"{when.year:04d}"
    month = f"{when.month:02d}"
    if mode is OrganizeMode.BY_DATE:
        return (year, month)
    if mode is OrganizeMode.BY_EXTENSION:
        return (extension_label(entry.name),)
    base = render_template(rule.dest or fallback, entry, rule.name or fallback, date_source)
    if mode is OrganizeMode.BY_TYPE_THEN_DATE:
        return (*base, year, month)
    return tuple(base)


def apply_dest_override(rule: Rule, parts: tuple[str, ...]) -> Rule:
    """Return a rule copy whose ``dest`` is the joined rendered folder (UI row override)."""
    return rule.with_dest("/".join(parts))


def template_help() -> str:
    return (
        "Rules are checked from top to bottom and the first match wins. "
        "Use {year}, {month}, {ext} or {category} inside a destination folder."
    )


def validate_dest_folder(path: Path) -> None:
    """Ensure a static destination folder name is safe (used by tests/UI)."""
    errors = validate_template(path.as_posix())
    if errors:
        raise RuleError(" ".join(errors))
