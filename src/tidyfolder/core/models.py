"""Data models shared by the engine, the CLI and the UI."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class OrganizeMode(StrEnum):
    """How destinations are derived from the root folder."""

    BY_TYPE = "by_type"
    BY_DATE = "by_date"
    BY_TYPE_THEN_DATE = "by_type_then_date"
    BY_EXTENSION = "by_extension"

    @property
    def label(self) -> str:
        return {
            OrganizeMode.BY_TYPE: "By type",
            OrganizeMode.BY_DATE: "By date",
            OrganizeMode.BY_TYPE_THEN_DATE: "Type + date",
            OrganizeMode.BY_EXTENSION: "By extension",
        }[self]


class ConflictPolicy(StrEnum):
    """What to do when the destination name already exists. Never overwrite."""

    RENAME = "rename"
    SKIP = "skip"
    SKIP_IF_IDENTICAL = "skip_if_identical"


class DateSource(StrEnum):
    """Which timestamp feeds the date based modes."""

    MODIFIED = "modified"
    CREATED = "created"


class ItemStatus(StrEnum):
    """Lifecycle of a single plan item."""

    PLANNED = "planned"
    SKIPPED = "skipped"
    DONE = "done"
    FAILED = "failed"
    UNDONE = "undone"


@dataclass(frozen=True, slots=True)
class FileEntry:
    """One file discovered by the scanner."""

    path: Path
    name: str
    ext: str
    size: int
    mtime_ns: int
    birth_ns: int | None
    hidden: bool
    cloud_placeholder: bool = False


@dataclass(frozen=True, slots=True)
class Rule:
    """One classification rule. The first matching rule wins."""

    id: str
    name: str
    enabled: bool = True
    extensions: frozenset[str] = frozenset()
    name_glob: str | None = None
    min_size: int | None = None
    max_size: int | None = None
    older_than_days: int | None = None
    newer_than_days: int | None = None
    dest: str = "Others"

    def with_dest(self, dest: str) -> Rule:
        return replace(self, dest=dest)


@dataclass(frozen=True, slots=True)
class SkippedItem:
    """A file the planner intentionally left alone, with a user-facing reason."""

    path: Path
    name: str
    reason: str


@dataclass(slots=True)
class PlanItem:
    """A single planned (or skipped) move."""

    src: Path
    dest: Path
    rule_id: str
    category: str
    size: int
    mtime_ns: int
    status: ItemStatus = ItemStatus.PLANNED
    reason: str | None = None
    selected: bool = True

    @property
    def name(self) -> str:
        return self.src.name

    @property
    def active(self) -> bool:
        return self.status is ItemStatus.PLANNED and self.selected


@dataclass(frozen=True, slots=True)
class PlanOptions:
    """Immutable snapshot of every setting the planner used."""

    mode: OrganizeMode = OrganizeMode.BY_TYPE
    conflict_policy: ConflictPolicy = ConflictPolicy.RENAME
    date_source: DateSource = DateSource.MODIFIED
    include_subfolders: bool = False
    max_depth: int = 3
    skip_hidden: bool = True
    skip_shortcuts: bool = True
    min_age_seconds: int = 5
    ignore_patterns: tuple[str, ...] = ()
    rules: tuple[Rule, ...] = ()
    fallback_folder: str = "Others"


@dataclass(frozen=True, slots=True)
class PlanStats:
    """Aggregates shown in the preview header."""

    files: int
    total_bytes: int
    categories: tuple[tuple[str, int, int], ...] = ()

    @property
    def category_names(self) -> tuple[str, ...]:
        return tuple(name for name, _count, _size in self.categories)


@dataclass(slots=True)
class Plan:
    """Deterministic, side-effect free description of a run."""

    root: Path
    mode: OrganizeMode
    items: list[PlanItem]
    skipped: list[SkippedItem]
    options: PlanOptions
    created_at: datetime

    @property
    def active_items(self) -> list[PlanItem]:
        return [item for item in self.items if item.active]

    @property
    def selected_count(self) -> int:
        return len(self.active_items)

    def stats(self) -> PlanStats:
        """Count and byte totals per category for the currently selected items."""
        counts: dict[str, tuple[int, int]] = {}
        total = 0
        files = 0
        for item in self.active_items:
            count, size = counts.get(item.category, (0, 0))
            counts[item.category] = (count + 1, size + item.size)
            total += item.size
            files += 1
        ordered = tuple(sorted(((name, c, s) for name, (c, s) in counts.items()), key=lambda row: row[0].lower()))
        return PlanStats(files=files, total_bytes=total, categories=ordered)


@dataclass(frozen=True, slots=True)
class FailureInfo:
    """Why one file could not be moved."""

    path: Path
    message: str
    detail: str = ""


@dataclass(slots=True)
class RunResult:
    """Outcome of an execute/undo call."""

    run_id: str
    moved: int = 0
    skipped: int = 0
    failed: int = 0
    cancelled: bool = False
    failures: list[FailureInfo] = field(default_factory=list)
    duration_s: float = 0.0

    @property
    def status(self) -> str:
        if self.cancelled:
            return "cancelled"
        if self.failed:
            return "failed"
        return "completed"


@dataclass(frozen=True, slots=True)
class WatchFolder:
    """A folder the watcher keeps organized."""

    path: Path
    mode: OrganizeMode = OrganizeMode.BY_TYPE
    enabled: bool = True
    recursive: bool = False


def iter_texts(values: Iterable[str]) -> str:
    """Small helper for tests and CLI output."""
    return ", ".join(values)
