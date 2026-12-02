"""Settings: defaults, validation, atomic save, migration and rule import/export."""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tidyfolder.constants import (
    DEFAULT_CONFIRM_THRESHOLD,
    DEFAULT_HISTORY_DAYS,
    DEFAULT_HISTORY_RUNS,
    DEFAULT_IGNORE_PATTERNS,
    DEFAULT_MAX_DEPTH,
    DEFAULT_MIN_AGE_SECONDS,
    DEFAULT_WATCH_SETTLE_SECONDS,
)
from tidyfolder.core.categories import FALLBACK_FOLDER, default_rules
from tidyfolder.core.models import (
    ConflictPolicy,
    DateSource,
    OrganizeMode,
    PlanOptions,
    Rule,
    WatchFolder,
)
from tidyfolder.core.rules import validate_rule

LOGGER = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def _coerce_bool(value: Any, default: bool) -> bool:
    return value if isinstance(value, bool) else default


def _coerce_int(value: Any, default: int, minimum: int = 0, maximum: int = 10**9) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return max(minimum, min(maximum, value))


def _coerce_choice(value: Any, default: str, allowed: set[str]) -> str:
    return value if isinstance(value, str) and value in allowed else default


def _rule_to_dict(rule: Rule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "name": rule.name,
        "enabled": rule.enabled,
        "extensions": sorted(rule.extensions),
        "name_glob": rule.name_glob,
        "min_size": rule.min_size,
        "max_size": rule.max_size,
        "older_than_days": rule.older_than_days,
        "newer_than_days": rule.newer_than_days,
        "dest": rule.dest,
    }


def _rule_from_dict(data: dict[str, Any]) -> Rule | None:
    extensions = data.get("extensions")
    if not isinstance(extensions, list) or not all(isinstance(ext, str) for ext in extensions):
        extensions = []
    rule = Rule(
        id=str(data.get("id") or "rule"),
        name=str(data.get("name") or "Untitled"),
        enabled=_coerce_bool(data.get("enabled"), True),
        extensions=frozenset(ext.lower() for ext in extensions),
        name_glob=data.get("name_glob") or None,
        min_size=data.get("min_size") if isinstance(data.get("min_size"), int) else None,
        max_size=data.get("max_size") if isinstance(data.get("max_size"), int) else None,
        older_than_days=data.get("older_than_days") if isinstance(data.get("older_than_days"), int) else None,
        newer_than_days=data.get("newer_than_days") if isinstance(data.get("newer_than_days"), int) else None,
        dest=str(data.get("dest") or "Others"),
    )
    if validate_rule(rule):
        LOGGER.warning("Ignoring invalid rule %r: %s", rule.name, "; ".join(validate_rule(rule)))
        return None
    return rule


@dataclass(slots=True)
class Settings:
    """Every persisted user preference, with safe defaults."""

    schema_version: int = SCHEMA_VERSION
    language: str = "system"
    theme: str = "system"
    mode: OrganizeMode = OrganizeMode.BY_TYPE
    conflict_policy: ConflictPolicy = ConflictPolicy.RENAME
    include_subfolders: bool = False
    max_depth: int = DEFAULT_MAX_DEPTH
    date_source: DateSource = DateSource.MODIFIED
    skip_hidden: bool = True
    skip_shortcuts: bool = True
    min_age_seconds: int = DEFAULT_MIN_AGE_SECONDS
    ignore_patterns: list[str] = field(default_factory=lambda: list(DEFAULT_IGNORE_PATTERNS))
    rules: list[Rule] = field(default_factory=default_rules)
    recent_folders: list[str] = field(default_factory=list)
    watch_folders: list[WatchFolder] = field(default_factory=list)
    watch_settle_seconds: int = DEFAULT_WATCH_SETTLE_SECONDS
    close_to_tray: bool = False
    start_with_system: bool = False
    confirm_before_run: bool = True
    confirm_threshold: int = DEFAULT_CONFIRM_THRESHOLD
    history_retention_runs: int = DEFAULT_HISTORY_RUNS
    history_retention_days: int = DEFAULT_HISTORY_DAYS
    window_geometry: str = ""
    fallback_folder: str = FALLBACK_FOLDER

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "language": self.language,
            "theme": self.theme,
            "mode": self.mode.value,
            "conflict_policy": self.conflict_policy.value,
            "include_subfolders": self.include_subfolders,
            "max_depth": self.max_depth,
            "date_source": self.date_source.value,
            "skip_hidden": self.skip_hidden,
            "skip_shortcuts": self.skip_shortcuts,
            "min_age_seconds": self.min_age_seconds,
            "ignore_patterns": list(self.ignore_patterns),
            "rules": [_rule_to_dict(rule) for rule in self.rules],
            "recent_folders": list(self.recent_folders[:10]),
            "watch_folders": [
                {
                    "path": str(folder.path),
                    "mode": folder.mode.value,
                    "enabled": folder.enabled,
                    "recursive": folder.recursive,
                }
                for folder in self.watch_folders
            ],
            "watch_settle_seconds": self.watch_settle_seconds,
            "close_to_tray": self.close_to_tray,
            "start_with_system": self.start_with_system,
            "confirm_before_run": self.confirm_before_run,
            "confirm_threshold": self.confirm_threshold,
            "history_retention_runs": self.history_retention_runs,
            "history_retention_days": self.history_retention_days,
            "window_geometry": self.window_geometry,
            "fallback_folder": self.fallback_folder,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Settings:
        settings = cls()
        if not isinstance(data, dict):
            return settings
        settings.schema_version = _coerce_int(data.get("schema_version"), SCHEMA_VERSION, 1, SCHEMA_VERSION)
        settings.language = _coerce_choice(data.get("language"), "system", {"system", "en", "bn"})
        settings.theme = _coerce_choice(data.get("theme"), "system", {"system", "light", "dark"})
        settings.mode = _coerce_choice(data.get("mode"), settings.mode.value, {item.value for item in OrganizeMode})
        settings.mode = OrganizeMode(settings.mode)
        policy = _coerce_choice(
            data.get("conflict_policy"), settings.conflict_policy.value, {item.value for item in ConflictPolicy}
        )
        settings.conflict_policy = ConflictPolicy(policy)
        settings.include_subfolders = _coerce_bool(data.get("include_subfolders"), settings.include_subfolders)
        settings.max_depth = _coerce_int(data.get("max_depth"), settings.max_depth, 1, 50)
        source = _coerce_choice(data.get("date_source"), settings.date_source.value, {item.value for item in DateSource})
        settings.date_source = DateSource(source)
        settings.skip_hidden = _coerce_bool(data.get("skip_hidden"), settings.skip_hidden)
        settings.skip_shortcuts = _coerce_bool(data.get("skip_shortcuts"), settings.skip_shortcuts)
        settings.min_age_seconds = _coerce_int(data.get("min_age_seconds"), settings.min_age_seconds, 0, 3600)
        patterns = data.get("ignore_patterns")
        if isinstance(patterns, list) and all(isinstance(item, str) for item in patterns):
            settings.ignore_patterns = [item for item in patterns if item.strip()]
        rules = data.get("rules")
        if isinstance(rules, list):
            parsed = [_rule_from_dict(item) for item in rules if isinstance(item, dict)]
            settings.rules = [rule for rule in parsed if rule is not None]
        recent = data.get("recent_folders")
        if isinstance(recent, list) and all(isinstance(item, str) for item in recent):
            settings.recent_folders = list(dict.fromkeys(recent))[:10]
        watched = data.get("watch_folders")
        if isinstance(watched, list):
            folders: list[WatchFolder] = []
            for item in watched:
                if not isinstance(item, dict) or not item.get("path"):
                    continue
                mode = _coerce_choice(item.get("mode"), OrganizeMode.BY_TYPE.value, {m.value for m in OrganizeMode})
                folders.append(
                    WatchFolder(
                        path=Path(str(item["path"])),
                        mode=OrganizeMode(mode),
                        enabled=_coerce_bool(item.get("enabled"), True),
                        recursive=_coerce_bool(item.get("recursive"), False),
                    )
                )
            settings.watch_folders = folders
        settings.watch_settle_seconds = _coerce_int(
            data.get("watch_settle_seconds"), settings.watch_settle_seconds, 1, 600
        )
        settings.close_to_tray = _coerce_bool(data.get("close_to_tray"), settings.close_to_tray)
        settings.start_with_system = _coerce_bool(data.get("start_with_system"), settings.start_with_system)
        settings.confirm_before_run = _coerce_bool(data.get("confirm_before_run"), settings.confirm_before_run)
        settings.confirm_threshold = _coerce_int(data.get("confirm_threshold"), settings.confirm_threshold, 0)
        settings.history_retention_runs = _coerce_int(data.get("history_retention_runs"), settings.history_retention_runs, 1)
        settings.history_retention_days = _coerce_int(data.get("history_retention_days"), settings.history_retention_days, 1)
        settings.window_geometry = str(data.get("window_geometry") or "")
        settings.fallback_folder = str(data.get("fallback_folder") or FALLBACK_FOLDER)
        return settings

    def plan_options(self) -> PlanOptions:
        return PlanOptions(
            mode=self.mode,
            conflict_policy=self.conflict_policy,
            date_source=self.date_source,
            include_subfolders=self.include_subfolders,
            max_depth=self.max_depth,
            skip_hidden=self.skip_hidden,
            skip_shortcuts=self.skip_shortcuts,
            min_age_seconds=self.min_age_seconds,
            ignore_patterns=tuple(self.ignore_patterns),
            rules=tuple(self.rules),
            fallback_folder=self.fallback_folder,
        )


def migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Upgrade old payloads to the current schema (chain new steps here)."""
    if not isinstance(data, dict):
        return {}
    version = data.get("schema_version", SCHEMA_VERSION)
    if not isinstance(version, int):
        version = SCHEMA_VERSION
    if version < 1:
        data = {**data, "schema_version": 1}
    return data


def load_settings(path: Path) -> Settings:
    """Load and validate settings; never raise because of a bad file."""
    file = Path(path)
    if not file.exists():
        return Settings()
    try:
        raw = file.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, json.JSONDecodeError):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = file.with_name(f"settings.corrupt-{stamp}.json")
        try:
            file.replace(backup)
            LOGGER.warning("Settings were unreadable; moved to %s and using defaults", backup)
        except OSError:
            LOGGER.warning("Settings were unreadable; using defaults")
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    return Settings.from_dict(migrate(data))


def save_settings(path: Path, settings: Settings) -> None:
    """Write atomically: temporary file first, then ``os.replace``."""
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(file.name + ".tmp")
    payload = json.dumps(settings.to_dict(), indent=2, ensure_ascii=False) + "\n"
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, file)


def export_rules(rules: list[Rule]) -> str:
    return json.dumps({"schema_version": SCHEMA_VERSION, "rules": [_rule_to_dict(rule) for rule in rules]}, indent=2, ensure_ascii=False)


def import_rules(payload: str) -> list[Rule]:
    """Parse exported rules; raises ``ValueError`` with a clear message."""
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Not valid JSON: {exc.msg}") from exc
    if isinstance(data, dict):
        raw_rules = data.get("rules")
    else:
        raw_rules = data
    if not isinstance(raw_rules, list):
        raise ValueError("The file does not contain a list of rules.")
    rules: list[Rule] = []
    errors: list[str] = []
    for index, item in enumerate(raw_rules, start=1):
        if not isinstance(item, dict):
            errors.append(f"Rule {index} is not an object.")
            continue
        rule = _rule_from_dict(item)
        if rule is None:
            errors.append(f"Rule {index} is invalid.")
            continue
        rules.append(rule)
    if errors:
        raise ValueError("; ".join(errors))
    if not rules:
        raise ValueError("No rules found in the file.")
    return rules
