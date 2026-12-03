# Website

The landing and download site for TidyFolder is a small static site in [`website/`](../website). It has no build step, no framework, no bundler, no npm dependencies and no third-party requests. Everything is hand-written HTML, CSS and vanilla JavaScript.

## Pages

| Path | Purpose |
| --- | --- |
| `website/index.html` | English landing page |
| `website/bn/index.html` | Bangla landing page |
| `website/download/index.html` | English download, install and verification guide |
| `website/bn/download/index.html` | Bangla download, install and verification guide |
| `website/404.html` | Bilingual-light not-found page |
| `website/assets/data/release.json` | Version, release date, asset name, sizes and SHA-256 values |
| `website/assets/screenshots/` | Real screenshots produced from the packaged application |
| `website/downloads/` | Generated local copy of the ZIP and its `.sha256` (gitignored); the Pages workflow fetches the same release assets during deploy |

Canonical and `hreflang` URLs use the project location `https://tajkirhossen-14.github.io/TidyFolder/` and point to the repository `https://github.com/TajkirHossen-14/TidyFolder`. Update those URLs, `website/sitemap.xml`, `website/robots.txt` and the JSON-LD in both landing pages if the repository owner or Pages domain changes.

## Local preview

Serve the folder over HTTP so relative links behave exactly as they will on GitHub Pages:

```powershell
.\.venv\Scripts\python -m http.server 8765 --bind 127.0.0.1 --directory website
```

Then open `http://127.0.0.1:8765/index.html`. Opening `website/index.html` from disk also works, but a local server is closer to production.

## Checks

```powershell
.\.venv\Scripts\python tools\check_website.py
.\.venv\Scripts\python scripts\make_screenshots.py
```

`tools/check_website.py` uses only the standard library. It checks that all five pages exist, every local link and image resolves, no third-party or root-absolute asset is referenced, images have dimensions and alt text, the English and Bangla pages mirror each other with reciprocal `hreflang` links, the theme token pairs reach WCAG AA 4.5:1 contrast, the unsigned-build and SHA-256 disclosures are present, `release.json` carries a real launcher hash with `signed: false`, both download pages offer the site-hosted ZIP and checksum, `website/downloads/` matches the size and SHA-256 in `release.json`, and `sitemap.xml`/`robots.txt` cover every public page.

`scripts/make_screenshots.py` launches the packaged `dist\TidyFolder\TidyFolder.exe` offscreen against a demo folder and writes both PNG and WebP versions. It never fabricates a screenshot; rerun it after a UI change so the gallery matches the application.

## Deploying to GitHub Pages

The workflow in [`.github/workflows/pages.yml`](../.github/workflows/pages.yml) runs the website checker, uploads **only** `website/` as the Pages artifact, and deploys it. To use it:

1. Push the repository to GitHub.
2. In **Settings → Pages**, set **Source** to **GitHub Actions**.
3. Push a change under `website/`, or run the **Pages** workflow manually.

No virtual environment or test output is published. The only binary in the artifact is the release ZIP in `website/downloads/`, which the download pages offer directly. The workflow downloads the release assets before it deploys, so the site never ships a dead download link: a deploy fails when the `v<version>` release named in `release.json` or its `TidyFolder-windows-x64.zip*` assets are missing. The workflow has not yet been executed on GitHub; the local checks above are the verified part.

## Releasing

Build first, then package the shipped folder and refresh the hashes on the download pages:

```powershell
.\.venv\Scripts\python -m PyInstaller --noconfirm --clean tidyfolder.spec
.\.venv\Scripts\python scripts\make_release.py --version 1.0.0 --released 2026-12-02
\.venv\Scripts\python tools\check_website.py
gh release create v1.0.0 release\TidyFolder-windows-x64.zip release\TidyFolder-windows-x64.zip.sha256 --title "TidyFolder 1.0.0"
```

`make_release.py` writes the archive to `release/`, which is gitignored, and copies the ZIP and its sha256sum-compatible `.sha256` file into `website/downloads/`, the copy the site serves and the Pages workflow publishes. It also updates `website/assets/data/release.json` and replaces the ZIP and launcher hash blocks in both download pages. Both files in `website/downloads/` are gitignored: they exist for local previews and for `tools/check_website.py`. The Pages workflow downloads the ZIP and checksum from this release and places them there before running the checker, so the artifact always holds a working link. Commit `release.json` and the two updated download pages, then publish the release; its `published` event redeploys the site with the new asset.

The download button uses a relative link into `website/downloads/`, so it works on Pages, in offline previews and under the `/TidyFolder/` project path. The GitHub release stays linked as the cross-check the checksum refers to. A checksum is not a signature: the page says so explicitly, discloses that the build is not code-signed, and explains the SmartScreen warning. Do not replace those statements with a publisher claim unless a signed build actually exists.

## Constraints and accessibility

- All asset URLs are relative. Never add a path beginning with `/assets/...`; the site must keep working under the `/TidyFolder/` project path.
- The only inline script is the `application/ld+json` block on the two landing pages. All behaviour lives in `assets/js/site.js`.
- The theme toggle and copy buttons are progressive enhancement. Reading, navigation, downloads, the FAQ and the SHA-256 text all work with JavaScript disabled.
- Below 900 px the header collapses to a native `<details>` drawer. It carries the page links with icons plus the theme toggle and language switch, so the mobile header only needs the brand, the menu and no duplicate controls. The draw-in is CSS; JavaScript only closes the drawer on outside click, Escape or link selection and adds the matching close animation.
- A meta Content-Security-Policy is used because GitHub Pages cannot set response headers. It allows the page's own CSS, JS and images and blocks external connections.
- The Bangla pages are complete translations, not placeholders. Keep the two languages in sync, including `hreflang` and the language switch.
- Do not add analytics, cookies, iframes, chat widgets or remote screenshots. Typography is self-hosted from `assets/fonts/` (Manrope for Latin, Hind Siliguri for Bangla, both SIL OFL 1.1); do not switch to Google Fonts or any other font CDN. The app's offline promise is repeated on the site, so the site itself must also make no third-party requests.
