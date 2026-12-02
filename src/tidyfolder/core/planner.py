"""Pure planning: entries + options in, deterministic Plan out."""

from __future__ import annotations

import fnmatch
import os
import threading
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path

from tidyfolder.constants import INCOMPLETE_EXTENSIONS
from tidyfolder.core.fsutil import is_cloud_placeholder, key, sha256_file
from tidyfolder.core.models import (
    ConflictPolicy,
    FileEntry,
    ItemStatus,
    OrganizeMode,
    Plan,
    PlanItem,
    PlanOptions,
    Rule,
    SkippedItem,
)
from tidyfolder.core.naming import unique_name
from tidyfolder.core.rules import RuleError, choose_rule, destination_parts


def _is_incomplete(name: str) -> bool:
    lowered = name.casefold()
    return any(lowered.endswith(ext) for ext in INCOMPLETE_EXTENSIONS)


def _matches_ignore(name: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(name.casefold(), pattern.casefold()) for pattern in patterns)


class DestinationIndex:
    """Read-only cache of destination folder contents used for collision checks."""

    def __init__(self) -> None:
        self._folders: dict[str, dict[str, Path]] = {}

    def names(self, folder: Path) -> dict[str, Path]:
        cache_key = key(str(folder))
        cached = self._folders.get(cache_key)
        if cached is not None:
            return cached
        mapping: dict[str, Path] = {}
        try:
            with os.scandir(folder) as handle:
                for entry in handle:
                    mapping[key(entry.name)] = Path(entry.path)
        except OSError:
            pass
        self._folders[cache_key] = mapping
        return mapping


def _identical(entry: FileEntry, existing: Path) -> bool:
    """Same size and same hash, without triggering cloud placeholder downloads."""
    try:
        if existing.stat().st_size != entry.size:
            return False
        if entry.cloud_placeholder or is_cloud_placeholder(existing):
            return False
        return sha256_file(entry.path) == sha256_file(existing)
    except OSError:
        return False


def _folder_conflict(root: Path, parts: tuple[str, ...]) -> tuple[str, ...]:
    """If a *file* already uses the category folder name, pick a safe alternative."""
    folder = root.joinpath(*parts)
    if not folder.exists() or not folder.is_file():
        return parts
    base = parts[-1]
    sibling = root.joinpath(*parts[:-1])
    counter = 1
    candidate = f"{base} (folder)"
    while True:
        target = sibling / candidate
        if not target.exists() or target.is_dir():
            return (*parts[:-1], candidate)
        counter += 1
        candidate = f"{base} ({counter})"


def build_plan(
    entries: Iterable[FileEntry],
    root: Path,
    options: PlanOptions,
    *,
    now: datetime | None = None,
    skipped: Iterable[SkippedItem] | None = None,
    cancel_event: threading.Event | None = None,
    on_progress: Callable[[int], None] | None = None,
) -> Plan:
    """Resolve rules, destinations and conflicts without touching the file system."""
    root = Path(root)
    reference = now or datetime.now()
    oldest_allowed_ns = int((reference - timedelta(seconds=max(0, options.min_age_seconds))).timestamp() * 1e9)
    ignored: list[SkippedItem] = list(skipped or [])
    items: list[PlanItem] = []
    index = DestinationIndex()
    planned_names: dict[str, dict[str, Path]] = {}
    ordered = sorted(entries, key=lambda entry: str(entry.path).casefold())
    for position, entry in enumerate(ordered, start=1):
        if cancel_event is not None and cancel_event.is_set():
            break
        if on_progress is not None and position % 200 == 0:
            on_progress(position)
        rule = choose_rule(entry, options.rules, reference)
        category = rule.name if rule is not None else options.fallback_folder
        rule_id = rule.id if rule is not None else "fallback"
        try:
            parts = (
                destination_parts(rule, entry, options.mode, options.date_source, options.fallback_folder)
                if rule is not None
                else (options.fallback_folder,)
            )
        except RuleError as exc:
            skipped_reason = f"Rule destination is invalid: {exc}"
            items.append(_skipped_item(entry, category, skipped_reason))
            ignored.append(SkippedItem(entry.path, entry.name, skipped_reason))
            continue
        parts = _folder_conflict(root, tuple(parts))
        destination_folder = root.joinpath(*parts)

        reason = _skip_reason(entry, destination_folder, oldest_allowed_ns, options)
        if reason is not None:
            items.append(_skipped_item(entry, category, reason))
            ignored.append(SkippedItem(entry.path, entry.name, reason))
            continue

        taken = index.names(destination_folder)
        batch = planned_names.setdefault(key(str(destination_folder)), {})
        merged = {**taken, **batch}
        name = entry.name
        if key(name) in merged:
            policy = options.conflict_policy
            if policy is ConflictPolicy.SKIP:
                reason = "A file with this name already exists in the destination."
                items.append(_skipped_item(entry, category, reason, destination_folder / name))
                ignored.append(SkippedItem(entry.path, entry.name, reason))
                continue
            if policy is ConflictPolicy.SKIP_IF_IDENTICAL and _identical(entry, merged[key(name)]):
                reason = "An identical file is already in the destination."
                items.append(_skipped_item(entry, category, reason, destination_folder / name))
                ignored.append(SkippedItem(entry.path, entry.name, reason))
                continue
            name = unique_name(name, set(merged))
        destination = destination_folder / name
        batch[key(name)] = destination
        items.append(
            PlanItem(
                src=entry.path,
                dest=destination,
                rule_id=rule_id,
                category=category,
                size=entry.size,
                mtime_ns=entry.mtime_ns,
                status=ItemStatus.PLANNED,
                reason=None,
                selected=True,
            )
        )
    return Plan(root=root, mode=options.mode, items=items, skipped=ignored, options=options, created_at=reference)


def _skip_reason(
    entry: FileEntry,
    destination_folder: Path,
    oldest_allowed_ns: int,
    options: PlanOptions,
) -> str | None:
    if entry.hidden and options.skip_hidden:
        return "Hidden file skipped"
    if _is_incomplete(entry.name):
        return "Looks like an unfinished download"
    if _matches_ignore(entry.name, options.ignore_patterns):
        return "Matches an ignore pattern"
    if options.skip_shortcuts and entry.name.casefold().endswith((".lnk", ".url")):
        return "Shortcut left where it is"
    if entry.mtime_ns > oldest_allowed_ns:
        return "Modified very recently; it may still be downloading"
    if key(str(entry.path.parent)) == key(str(destination_folder)):
        return "Already organized"
    return None


def _skipped_item(
    entry: FileEntry,
    category: str,
    reason: str,
    destination: Path | None = None,
) -> PlanItem:
    return PlanItem(
        src=entry.path,
        dest=destination or entry.path,
        rule_id="",
        category=category,
        size=entry.size,
        mtime_ns=entry.mtime_ns,
        status=ItemStatus.SKIPPED,
        reason=reason,
        selected=False,
    )


def select_all(plan: Plan, selected: bool) -> None:
    for item in plan.items:
        if item.status is ItemStatus.PLANNED:
            item.selected = selected


def apply_row_destination(item: PlanItem, rule: Rule, root: Path) -> None:
    """Used by the preview context menu to move one row to another category."""
    folder = root / rule.dest
    taken: set[str] = set()
    if folder.is_dir():
        try:
            taken = {key(entry.name) for entry in os.scandir(folder)}
        except OSError:
            taken = set()
    item.dest = folder / unique_name(item.src.name, taken)
    item.category = rule.name


def mode_choices() -> tuple[OrganizeMode, ...]:
    return tuple(OrganizeMode)
