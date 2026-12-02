"""Single place for the application identity and shared constants."""

from __future__ import annotations

from pathlib import Path

APP_NAME = "TidyFolder"
APP_ID = "io.tidyfolder.app"
ORG_NAME = "TidyFolder"

DATA_DIR_ENV = "TIDYFOLDER_HOME"
PORTABLE_FLAG = "portable.flag"

SETTINGS_FILENAME = "settings.json"
JOURNAL_DIRNAME = "journal"
LOG_DIRNAME = "logs"

DEFAULT_WINDOW_SIZE = (1000, 680)
MIN_WINDOW_SIZE = (900, 620)

# Whole seconds a file must be unchanged before the watcher touches it.
DEFAULT_WATCH_SETTLE_SECONDS = 10
DEFAULT_CONFIRM_THRESHOLD = 200
DEFAULT_MAX_DEPTH = 3
DEFAULT_MIN_AGE_SECONDS = 5
DEFAULT_HISTORY_RUNS = 50
DEFAULT_HISTORY_DAYS = 90
DEFAULT_MAX_FILES_WARN = 5000

# Windows file attributes that mark cloud placeholders (never hash these).
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x00040000
FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4

CLOUD_PLACEHOLDER_ATTRIBUTES = FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS | FILE_ATTRIBUTE_RECALL_ON_OPEN

DEFAULT_IGNORE_PATTERNS = [
    "*.crdownload",
    "*.part",
    "*.partial",
    "*.download",
    "*.tmp",
    "*.temp",
    "*.opdownload",
    "*.!ut",
    "*.aria2",
    "desktop.ini",
    "Thumbs.db",
    ".DS_Store",
]

DEFAULT_SHORTCUT_EXTENSIONS = [".lnk", ".url"]

INCOMPLETE_EXTENSIONS = frozenset(
    {".crdownload", ".part", ".partial", ".download", ".tmp", ".temp", ".opdownload", ".!ut", ".aria2"}
)

def repository_root() -> Path:
    """Return the project root when running from a source checkout."""
    return Path(__file__).resolve().parents[2]
