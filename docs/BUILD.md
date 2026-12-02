# Building TidyFolder

TidyFolder ships as a **windowed, onedir PyInstaller build**. Onedir starts faster than
onefile, avoids unpacking itself into `%TEMP%` on every launch, and keeps antivirus and
cloud-sync tools calmer. The folder is portable: copy it anywhere and run
`TidyFolder.exe`.

## Prerequisites

- Python 3.11 or newer (the release build uses CPython 3.13 x64).
- Windows 10/11 for the shipped binary; the source also runs on macOS and Linux.
- No compiling, Qt SDK, or network access at runtime.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
```

`.[dev]` includes PyInstaller, pytest, pytest-qt, ruff and mypy. Pillow is only needed
to regenerate the artwork (`scripts/make_icon.py`); the committed `assets/icon.png` and
`assets/icon.ico` are used by the build.

## Build

From the repository root:

```powershell
.\.venv\Scripts\python -m PyInstaller --noconfirm --clean tidyfolder.spec
```

Output:

```text
dist\TidyFolder\
  TidyFolder.exe          windowed launcher (icon embedded)
  _internal\              Python, Qt, watchdog, send2trash and the package
    tidyfolder\assets\    icon.png and icon.ico
    LICENSE
    README.md
```

The build is large because Qt is bundled (`_internal\PySide6`). A verified local build
of v1.0.0 produced **177 files / about 117 MB** with a 2.2 MB launcher. Compression is
disabled (`upx=False`) so Windows Defender does not flag a packed executable.

## Smoke test the build

Launch without a display first; the process should stay alive for 10 seconds:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
$p = Start-Process -FilePath "dist\TidyFolder\TidyFolder.exe" -PassThru
Start-Sleep -Seconds 10
if ($p.HasExited) { throw "TidyFolder exited during start-up" }
Stop-Process -Id $p.Id -Force
```

Then run it normally and check:

1. The window opens with the sidebar and the Organize page.
2. `Ctrl+1`..`Ctrl+5` switch pages; the language and theme changes survive a restart.
3. Scanning a scratch folder shows a preview, and nothing moves until **Organize now**.
4. **Undo** restores the files; **History** lists the run.
5. Closing the window hides it to the tray; **Quit** from the tray or File menu exits.
6. Starting `TidyFolder.exe` a second time focuses the running window instead of
   opening a second copy.
7. A file named `portable.flag` next to the executable makes the build store settings
   and journals in `tidyfolder-data\` beside it.

## Release packaging

```powershell
Compress-Archive -Path dist\TidyFolder -DestinationPath TidyFolder-1.0.0-win64.zip -Force
Get-FileHash dist\TidyFolder\TidyFolder.exe -Algorithm SHA256
Get-FileHash TidyFolder-1.0.0-win64.zip -Algorithm SHA256
```

Record the SHA-256 values in the release notes. The verified 1.0.0 launcher hash was:

```text
F0CCA97D866CE80B32908A428BFD007A57C991CB190E947D395A73A52A7759C8  TidyFolder.exe
```

Every rebuild changes the hash. Code signing is optional; if a certificate is
available, sign `TidyFolder.exe` after PyInstaller finishes and before zipping.

## What is deliberately not bundled

- No installer, services, scheduled tasks, or UAC elevation.
- No telemetry, update checker, or network client.
- No Qt translation catalogs: translations are plain Python dictionaries.
- No Pillow or test tools at runtime.

## Troubleshooting

- **Window does not appear:** check `%LOCALAPPDATA%\TidyFolder\logs\tidyfolder.log`;
  the excepthook writes unexpected errors there.
- **Tray icon missing:** some shells (including headless CI) do not expose a tray. The
  app still works; closing the window quits when no tray exists.
- **Antivirus warning:** unsigned PyInstaller executables are sometimes flagged. Do not
  enable UPX; submit the binary to Microsoft if needed.
- **"Failed to remove temporary directory":** another TidyFolder.exe is still running.
  Close it and rebuild.

## Verification before a release

```powershell
.\.venv\Scripts\python -m pytest --cov=tidyfolder --cov-report=term
.\.venv\Scripts\ruff check src tests scripts
.\.venv\Scripts\mypy src\tidyfolder
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python scripts\smoke_ui.py
```

Targets: core coverage at least 90% (currently 91%), overall at least 75%
(currently 80.5%). The coverage configuration fails the run below 75%.
