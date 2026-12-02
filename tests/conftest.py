"""Shared fixtures: old files, entries and plan options."""

from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tidyfolder.constants import DEFAULT_IGNORE_PATTERNS
from tidyfolder.core.categories import default_rules
from tidyfolder.core.models import (
    ConflictPolicy,
    DateSource,
    FileEntry,
    OrganizeMode,
    PlanOptions,
)
from tidyfolder.core.naming import split_filename


@pytest.fixture
def make_file(tmp_path: Path):
    """Create a file with an old timestamp so the minimum-age guard allows it."""

    def _make(name: str, data: bytes = b"data", age_days: float = 30, folder: Path | None = None) -> Path:
        path = (folder or tmp_path) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        stamp = time.time() - age_days * 86400
        os.utime(path, (stamp, stamp))
        return path

    return _make


def make_entry(path: Path, *, hidden: bool = False, birth_ns: int | None = None) -> FileEntry:
    stat = path.stat()
    return FileEntry(
        path=path,
        name=path.name,
        ext=split_filename(path.name)[1].lower(),
        size=stat.st_size,
        mtime_ns=stat.st_mtime_ns,
        birth_ns=birth_ns,
        hidden=hidden,
    )


def make_options(**overrides: object) -> PlanOptions:
    values: dict[str, object] = {
        "mode": OrganizeMode.BY_TYPE,
        "conflict_policy": ConflictPolicy.RENAME,
        "date_source": DateSource.MODIFIED,
        "include_subfolders": False,
        "max_depth": 3,
        "skip_hidden": True,
        "skip_shortcuts": True,
        "min_age_seconds": 5,
        "ignore_patterns": tuple(DEFAULT_IGNORE_PATTERNS),
        "rules": tuple(default_rules()),
        "fallback_folder": "Others",
    }
    values.update(overrides)
    return PlanOptions(**values)  # type: ignore[arg-type]


def fixed_now() -> datetime:
    return datetime(2030, 7, 15, 12, 0, 0)
