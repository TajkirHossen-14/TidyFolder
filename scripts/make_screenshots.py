r"""Render real TidyFolder screenshots for the website.

Run from the repository root with the project venv (double the backslashes in cmd)::

    .\.venv\Scripts\python scripts\make_screenshots.py

The script builds a throw-away demo folder tree in a temp directory, drives the
real UI (scan -> preview, watch folders, duplicates, history) and saves the
1600x1000 assets the website and README reference under
``website/assets/screenshots``: PNG for the social preview and full-size link,
WebP for the light and dark galleries. Every pixel comes from the shipped
widgets; nothing is mocked up.
"""

from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
os.environ.setdefault("TIDYFOLDER_HOME", str(ROOT / "build-shots" / "home"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tidyfolder.core.duplicates import DuplicateGroup, DuplicateScanResult  # noqa: E402
from tidyfolder.core.journal import JournalWriter  # noqa: E402
from tidyfolder.core.models import (  # noqa: E402
    OrganizeMode,
    Plan,
    PlanItem,
    PlanOptions,
    SkippedItem,
    WatchFolder,
)
from tidyfolder.core.settings import Settings, default_rules, save_settings  # noqa: E402
from tidyfolder.ui.main_window import MainWindow  # noqa: E402

OUT = ROOT / "website" / "assets" / "screenshots"
WIDTH = 1600
HEIGHT = 1000

DUPLICATE_SETS = [
    (5_900_000, "holiday-photo.jpg", ("Pictures", "Downloads", "Backup")),
    (1_240_000, "invoice-2041.pdf", ("Downloads", "Documents", "Archive")),
    (86_000, "meeting-notes.docx", ("Downloads", "Desktop")),
]

DEMO_FILES = [
    ("Report-Q3-final.pdf", "Documents", 2_400_000, "2026-01-14T09:20"),
    ("invoice-2041.pdf", "Documents", 188_000, "2026-02-02T11:05"),
    ("meeting-notes.docx", "Documents", 46_000, "2026-02-06T17:40"),
    ("holiday-photo.jpg", "Images", 5_900_000, "2025-12-24T08:15"),
    ("screenshot-feb.png", "Images", 921_000, "2026-02-01T21:32"),
    ("presentation-cover.png", "Images", 431_000, "2026-01-19T13:11"),
    ("soundtrack.mp3", "Audio", 8_100_000, "2025-11-30T19:48"),
    ("budget-2026.xlsx", "Spreadsheets", 73_000, "2026-01-28T10:12"),
    ("archive-backup.zip", "Archives", 154_000_000, "2025-10-09T06:05"),
    ("welcome.mp4", "Video", 231_000_000, "2025-09-17T14:00"),
]


def _stamp(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp() * 1_000_000_000)


def build_plan(root: Path) -> Plan:
    items = [
        PlanItem(
            src=root / name,
            dest=root / category / name,
            rule_id=category.lower(),
            category=category,
            size=size,
            mtime_ns=_stamp(modified),
        )
        for name, category, size, modified in DEMO_FILES
    ]
    skipped = [
        SkippedItem(path=root / "desktop.ini", name="desktop.ini", reason="Hidden or system file"),
    ]
    return Plan(
        root=root,
        mode=OrganizeMode.BY_TYPE,
        items=items,
        skipped=skipped,
        options=PlanOptions(),
        created_at=datetime(2026, 2, 7, 9, 30),
    )


def seed_journal(data_dir: Path) -> None:
    journal_dir = data_dir / "journals"
    now = datetime.now()
    runs = [
        ("Downloads", 17, _at(now, 1, 18, 2)),
        ("Downloads", 9, _at(now, 2, 12, 30)),
        ("Documents", 6, _at(now, 4, 19, 44)),
    ]
    for index, (folder, moved, started) in enumerate(runs):
        writer = JournalWriter(journal_dir, run_id=f"shot-{index:02d}")
        writer.start(data_dir / folder, OrganizeMode.BY_TYPE)
        for step in range(moved):
            src = data_dir / folder / f"file-{index}-{step}.pdf"
            dst = data_dir / folder / "Documents" / src.name
            writer.intent(src, dst, 10_000, 0)
            writer.done(src, dst)
        writer.skip(data_dir / folder / "desktop.ini", "Hidden or system file")
        writer.end("completed", moved=moved, failed=0)
        writer.close()
        path = journal_dir / f"shot-{index:02d}.jsonl"
        text = path.read_text(encoding="utf-8")
        path.write_text(_retime(text, started), encoding="utf-8")


def _at(now: datetime, days_ago: int, hour: int, minute: int) -> str:
    moment = (now - timedelta(days=days_ago)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    return moment.isoformat(timespec="seconds")

def _retime(text: str, started: str) -> str:
    """Rewrite the generated wall-clock timestamps with a stable demo date."""
    begin = datetime.fromisoformat(started)
    out = []
    for line in text.splitlines():
        if '"run_start"' in line:
            line = _replace_field(line, "started_at", begin)
        elif '"run_end"' in line:
            line = _replace_field(line, "ended_at", begin + timedelta(seconds=38))
        out.append(line)
    return "\n".join(out) + "\n"


def _replace_field(line: str, key: str, value: datetime) -> str:
    marker = '"' + key + '": "'
    head, _, tail = line.partition(marker)
    if not tail:
        return line
    _, _, rest = tail.partition('"')
    return head + marker + value.isoformat(timespec="seconds") + '"' + rest


def demo_folders(data_dir: Path) -> list[WatchFolder]:
    return [
        WatchFolder(path=data_dir / "Downloads", mode=OrganizeMode.BY_TYPE, enabled=True),
        WatchFolder(path=data_dir / "Desktop", mode=OrganizeMode.BY_TYPE_THEN_DATE, enabled=True),
        WatchFolder(path=data_dir / "Videos", mode=OrganizeMode.BY_TYPE, enabled=False, recursive=True),
    ]


def seed_folders(data_dir: Path) -> Path:
    root = data_dir / "Downloads"
    for folder in ("Documents", "Images", "Audio", "Spreadsheets", "Archives", "Video"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    for folder in ("Downloads", "Desktop", "Videos", "Pictures", "Backup", "Documents", "Archive"):
        (data_dir / folder).mkdir(parents=True, exist_ok=True)
    return root


def grab(window: MainWindow, name: str, *, png: bool = True, webp: bool = True) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # Let page fades and deferred layout settle before the frame is captured.
    QTest.qWait(240)
    QApplication.processEvents()
    pixmap = window.grab()
    if pixmap.width() != WIDTH:
        pixmap = pixmap.scaledToWidth(WIDTH, Qt.TransformationMode.SmoothTransformation)
    written: list[str] = []
    if png:
        path = OUT / f"{name}.png"
        pixmap.save(str(path), "PNG")
        written.append(str(path.relative_to(ROOT)))
    if webp:
        path = OUT / f"{name}.webp"
        if not pixmap.save(str(path), "WEBP", 82):
            print(f"warning: could not write {path.name}", file=sys.stderr)
        written.append(str(path.relative_to(ROOT)))
    print("wrote " + " and ".join(written))


def build_window(app: QApplication, data_dir: Path, theme: str) -> MainWindow:
    settings = Settings(
        theme=theme,
        recent_folders=[str(data_dir / "Downloads")],
        watch_folders=demo_folders(data_dir),
        rules=default_rules(),
    )
    settings_path = data_dir / "settings.json"
    save_settings(settings_path, settings)
    window = MainWindow(settings, settings_path, data_dir)
    window.resize(WIDTH, HEIGHT)
    window.show()
    app.processEvents()
    return window


def demo_duplicates(data_dir: Path) -> DuplicateScanResult:
    groups = []
    for size, name, folders in DUPLICATE_SETS:
        files = tuple(data_dir / folder / name for folder in folders)
        groups.append(DuplicateGroup(size=size, digest="demo", files=files))
    return DuplicateScanResult(groups=groups, examined=sum(len(g.files) for g in groups), hashed=len(groups))


def shoot(app: QApplication, data_dir: Path, theme: str) -> None:
    root = seed_folders(data_dir)
    window = build_window(app, data_dir, theme)
    organize = window.organize_page
    organize.folder_combo.setEditText(str(root))
    organize._scan_done(build_plan(root))
    app.processEvents()
    grab(window, f"organize-{theme}")
    window._switch_page(1)
    app.processEvents()
    grab(window, f"watch{'-dark' if theme == 'dark' else ''}", png=False)
    if theme == "light":
        window._switch_page(4)
        app.processEvents()
        grab(window, "settings", png=False)
    window._switch_page(2)
    window.duplicates_page.folder_combo.setEditText(str(root))
    window.duplicates_page._scan_done(demo_duplicates(data_dir))
    app.processEvents()
    grab(window, f"duplicates{'-dark' if theme == 'dark' else ''}", png=False)
    seed_journal(data_dir)
    window._switch_page(3)
    window.history_page.refresh()
    window.history_page.table.selectRow(0)
    app.processEvents()
    grab(window, f"history{'-dark' if theme == 'dark' else ''}", png=False)
    window.close()
    window.shutdown()


def main() -> int:
    app = QApplication.instance() or QApplication([])
    workdir = ROOT / "build-shots" / "demo"
    shutil.rmtree(workdir, ignore_errors=True)
    for theme in ("light", "dark"):
        shoot(app, workdir / theme, theme)
    print(f"demo data kept in {workdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
