#!/usr/bin/env python3
"""Static checks for the TidyFolder website.

Runs with the Python standard library only. It verifies the promises the site
makes to its visitors: no third-party assets, no inline JavaScript, relative
links that resolve, bilingual parity, honest download disclosures and WCAG AA
contrast for the core theme colours.

Usage:
    python tools/check_website.py [--root website]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

EXTERNAL = ("http://", "https://", "//", "mailto:", "tel:", "data:")
PASS: list[str] = []
FAIL: list[str] = []


def ok(message: str) -> None:
    PASS.append(message)


def fail(message: str) -> None:
    FAIL.append(message)


class Page(HTMLParser):
    def __init__(self, path: Path) -> None:
        super().__init__(convert_charrefs=True)
        self.path = path
        self.lang = ""
        self.title = ""
        self.description = ""
        self.canonical = ""
        self.alternates: list[tuple[str, str]] = []
        self.og: dict[str, str] = {}
        self.ids: list[str] = []
        self.images: list[dict[str, str]] = []
        self.links: list[dict[str, str]] = []
        self.scripts: list[dict[str, str | None]] = []
        self.inline_scripts: list[str] = []
        self.event_handlers: list[str] = []
        self.headings: list[tuple[str, str]] = []
        self.sections: list[str] = []
        self.jsonld = 0
        self._in_title = False
        self._in_script = False
        self._script_attrs: dict[str, str] = {}
        self._script_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key.lower(): (value or "") for key, value in attrs}
        if tag == "html":
            self.lang = data.get("lang", "")
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = data.get("name", "").lower()
            prop = data.get("property", "").lower()
            if name == "description":
                self.description = data.get("content", "")
            if prop.startswith("og:"):
                self.og[prop] = data.get("content", "")
        elif tag == "link":
            rel = data.get("rel", "").lower().split()
            if "canonical" in rel:
                self.canonical = data.get("href", "")
            if "alternate" in rel and data.get("hreflang"):
                self.alternates.append((data["hreflang"], data.get("href", "")))
            if any(item in rel for item in ("stylesheet", "icon", "manifest", "apple-touch-icon", "preload")):
                self.links.append({"rel": "asset", "href": data.get("href", "")})
        elif tag == "img":
            self.images.append(data)
            self.links.append({"rel": "asset", "href": data.get("src", "")})
        elif tag == "a":
            if data.get("href"):
                self.links.append({"rel": "anchor", "href": data["href"]})
        elif tag == "script":
            self.scripts.append(data)
            if data.get("src"):
                self.links.append({"rel": "asset", "href": data["src"]})
            self._in_script = True
            self._script_attrs = data
            self._script_text = []
            if data.get("type", "") == "application/ld+json":
                self.jsonld += 1
        elif tag == "section":
            if data.get("id"):
                self.sections.append(data["id"])
        elif tag in ("h1", "h2", "h3"):
            self.headings.append((tag, ""))
            self._in_title = False
        if data.get("id"):
            self.ids.append(data["id"])
        for key in data:
            if key.startswith("on"):
                self.event_handlers.append(f"{self.path}: <{tag} {key}>")


    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_script:
            self._in_script = False
            is_json = self._script_attrs.get("type", "") == "application/ld+json"
            src = self._script_attrs.get("src")
            text = "".join(self._script_text).strip()
            if not is_json and not src and text:
                self.inline_scripts.append(text[:80])
            if is_json and text:
                try:
                    json.loads(text)
                except json.JSONDecodeError as exc:
                    fail(f"{self.path.name}: JSON-LD is not valid JSON ({exc})")

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._in_script:
            self._script_text.append(data)


def local_target(root: Path, page: Path, href: str) -> Path | None:
    if not href or href.startswith("#") or href.startswith(EXTERNAL):
        return None
    parts = urlsplit(href)
    if not parts.path:
        return None
    raw = unquote(parts.path)
    if raw.startswith("/"):
        return Path("__root__")
    target = (page.parent / raw).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return Path("__outside__")
    return target


def check_pages(root: Path) -> dict[str, Page]:
    files = sorted(root.rglob("*.html"))
    expected = {
        "index.html",
        "download/index.html",
        "bn/index.html",
        "bn/download/index.html",
        "404.html",
    }
    found = {path.relative_to(root).as_posix() for path in files}
    for missing in sorted(expected - found):
        fail(f"missing page: {missing}")
    for extra in sorted(found - expected):
        fail(f"unexpected page outside the plan: {extra}")
    if not FAIL:
        ok(f"pages present ({len(found)})")

    pages: dict[str, Page] = {}
    for path in files:
        parser = Page(path)
        parser.feed(path.read_text(encoding="utf-8"))
        pages[path.relative_to(root).as_posix()] = parser

        if not parser.lang:
            fail(f"{path.name}: <html lang> is missing")
        if not parser.title.strip():
            fail(f"{path.name}: <title> is empty")
        if not parser.description:
            fail(f"{path.name}: meta description is missing")
        if path.name != "404.html":
            if not parser.canonical.startswith("https://"):
                fail(f"{path.name}: canonical URL is missing")
            if not parser.og.get("og:image"):
                fail(f"{path.name}: OG image is missing")
            relative = path.relative_to(root).as_posix()
            if relative in ("index.html", "bn/index.html") and not parser.jsonld:
                fail(f"{relative}: JSON-LD block is missing")
        if len(parser.ids) != len(set(parser.ids)):
            duplicates = sorted({item for item in parser.ids if parser.ids.count(item) > 1})
            fail(f"{path.name}: duplicate id(s): {duplicates}")
        h1 = [heading for heading in parser.headings if heading[0] == "h1"]
        if len(h1) != 1:
            fail(f"{path.name}: expected exactly one <h1>, found {len(h1)}")
        if parser.inline_scripts:
            fail(f"{path.name}: inline JavaScript found")
        if parser.event_handlers:
            fail(f"{path.name}: inline event handler(s): {parser.event_handlers[:3]}")

    if not [item for item in FAIL if "inline" in item]:
        ok("no inline JavaScript or inline event handlers")
    return pages


def check_links(root: Path, pages: dict[str, Page]) -> None:
    broken: list[str] = []
    for name, page in pages.items():
        page_path = root / name
        for link in page.links:
            href = link.get("href", "")
            if not href:
                continue
            target = local_target(root, page_path, href)
            if target is None:
                continue
            if target == Path("__root__"):
                broken.append(f"{name}: root-absolute path {href!r} breaks on GitHub Pages")
                continue
            if target.name == "__outside__":
                broken.append(f"{name}: link escapes website/: {href!r}")
                continue
            if not target.exists():
                broken.append(f"{name}: {href!r} -> {target.relative_to(root)} does not exist")
    if broken:
        for item in broken:
            fail(f"broken local reference: {item}")
    else:
        ok("every local link, script and image resolves")


def check_third_party(root: Path, pages: dict[str, Page]) -> None:
    offenders: list[str] = []
    for name, page in pages.items():
        for image in page.images:
            src = image.get("src", "")
            if src.startswith(EXTERNAL):
                offenders.append(f"{name}: remote image {src}")
        for script in page.scripts:
            src = script.get("src")
            if src and str(src).startswith(EXTERNAL):
                offenders.append(f"{name}: remote script {src}")
        for link in page.links:
            if link.get("rel") != "asset":
                continue
            href = link.get("href", "")
            if href.startswith(EXTERNAL):
                offenders.append(f"{name}: remote asset {href}")
    for css in root.rglob("*.css"):
        text = css.read_text(encoding="utf-8")
        if "@import" in text:
            offenders.append(f"{css.name}: @import is not allowed")
        for match in re.finditer(r"url\(\s*['\"]?([^)'\"]+)", text):
            value = match.group(1).strip()
            if value.startswith(EXTERNAL) or value.startswith("/"):
                offenders.append(f"{css.name}: external or root-absolute url({value})")
    if offenders:
        for item in offenders:
            fail(f"third-party or root-absolute asset: {item}")
    else:
        ok("no third-party or root-absolute assets")


def check_images(root: Path, pages: dict[str, Page]) -> None:
    problems: list[str] = []
    for name, page in pages.items():
        for image in page.images:
            src = image.get("src", "")
            if not image.get("width") or not image.get("height"):
                problems.append(f"{name}: {src} has no intrinsic width/height")
            if "alt" not in image:
                problems.append(f"{name}: {src} has no alt attribute (use alt=\"\" if decorative)")
            if image.get("alt", "") and len(image["alt"]) < 8:
                problems.append(f"{name}: alt text is too short for {src}")
        for figure in re.findall(r"<figcaption[^>]*>(.*?)</figcaption>", (root / name).read_text(encoding="utf-8"), re.S):
            if not re.sub(r"<[^>]+>", "", figure).strip():
                problems.append(f"{name}: empty figcaption")
    if problems:
        for item in problems:
            fail(item)
    else:
        ok("images have dimensions and meaningful alt text")


def check_bilingual(pages: dict[str, Page]) -> None:
    pairs = [("index.html", "bn/index.html"), ("download/index.html", "bn/download/index.html")]
    for english, bengali in pairs:
        if english not in pages or bengali not in pages:
            continue
        en, bn = pages[english], pages[bengali]
        if en.lang != "en" or bn.lang != "bn":
            fail(f"language attributes are wrong for {english} / {bengali}")
        if set(en.sections) != set(bn.sections):
            fail(f"section ids differ between {english} and {bengali}")
        if len(en.images) != len(bn.images):
            fail(f"image count differs between {english} and {bengali}")
        if len(en.headings) != len(bn.headings):
            fail(f"heading count differs between {english} and {bengali}")
        en_alt = dict(en.alternates)
        bn_alt = dict(bn.alternates)
        if "en" not in en_alt or "bn" not in en_alt or "x-default" not in en_alt:
            fail(f"{english}: hreflang set is incomplete")
        if en_alt.get("bn") != bn.canonical or bn_alt.get("en") != en.canonical:
            fail(f"hreflang targets do not match the canonical URLs ({english})")
    if not [item for item in FAIL if "differs" in item or "hreflang" in item]:
        ok("bilingual pages mirror structure and hreflang")


def relative_luminance(colour: str) -> float:
    value = colour.lstrip("#")
    if len(value) == 3:
        value = "".join(char * 2 for char in value)
    channels = [int(value[index : index + 2], 16) / 255 for index in (0, 2, 4)]

    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: str, second: str) -> float:
    left, right = relative_luminance(first), relative_luminance(second)
    lighter, darker = max(left, right), min(left, right)
    return (lighter + 0.05) / (darker + 0.05)


def theme_tokens(css: str, selector: str) -> dict[str, str]:
    pattern = re.escape(selector) + r"\s*\{(.*?)\}"
    match = re.search(pattern, css, re.S)
    if not match:
        return {}
    return dict(re.findall(r"--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,6})", match.group(1)))


def check_contrast(root: Path) -> None:
    css = (root / "assets/css/site.css").read_text(encoding="utf-8")
    themes = {"light": theme_tokens(css, ":root"), "dark": theme_tokens(css, ':root[data-theme="dark"]')}
    pairs = [
        ("text", "bg"),
        ("muted", "bg"),
        ("muted", "bg-elev"),
        ("muted-2", "bg"),
        ("accent", "bg"),
        ("accent-ink", "accent"),
    ]
    problems: list[str] = []
    for theme, tokens in themes.items():
        for foreground, background in pairs:
            if foreground not in tokens or background not in tokens:
                problems.append(f"{theme}: missing --{foreground} or --{background}")
                continue
            ratio = contrast(tokens[foreground], tokens[background])
            if ratio < 4.5:
                problems.append(f"{theme}: --{foreground} on --{background} is {ratio:.2f}:1")
    if problems:
        for item in problems:
            fail(f"contrast: {item}")
    else:
        ok("core theme colours meet WCAG AA (4.5:1)")


def check_honesty(root: Path) -> None:
    problems: list[str] = []
    for relative in ("download/index.html", "bn/download/index.html"):
        text = (root / relative).read_text(encoding="utf-8")
        lowered = text.lower()
        if "sha-256" not in lowered:
            problems.append(f"{relative}: SHA-256 verification is not explained")
        if not any(word in lowered for word in ("unsigned", "not code-signed", "আনসাইনড", "কোড সাইন নেই")):
            problems.append(f"{relative}: unsigned build is not disclosed")
        if "releases/latest" not in text:
            problems.append(f"{relative}: no link to published releases")
        if "downloads/TidyFolder-windows-x64.zip" not in text:
            problems.append(f"{relative}: no site-hosted ZIP download")
        if "TidyFolder-windows-x64.zip.sha256" not in text:
            problems.append(f"{relative}: no checksum file download")
        if "do not bypass" not in lowered and "এড়িয়ে যাবেন না" not in text:
            problems.append(f"{relative}: missing safe SmartScreen guidance")
    for relative in ("index.html", "bn/index.html"):
        text = (root / relative).read_text(encoding="utf-8")
        if "SmartScreen" not in text:
            problems.append(f"{relative}: landing page hides the SmartScreen caveat")
    for relative in ("index.html", "bn/index.html"):
        text = (root / relative).read_text(encoding="utf-8")
        if re.search(r"trusted by \d|loved by \d|\d+[km]?\+? (users|downloads)|testimonial", text, re.I):
            problems.append(f"{relative}: contains an unverifiable popularity claim")
    if problems:
        for item in problems:
            fail(item)
    else:
        ok("download disclosures are honest and complete")


def check_downloads(root: Path) -> None:
    path = root / "assets/data/release.json"
    try:
        assets = json.loads(path.read_text(encoding="utf-8")).get("assets") or []
        name = str(assets[0]["file"])
        expected_size = int(assets[0]["size_bytes"])
        expected_hash = str(assets[0]["sha256"]).upper()
        checksum_name = str(assets[0]["sha256_file"])
    except (OSError, json.JSONDecodeError, IndexError, KeyError, TypeError, ValueError) as exc:
        fail(f"downloads: release.json cannot describe the site copy ({exc})")
        return
    archive = root / "downloads" / name
    if not archive.is_file():
        fail(f"downloads: website/downloads/{name} is missing")
        return
    problems: list[str] = []
    size = archive.stat().st_size
    if size != expected_size:
        problems.append(f"{name} is {size} bytes, release.json says {expected_size}")
    checksum_file = root / "downloads" / checksum_name
    try:
        published = checksum_file.read_text(encoding="ascii").split()
    except OSError:
        published = []
    if not published or published[0].upper() != expected_hash:
        problems.append(f"{checksum_name} does not repeat the release.json SHA-256")
    elif len(published) > 1 and published[1] != name:
        problems.append(f"{checksum_name} names {published[1]} instead of {name}")
    if problems:
        for item in problems:
            fail(f"downloads: {item}")
    else:
        ok(f"site-hosted {name} matches its published size and SHA-256")


def check_release_json(root: Path) -> None:
    path = root / "assets/data/release.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"release.json is unreadable: {exc}")
        return
    assets = data.get("assets")
    if not isinstance(assets, list) or not assets:
        fail("release.json has no assets")
        return
    windows = assets[0]
    if windows.get("signed") is not False:
        fail("release.json must not claim the unsigned build is signed")
    exe_hash = str(windows.get("exe_sha256") or "")
    if not re.fullmatch(r"[A-Fa-f0-9]{64}", exe_hash):
        fail("release.json must contain the measured 64-character exe hash")
    zip_hash = windows.get("sha256")
    if zip_hash is not None and not re.fullmatch(r"[A-Fa-f0-9]{64}", str(zip_hash)):
        fail("release.json zip hash is malformed")
    ok("release.json states signed=false and carries a real launcher hash")


def check_sitemap(root: Path) -> None:
    sitemap = (root / "sitemap.xml").read_text(encoding="utf-8")
    for page in ("/", "/download/", "/bn/", "/bn/download/"):
        if f"https://tajkirhossen-14.github.io/TidyFolder{page}" not in sitemap:
            fail(f"sitemap is missing {page}")
    if "sitemap.xml" not in (root / "robots.txt").read_text(encoding="utf-8"):
        fail("robots.txt does not point at the sitemap")
    if not FAIL:
        ok("sitemap and robots.txt cover all public pages")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="website", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if not (root / "index.html").exists():
        print(f"FAIL  {root} does not look like the website root")
        return 1

    pages = check_pages(root)
    check_links(root, pages)
    check_third_party(root, pages)
    check_images(root, pages)
    check_bilingual(pages)
    check_contrast(root)
    check_honesty(root)
    check_release_json(root)
    check_downloads(root)
    check_sitemap(root)

    for message in PASS:
        print(f"PASS  {message}")
    for message in FAIL:
        print(f"FAIL  {message}")
    print(f"\n{len(PASS)} checks passed, {len(FAIL)} failed.")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
