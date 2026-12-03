#!/usr/bin/env python3
r"""Build the Windows release archive and refresh the website release data.

The PyInstaller output is packaged exactly as shipped: the whole
``dist/TidyFolder`` folder zipped under a top-level ``TidyFolder/`` directory.
The archive is written to ``release/`` (gitignored) and a copy is published
to ``website/downloads/``, which is the file the website offers and the GitHub
Pages workflow deploys.

Run after a clean build::

    .\.venv\Scripts\python -m PyInstaller --noconfirm --clean tidyfolder.spec
    .\.venv\Scripts\python scripts\make_release.py --version 1.0.0

Then publish the files with GitHub CLI (or the web UI)::

    gh release create v1.0.0 release/TidyFolder-windows-x64.zip \
        release/TidyFolder-windows-x64.zip.sha256 --title "TidyFolder 1.0.0"

This script never uploads anything and never claims the build is signed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE_NAME = "TidyFolder.exe"
ASSET_NAME = "TidyFolder-windows-x64.zip"
JSON_PATH = ROOT / "website" / "assets" / "data" / "release.json"
DOWNLOAD_DIR = ROOT / "website" / "downloads"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def build_archive(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_dir():
                continue
            relative = path.relative_to(source)
            archive.write(path, Path("TidyFolder") / relative)


def update_release_json(version: str, released: str, exe_hash: str, zip_hash: str, size: int) -> None:
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    data["version"] = version
    data["released"] = released
    assets = data.get("assets") or []
    if len(assets) != 1:
        raise SystemExit("release.json must contain exactly one Windows asset")
    assets[0].update(
        {
            "file": ASSET_NAME,
            "sha256": zip_hash,
            "sha256_file": f"{ASSET_NAME}.sha256",
            "exe_sha256": exe_hash,
            "size_bytes": size,
            "signed": False,
        }
    )
    JSON_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def update_download_pages(exe_hash: str, zip_hash: str) -> None:
    for relative in ("website/download/index.html", "website/bn/download/index.html"):
        path = ROOT / relative
        text = path.read_text(encoding="utf-8")
        for element_id, digest in (("zip-hash", zip_hash), ("exe-hash", exe_hash)):
            text, attr_count = re.subn(
                rf'(id="{element_id}"[^>]*data-hash=")[0-9A-F]{{64}}(")',
                rf"\g<1>{digest}\g<2>",
                text,
            )
            text, body_count = re.subn(
                rf'(id="{element_id}"[^>]*>)[0-9A-F]{{64}}(?=</div>)',
                rf"\g<1>{digest}",
                text,
            )
            if attr_count != 1 or body_count != 1:
                raise SystemExit(f"{relative}: expected one #{element_id} hash block")
        path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, help="release version, e.g. 1.0.0")
    parser.add_argument("--released", help="release date YYYY-MM-DD (default: today)")
    parser.add_argument("--source", type=Path, default=ROOT / "dist" / "TidyFolder")
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    args = parser.parse_args()

    source = args.source.resolve()
    exe = source / EXE_NAME
    if not exe.is_file():
        print(f"error: packaged launcher not found: {exe}", file=sys.stderr)
        print("build it first: python -m PyInstaller --noconfirm --clean tidyfolder.spec", file=sys.stderr)
        return 1

    released = args.released or __import__("datetime").date.today().isoformat()
    destination = (args.output / ASSET_NAME).resolve()
    build_archive(source, destination)
    exe_hash = sha256_file(exe)
    zip_hash = sha256_file(destination)
    size = destination.stat().st_size
    checksum_file = destination.with_name(destination.name + ".sha256")
    checksum_file.write_text(f"{zip_hash}  {ASSET_NAME}\n", encoding="ascii")
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    published = DOWNLOAD_DIR / ASSET_NAME
    shutil.copyfile(destination, published)
    shutil.copyfile(checksum_file, DOWNLOAD_DIR / checksum_file.name)
    update_release_json(args.version, released, exe_hash, zip_hash, size)
    update_download_pages(exe_hash, zip_hash)

    print(f"archive   {destination} ({size:,} bytes)")
    print(f"sha256    {zip_hash}")
    print(f"exe hash  {exe_hash}")
    print(f"checksum  {checksum_file}")
    print(f"site copy {published} ({published.stat().st_size:,} bytes)")
    print(f"website   {JSON_PATH.relative_to(ROOT)} updated")
    print("")
    print("Publish with:")
    print(f'  gh release create v{args.version} "{destination}" "{checksum_file}" --title "TidyFolder {args.version}"')
    print("Commit website/downloads/ and the website JSON together so the site")
    print("serves the same build the release and the hashes describe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
