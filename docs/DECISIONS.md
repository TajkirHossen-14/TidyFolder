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

Each run owns one `.jsonl` file. A move is preceded by an `intent` record and followed by a `done` record. On startup, `recover_interrupted()` marks an intent whose source is gone and destination exists as done, so undo works after a crash. The journal is flushed after every record and fsynced periodically; a truncated last line is ignored by the tolerant reader. `skip` records are appended when a file changed after the preview so History shows why it was left alone. Undo ends with `undo_end`; its `status` is `undone`, `failed` or `cancelled`, so a failed or cancelled attempt never pretends the run was fully restored.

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

The window uses a left navigation rail and a content stack, not a tab bar: it scales better as pages grow and leaves room for the preview table. Colors come from a small palette module and follow the system light/dark preference unless the user pins a theme. The theme is stored in `settings.json` and applied before the window is shown to avoid a flash.

## 16. One English dictionary behind a `tr()` helper

Every user-facing string lives in a plain Python dictionary in `ui/i18n.py` and is fetched through a tiny `tr()` helper. No compiled `.qm` files and no Qt Linguist dependency means the app builds with plain PyInstaller and copy can be edited in one file. The interface ships in English only; a missing key falls back to the key name so a gap is obvious in tests rather than silently blank. Labels are laid out with word wrap where needed and a test checks that no button or label text is clipped.

## 17. Undo is journal-driven and idempotent

Undo replays only `done` records in reverse, never touches files TidyFolder did not move, refuses to overwrite a file that reappeared, and marks the journal with `undo_end`. A `done` record whose organized path already has an `undo` record is skipped, so retrying after a failed or cancelled attempt never replays restored files. `undo_end` is written only when the attempt finishes, and its status is `undone`, `failed` or `cancelled`; a run counts as fully undone only when the status is `undone`. Failed, cancelled and interrupted attempts stay retryable from History and `undo --last`, while a truly finished undo is a no-op that reports `already_undone`. Older journals that marked every undo as `undone` are read with the same rule from their recorded `failed` and `cancelled` values. History keeps the organize counts (Moved, Skipped, Failed) separate from undo: the Status column reads `Undo failed` or `Undo cancelled`, and the Details panel lists the undo's restored, skipped and failed counts. Created directories are removed with `os.rmdir` only if empty.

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
`rules_changed` or `theme_changed(mode)`. `MainWindow` applies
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
\

## 26. The website is a hand-written static site

`website/` contains plain HTML, one stylesheet, one small script and local images. There is no framework, bundler, package manifest or build step, so Pages publishes the repository content as-is and a contributor can preview it with any static file server. This keeps the site as easy to audit as the desktop app and avoids a Node toolchain that the project does not otherwise need.

## 27. Pages publishes only `website/`

`.github/workflows/pages.yml` runs `tools/check_website.py`, uploads the `website/` directory as the Pages artifact and deploys it through the official Pages actions. Build output, tests, virtual environments and the packaging ZIP never enter the artifact. The workflow has not been exercised against a live Pages deployment; this limitation is stated in the website documentation rather than pretending the deployment was tested.

## 28. Relative URLs and canonical project URLs

All asset references are relative, including from `website/download/`, so the site works at both a project path such as `/TidyFolder/` and the root of a custom domain. Canonical and Open Graph values use the project origin `https://tajkirhossen-14.github.io/TidyFolder/` and repository `https://github.com/TajkirHossen-14/TidyFolder`. Those absolute metadata URLs, the sitemap and `robots.txt` must be changed together if the project moves; the checker fails if a page uses a root-absolute local asset.

## 29. Release hashes are measured, never invented

`release.json` and both download pages publish the launcher hash measured from the packaged `dist/TidyFolder/TidyFolder.exe` and the ZIP hash measured after `scripts/make_release.py` builds the archive. The initial page intentionally showed a null ZIP value rather than a made-up checksum; after the verified 1.0.0 build it shows the measured values. The page states that the build is unsigned, that a hash is not a signature, and that SmartScreen may warn. `signed` remains `false` until a real code-signing certificate is used.

## 30. A meta CSP, because Pages cannot set headers

GitHub Pages does not allow custom response headers, so the site uses a `<meta http-equiv="Content-Security-Policy">` policy in each page. It permits same-origin styles, scripts and images, permits inline JSON-LD with a hash, blocks framing and remote requests, and does not allow inline event handlers. The limitation (meta CSP cannot cover every directive a header can) is accepted rather than adding a third-party proxy or server.

## 31. A single English site tree

The site is one English tree with one URL per page. There is no language switch, no `hreflang` set and no second page tree to keep in sync, so a copy edit lands in exactly one place and cannot drift. The theme preference is the only thing stored in `localStorage`; no personal data is collected. `tools/check_website.py` fails the build if any Bengali text, `hreflang` link or language-switch markup ever returns.

## 32. Screenshots come from the real application

`scripts/make_screenshots.py` starts the real `MainWindow` offscreen against a seeded demo folder, switches the theme through the application, and captures PNG plus WebP files. The gallery therefore shows the product people actually download. Marketing-style mockups, stock photos and fabricated app windows are not used.

## 33. No analytics, cookies, remote fonts or third-party scripts

The site collects nothing. There is no analytics tag, no CDN, no font CDN, no embedded video and no cookie banner, because there are no cookies. Manrope is a self-hosted WOFF2 file under `assets/fonts/` with its SIL OFL 1.1 licence; the only stored value is the visitor's light/dark preference. This matches the desktop app's offline promise while giving the text a modern, consistent voice.
