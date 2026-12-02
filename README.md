# TidyFolder

TidyFolder sorts the files in a folder into tidy, categorized subfolders - **with a preview first, no overwrites, and one-click undo**.

It runs fully offline, collects no telemetry, and never deletes your files permanently.

## Features

- **Preview before anything moves.** Every file is shown with its destination; you can deselect rows or send a row to another category.
- **Safe by design.** TidyFolder never overwrites or permanently deletes. Everything it moves is recorded in an append-only journal and can be undone.
- **Smart categories.** Images, Videos, Audio, PDFs, Documents, Spreadsheets, Presentations, Archives, Installers & Apps, Disk Images, Code & Data, Design, 3D & CAD, Ebooks and Fonts. Unknown files go to `Others`.
- **Flexible layout.** Group by type, by date (`2026/07`), by type then date, or by extension.
- **Rules editor.** First matching rule wins. Filter by extension, file-name pattern, size and age. Build destinations with `{year}`, `{month}`, `{ext}` and `{category}`.
- **Undo.** Restore a whole run from the History page or with one command. Conflicts are restored next to the new file with a `(restored)` suffix.
- **Watch folders.** Optionally tidy a folder after downloads settle, with a configurable delay and duplicate-run protection.
- **Duplicates.** Find byte-identical files (size -> 64 KiB prefix -> full SHA-256) and move them to the Recycle Bin or a folder.
- **English and Bangla.** The interface can follow the system or be pinned to either language.
- **Portable mode.** Drop a file named `portable.flag` next to the executable to keep settings and journals in `tidyfolder-data` beside it.

## Safety model

1. TidyFolder scans and builds a plan; **nothing is moved until you confirm**.
2. The destination name is resolved before the move and again at move time. If a file appears meanwhile, a numbered name is chosen - never an overwrite.
3. Every intention is written to a JSON-Lines journal before the move and marked done afterwards. A crash can be recovered on the next start.
4. Files that change size or modification time after the preview are skipped, because they may still be downloading.
5. System folders, drive roots, the user profile root, the app install folder and the TidyFolder data folder are refused. Project folders, cloud-synced folders, network drives and very large folders only prompt for confirmation.
6. Duplicates are sent to the Recycle Bin, never unlinked. A folder can only be removed by undo when TidyFolder created it and it is empty.

## Install

Requires Python 3.11 or newer (Windows 10/11 first; the code is cross-platform).

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\tidyfolder gui
```

A packaged build is produced with `python -m PyInstaller tidyfolder.spec` (see [docs/BUILD.md](docs/BUILD.md)). The current build is a windowed `onedir` folder of about 117 MB; start it with `dist\TidyFolder\TidyFolder.exe`.

## Command line

```text
tidyfolder organize D:\Downloads --dry-run
tidyfolder organize D:\Downloads --yes
tidyfolder history
tidyfolder undo --last
tidyfolder rules --export rules.json
tidyfolder rules --import rules.json
tidyfolder gui
```

`--dry-run` prints the plan and touches nothing. `--json` gives machine-readable output. Exit codes: `0` success, `1` partial success (some files failed), `2` usage or safety block, `3` unexpected error.

## Where data lives

| Mode | Location |
| --- | --- |
| Windows | `%LOCALAPPDATA%\TidyFolder` |
| Portable | `tidyfolder-data` next to the executable (when `portable.flag` exists) |
| Override | the path in `TIDYFOLDER_HOME` |

`settings.json` holds preferences. `journals\` holds one JSON-Lines file per run. `logs\` holds rotating logs. Nothing leaves the machine.

## Development

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m pytest --cov=tidyfolder --cov-report=term
.\.venv\Scripts\ruff check src tests scripts
.\.venv\Scripts\mypy src\tidyfolder
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python scripts\smoke_ui.py
```

All UI tests run offscreen (`QT_QPA_PLATFORM=offscreen`), so no desktop session is required. The suite currently has 236 tests; core coverage is 91% and overall coverage is 80.5%. Coverage fails below 75%.

Project layout:

```text
src/tidyfolder/
  constants.py        app name, identifiers and defaults (single source of truth)
  core/               pure-Python engine - no Qt imports, ever
  services/           watcher, autostart and OS integration
  ui/                 PySide6 windows, pages, models and translations
  cli.py              headless command line
  app.py              GUI entry point
docs/                 decisions and build notes
tests/                pytest suites (core, services, UI smoke)
```

## License

MIT. See [LICENSE](LICENSE).

Made for people who would rather sort files once than forever.
