# Decisions

This file records choices that are not obvious from the code. New decisions go at the bottom with a date.

## 1. src layout and a single constants module

The package lives in `src/tidyfolder` so tests run against the installed package, not a stray checkout. `constants.py` is the only place that stores the product name, application ID, organization name and user-facing defaults. Changing the product name is a one-file change.

## 2. Core is Qt-free; Qt lives only in `ui/` and `app.py`

`core/` and `services/watcher.py` never import PySide6. This keeps the engine testable headlessly, makes the CLI a first-class citizen, and prevents the GUI from leaking into file-system logic. Imports point one way: UI -> core, never the reverse.

## 3. Frozen data models and a mutable plan

`FileEntry`, `Rule`, `SkippedItem`, `PlanOptions`, `PlanStats`, `RunResult` and `FailureInfo` are frozen slots dataclasses: they cross thread boundaries and must not be mutated by accident. `PlanItem` and `Plan` are intentionally mutable because the preview lets people deselect rows and change the destination of a row before running.

## 4. `cloud_placeholder` is a field, not a property

The scanner reads Windows file attributes once. Storing `cloud_placeholder` in `FileEntry` avoids re-statting every file and lets the planner refuse to hash OneDrive placeholders (which could trigger a network download).

## 5. Append-only JSONL journal with intent/done pairs

Each run owns one `.jsonl` file. A move is preceded by an `intent` record and followed by a `done` record. On startup, `recover_interrupted()` marks an intent whose source is gone and destination exists as done, so undo works after a crash. The journal is flushed after every record and fsynced periodically; a truncated last line is ignored by the tolerant reader. `skip` records are appended when a file changed after the preview so History shows why it was left alone. Undo ends with `undo_end`; a cancelled undo records `cancelled: true` instead of pretending the run was fully restored.

## 6. No overwrite anywhere

`safe_move` refuses an existing destination. `os.rename` on Windows already fails in that case; on POSIX there is a tiny TOCTOU window between the `lexists` check and `rename`, which we accept and document rather than write a platform-specific `renameat2` shim. The executor re-checks destinations immediately before each move and chooses `name (n)` instead.

## 7. `.ts` is Code & Data, not Videos

MPEG transport streams use `.ts`, but TypeScript is far more common in the folders this app targets. We map `.ts` to Code & Data and document the choice. Users can override it in the rules editor.

## 8. Longest-suffix matching

`matched_extension` checks compound suffixes (`.tar.gz`, `.tar.bz2`, `.tar.xz`, `.tar.zst`) from longest to shortest, so an archive lands in Archives rather than Archives via `.gz` by accident. Extension matching is case-insensitive and keeps the original case when naming.

## 9. Skip recent and unfinished files

The default minimum age is 5 seconds and known partial-download extensions (`.crdownload`, `.part`, `.opdownload`, ...) are skipped. Files whose size or mtime changed between preview and execution are skipped too. This avoids moving a file that is still being written.

## 10. Skipped rows are visible

The preview shows skipped files as disabled rows with a reason instead of hiding them. People asked "why did it not move this?" and the answer belongs in the UI.

## 11. System-tree block excludes the temp directory

`%LOCALAPPDATA%\Temp` is inside the Windows system tree, but pytest and many legitimate workflows organize scratch folders there. The safety guard therefore allows the temp tree while still blocking the Windows, Program Files, ProgramData and user-profile roots.

## 12. Settings are tolerant and atomic

Loading never raises because of a bad settings file: invalid values are coerced to defaults, invalid rules are dropped with a log warning, and a corrupt JSON file is copied to a timestamped `settings.corrupt-*.json` before defaults are used. Saving writes a temporary file, fsyncs it and uses `os.replace` for atomicity.

## 13. CLI exit codes

0 = success, 1 = partial success (some failures), 2 = usage or safety refusal, 3 = unexpected error. Scripts can rely on this.

## 14. Duplicates use a three-stage pipeline

Group by size, hash the first 64 KiB, then hash the full file only for prefix matches. Cloud placeholders are skipped so we never hydrate a file from the network. Hard links are collapsed by `(st_dev, st_ino)` so they are not reported as duplicates.

## 15. UI layout and theme

The window uses a left navigation rail and a content stack, not a tab bar: it scales better in Bangla and leaves room for the preview table. Colors come from a small palette module and follow the system light/dark preference unless the user pins a theme. The theme is stored in `settings.json` and applied before the window is shown to avoid a flash.

## 16. Translation approach

Translations are plain Python dictionaries in `ui/i18n.py` with an English fallback, loaded by a tiny `tr()` helper. No compiled `.qm` files and no Qt Linguist dependency means the app can be built with plain PyInstaller and translators can edit one file. Missing keys fall back to English rather than showing placeholders. Bangla uses a bundled system font fallback; labels are laid out with word wrap where needed and tested with the Bangla strings to avoid truncation.

## 17. Undo is journal-driven and idempotent

Undo replays only `done` records in reverse, never touches files TidyFolder did not move, refuses to overwrite a file that reappeared, and marks the journal with `undo_end`. A second undo is a no-op that reports `already_undone`. Created directories are removed with `os.rmdir` only if empty.

## 18. Portable mode

A `portable.flag` file next to the executable (or in the repository root during development) switches storage to `tidyfolder-data` beside it. `TIDYFOLDER_HOME` wins over portable mode for tests and advanced users.

## 19. Watch folders settle before acting

File system events are debounced per folder with a configurable settle time (default 10 s) and a queue, so a browser writing a `.crdownload` does not trigger a partially-moved file. The watcher runs in a background thread and hands work to the UI through a thread-safe queue; `services/watcher.py` has no Qt imports.

## 20. Packaging

PyInstaller `onedir` (not `onefile`) keeps start-up fast and avoids unpacking to a temporary directory, which also keeps Windows Defender and cloud sync happier. The executable is windowed (no console), uses a generated multi-size `.ico`, and ships the MIT license and a README. SHA-256 hashes of the built artifacts are recorded in the release notes.

## 21. Single instance through a local socket

A second launch does not open a second window. `app.py` owns a `QLocalServer` named
after `APP_ID`; a new process tries `QLocalSocket` first, sends `show`, and exits. The
running window is restored and raised. The socket is strictly local (`QLocalServer`),
not a network listener, so the offline promise holds. A stale socket file is cleaned up
by the server on the next start.

## 22. Settings save automatically; pages react to signals

There is no Save button. The Settings page writes through the same atomic
`save_settings()` used by the CLI after a 400 ms debounce, then emits `defaults_changed`,
`rules_changed`, `language_changed(message)` or `theme_changed(mode)`. `MainWindow` applies
the change immediately and restarts the watcher only when the watch signature actually
changed. A failed autostart write shows a localized warning but keeps the rest of the
settings, so a locked-down registry cannot break the page.

## 23. Every long action is a cancellable QThread

Scanning, executing, undo, duplicate hashing and duplicate actions each run in a
`QThread` with a `threading.Event`. Cancellation is cooperative: the worker stops at the
next file boundary and emits a `cancelled` signal, so the UI leaves the busy state even
when the engine returns early. The window keeps a reference to each worker until its
`finished` signal, then calls `deleteLater()`; nothing touches the file system on the GUI
thread.

## 24. Watch mode organizes the top level only

Automatic runs always scan with `include_subfolders=False`. Otherwise the folder watcher
would see files that TidyFolder itself just moved into `Images`, `PDFs`, and so on, and
would re-organize its own destinations. A manual scan can still include subfolders. The
watcher also collapses duplicate folders in its queue and runs one automatic job at a
time, so a burst of downloads becomes one tidy pass.

## 25. Duplicates keep one copy in place

Duplicate groups are shown with a strategy (keep newest, oldest, or shortest path). The
checkbox selection defaults to the copies, and **Select copies** re-applies the strategy
after the user edits the tree. Removing duplicates only uses the Recycle Bin through
`send2trash`; moving them targets a user-chosen folder and uses numbered names on
collision. Neither path unlinks a file, so a mistaken cleanup is still recoverable from
the Recycle Bin.
