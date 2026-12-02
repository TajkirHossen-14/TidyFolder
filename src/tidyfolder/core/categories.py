"""Default categories shipped with the app (all editable by the user)."""

from __future__ import annotations

from tidyfolder.core.models import OrganizeMode, Rule

_CATEGORY_EXTENSIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Images",
        (
            ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".heic", ".heif",
            ".avif", ".ico", ".svg", ".raw", ".cr2", ".cr3", ".nef", ".arw", ".dng",
        ),
    ),
    ("Videos", (".mp4", ".mov", ".avi", ".mkv", ".wmv", ".flv", ".webm", ".m4v", ".mpeg", ".mpg", ".3gp")),
    ("Audio", (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aiff", ".mid", ".midi")),
    ("PDFs", (".pdf",)),
    ("Documents", (".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".pages", ".tex")),
    ("Spreadsheets", (".xls", ".xlsx", ".xlsm", ".ods", ".csv", ".tsv", ".numbers")),
    ("Presentations", (".ppt", ".pptx", ".pps", ".ppsx", ".odp", ".key")),
    (
        "Archives",
        (".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".zst", ".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst"),
    ),
    (
        "Installers & Apps",
        (".exe", ".msi", ".msix", ".apk", ".dmg", ".pkg", ".deb", ".rpm", ".appimage"),
    ),
    ("Disk Images", (".iso", ".img", ".vhd", ".vhdx", ".vmdk")),
    (
        "Code & Data",
        (
            ".py", ".ipynb", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".java", ".c", ".h",
            ".cpp", ".hpp", ".cs", ".go", ".rs", ".php", ".rb", ".swift", ".kt", ".sh", ".bat",
            ".cmd", ".ps1", ".ino", ".sql", ".json", ".xml", ".yaml", ".yml", ".toml",
        ),
    ),
    ("Design", (".psd", ".ai", ".xd", ".fig", ".sketch", ".indd", ".eps")),
    ("3D & CAD", (".stl", ".obj", ".fbx", ".blend", ".dwg", ".dxf", ".step", ".stp")),
    ("Ebooks", (".epub", ".mobi", ".azw3", ".djvu")),
    ("Fonts", (".ttf", ".otf", ".woff", ".woff2")),
)

FALLBACK_FOLDER = "Others"


def default_rules() -> list[Rule]:
    """Return a fresh list of the shipped, ordered rules."""
    rules: list[Rule] = []
    for name, extensions in _CATEGORY_EXTENSIONS:
        rules.append(
            Rule(
                id=_rule_id(name),
                name=name,
                enabled=True,
                extensions=frozenset(extensions),
                dest=name,
            )
        )
    return rules


def _rule_id(name: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in name).strip("-")


DEFAULT_MODE = OrganizeMode.BY_TYPE

# Longest compound suffixes are used for naming and display.
COMPOUND_SUFFIXES: tuple[str, ...] = (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst")
