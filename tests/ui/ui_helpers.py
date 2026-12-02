"""Helpers shared by the offscreen UI tests."""

from __future__ import annotations

import os
import time
from pathlib import Path

from tidyfolder.core.settings import Settings, save_settings


def age(path: Path, days: float = 30) -> Path:
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))
    return path


def write_old_file(folder: Path, name: str, data: bytes = b"data", days: float = 30) -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return age(path, days)


def make_settings_folder(folder: Path, **overrides: object) -> tuple[Settings, Path]:
    """Prepare a data folder with a saved settings file."""
    data_dir = folder / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "journals").mkdir(exist_ok=True)
    settings = Settings()
    for key, value in overrides.items():
        setattr(settings, key, value)
    path = data_dir / "settings.json"
    save_settings(path, settings)
    return settings, path
