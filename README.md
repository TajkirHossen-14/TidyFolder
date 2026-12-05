<p align="center">
  <img src="src/tidyfolder/assets/icon.png" width="88" height="88" alt="TidyFolder app icon">
</p>

<h1 align="center"><a href="https://tidyfolder-plum.vercel.app" style="color: inherit; text-decoration: none;">TidyFolder</a></h1>

<h3 align="center">A calmer home for every file.</h3>

<p align="center">Preview-first file organizing for Windows. Nothing moves until you say so.</p>

<p align="center">
  <a href="https://tidyfolder-plum.vercel.app"><img alt="Website" src="https://img.shields.io/badge/website-live-1e3a8a?style=flat-square"></a>
  <a href="https://github.com/TajkirHossen-14/TidyFolder/releases/latest"><img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-1e3a8a?style=flat-square"></a>
  <img alt="Windows 10 and 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?style=flat-square&logo=windows&logoColor=white">
  <img alt="Python 3.11 or newer" src="https://img.shields.io/badge/Python-3.11%2B-376f9f?style=flat-square&logo=python&logoColor=white">
  <img alt="100 percent offline" src="https://img.shields.io/badge/offline-100%25-047857?style=flat-square">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-a40000?style=flat-square"></a>
</p>

<p align="center">
  <a href="https://github.com/TajkirHossen-14/TidyFolder/releases/latest">Download</a> ·
  <a href="https://tidyfolder-plum.vercel.app">Website</a> ·
  <a href="#command-line">Command Line</a> ·
  <a href="https://github.com/TajkirHossen-14/TidyFolder/issues">Issues</a>
</p>

<img src="website/assets/screenshots/organize-light.webp" alt="The TidyFolder Organize page showing a preview of files, categories and destinations before any file is moved." width="100%">

<p align="center"><em>The real Organize page – every destination visible before a single move.</em></p>

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 📑 Table of Contents

- [🗃️ Why TidyFolder](#-why-tidyfolder)
- [⚙️ How It Works](#-how-it-works)
- [🛡️ Safety, by Design](#-safety-by-design)
- [✨ Features](#-features)
- [🖼️ Screenshots](#-screenshots)
- [📥 Install](#-install)
- [💻 Command Line](#-command-line)
- [📍 Where Data Lives](#-where-data-lives)
- [🛠️ Development](#-development)
- [🫱🏻‍🫲🏼 Contributing](#-contributing)
- [📄 License](#-license)

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 🗃️ Why TidyFolder

Most organizers ask you to trust a black box. TidyFolder shows its work:

- **What will move :** Every file and its destination appear in a preview table.
- **Where it will go :** Images, documents, archives, code, installers and more go to clear category folders.
- **What will be skipped :** Unstable, excluded or conflicting files are called out before the run.
- **How to put it all back :** Every run is journaled and can be undone with one click.

The app runs completely offline, collects no telemetry, and never permanently deletes your files.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## ⚙️ How It Works

1. **Choose a folder :** Pick a layout and include subfolders if you want them.
2. **Review the plan :** Deselect files, change categories, or try another layout.
3. **Confirm once :** TidyFolder moves the selected files and records the run in History.

Need a second opinion later? Open **History**, select the run, and press undo. Name conflicts are restored beside the newer file with a `(restored)` suffix – never overwritten.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 🛡️ Safety, by Design

| Guarantee | What It Means |
| --- | --- |
| **Nothing moves early** | A scan only builds a plan. Files are untouched until you confirm. |
| **No overwrites** | Destinations are resolved before the move and checked again at move time. |
| **Crash recovery** | Intentions are written to an append-only JSON-Lines journal before each move. |
| **Undo everything** | A whole run can be restored from History, including interrupted runs. |
| **No permanent deletes** | Duplicate cleanup uses the Recycle Bin or a folder you choose. |
| **No network** | No account, no cloud, no telemetry and no background service. |

System folders, drive roots, the user-profile root, the app folder and TidyFolder’s data folder are refused. Project folders, cloud-synced folders, network drives and very large folders ask for explicit confirmation.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## ✨ Features

- **Preview-first organizing** – Inspect every destination, deselect rows or send a file to another category.
- **Smart categories** – Images, Videos, Audio, PDFs, Documents, Spreadsheets, Presentations, Archives, Installers & Apps, Disk Images, Code & Data, Design, 3D & CAD, Ebooks and Fonts. Unknown files go to `Others`.
- **Flexible layouts** – Group by type, date (`2026/07`), type then date, or extension.
- **Rules editor** – First match wins. Filter by extension, filename pattern, size and age; build destinations with `{year}`, `{month}`, `{ext}` and `{category}`.
- **Watch folders** – Tidy a folder after downloads settle, with a configurable delay and duplicate-run protection.
- **Duplicate finder** – Byte-identical detection using size, a 64 KiB prefix, then full SHA-256.
- **History and undo** – Browse completed, interrupted and undone runs in one place.
- **Plain English UI** – Every label, message and confirmation reads the same way.
- **Light and dark** – A calm layout in both themes, with a system-aware default.
- **Portable mode** – Add `portable.flag` beside the executable to keep data in `tidyfolder-data`.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 🖼️ Screenshots

<h3 align="center">Organize</h3>

<table align="center" width="100%" border="0" cellspacing="0" cellpadding="0" role="presentation">
  <tr>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/organize-light.webp"><img src="website/assets/screenshots/organize-light.webp" alt="Organize page with a preview table of files and destinations." width="100%"></a></td>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/organize-dark.webp"><img src="website/assets/screenshots/organize-dark.webp" alt="Organize page in dark mode with a preview table of files and destinations." width="100%"></a></td>
  </tr>
</table>

<p align="center"><em>Every file and destination before the move.</em></p>

<h3 align="center">Watch Folders</h3>

<table align="center" width="100%" border="0" cellspacing="0" cellpadding="0" role="presentation">
  <tr>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/watch.webp"><img src="website/assets/screenshots/watch.webp" alt="Watch folders page with folder cards and delay settings." width="100%"></a></td>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/watch-dark.webp"><img src="website/assets/screenshots/watch-dark.webp" alt="Watch folders page in dark mode with folder cards and delay settings." width="100%"></a></td>
  </tr>
</table>

<p align="center"><em>Automatic tidying after downloads settle.</em></p>

<h3 align="center">History</h3>

<table align="center" width="100%" border="0" cellspacing="0" cellpadding="0" role="presentation">
  <tr>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/history.webp"><img src="website/assets/screenshots/history.webp" alt="History page listing completed and interrupted organizer runs." width="100%"></a></td>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/history-dark.webp"><img src="website/assets/screenshots/history-dark.webp" alt="History page in dark mode listing completed and interrupted organizer runs." width="100%"></a></td>
  </tr>
</table>

<p align="center"><em>Every run, ready to undo.</em></p>

<h3 align="center">Duplicates</h3>

<table align="center" width="100%" border="0" cellspacing="0" cellpadding="0" role="presentation">
  <tr>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/duplicates.webp"><img src="website/assets/screenshots/duplicates.webp" alt="Duplicate finder showing identical files grouped by size and hash." width="100%"></a></td>
    <td width="50%" align="center" valign="top"><a href="website/assets/screenshots/duplicates-dark.webp"><img src="website/assets/screenshots/duplicates-dark.webp" alt="Duplicate finder in dark mode showing identical files grouped by size and hash." width="100%"></a></td>
  </tr>
</table>

<p align="center"><em>Byte-identical copies, found locally.</em></p>

All screenshots are captured from the real application – no mockups or stock photos.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 📥 Install

### Windows 10/11 (Recommended)

1. Open [Releases](https://github.com/TajkirHossen-14/TidyFolder/releases/latest).
2. Download `TidyFolder-windows-x64.zip` and its `.sha256` file.
3. Verify the archive hash, then extract the ZIP anywhere.
4. Run `TidyFolder.exe`. There is no installer, account or background service.

Current release: **1.0.0**, Windows 10/11 64-bit, about 120 MB on disk.

> [!WARNING]
> The 1.0.0 Windows build is **unsigned**. SmartScreen may show “Unknown publisher”. Compare the published SHA-256 values on the [download page](https://tidyfolder-plum.vercel.app/download) before running. A hash is a checksum, not a signature – do not bypass a warning if the hash does not match.

### From Source

Requires Python 3.11 or newer.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\tidyfolder gui
```

Build the Windows launcher with:

```powershell
.\.venv\Scripts\python -m PyInstaller --noconfirm --clean tidyfolder.spec
```

See [docs/BUILD.md](docs/BUILD.md) for packaging, hashing and troubleshooting.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 💻 Command Line

| Command | What It Does |
| --- | --- |
| `tidyfolder organize <folder> --dry-run` | Print the plan without touching any file. |
| `tidyfolder organize <folder> --yes` | Apply the plan after review. |
| `tidyfolder organize <folder> --json` | Print machine-readable output. |
| `tidyfolder history` | List runs recorded by the journal. |
| `tidyfolder undo --last` | Restore the most recent run. |
| `tidyfolder rules --export rules.json` | Export the rules set. |
| `tidyfolder rules --import rules.json` | Import a rules set. |
| `tidyfolder gui` | Open the desktop interface. |

Exit codes: `0` success, `1` partial success, `2` usage or safety refusal, `3` unexpected error.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 📍 Where Data Lives

| Mode | Location |
| --- | --- |
| Windows | `%LOCALAPPDATA%\TidyFolder` |
| Portable | `tidyfolder-data` beside the executable, when `portable.flag` exists |
| Override | the path in `TIDYFOLDER_HOME` |

`settings.json` holds preferences. `journals\` holds one JSON-Lines file per run. `logs\` holds rotating logs. Nothing leaves your machine.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 🛠️ Development

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m pytest --cov=tidyfolder --cov-report=term
.\.venv\Scripts\ruff check src tests scripts
.\.venv\Scripts\mypy src\tidyfolder
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python scripts\smoke_ui.py
```

The UI tests run offscreen, so no desktop session is required. The suite covers the core engine, services and the real Qt widgets; coverage fails below 75%.

```text
src/tidyfolder/
  constants.py     app name, identifiers and defaults
  core/            pure-Python engine – no Qt imports
  services/        watcher, autostart and OS integration
  ui/              PySide6 windows, pages and models
  cli.py           headless command line
  app.py           GUI entry point
website/           the static English download site
docs/              decisions, build notes and website documentation
tests/             core, services and UI test suites
```

Run the website checks with:

```powershell
.\.venv\Scripts\python tools\check_website.py
```

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 🫱🏻‍🫲🏼 Contributing

Bug reports and focused pull requests are welcome. Please run the tests and lint checks before opening a PR, and keep the app fully offline – no analytics, telemetry, CDNs or remote fonts.

<img width="100%" src="https://capsule-render.vercel.app/api?type=rect&color=1e3a8a&height=2&section=header"/>

## 📄 License

MIT. See [LICENSE](LICENSE).

<p align="center"><sub>Made for people who would rather sort files once than forever.</sub></p>
