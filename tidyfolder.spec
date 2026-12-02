# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for TidyFolder (onedir, windowed).

Build with::

    .\.venv\Scripts\python -m PyInstaller tidyfolder.spec

The result is ``dist/TidyFolder/TidyFolder.exe``.  Keep the whole folder
together; ``onedir`` starts faster than ``onefile`` and does not unpack to
%TEMP% on every launch.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
ASSETS = ROOT / "src" / "tidyfolder" / "assets"

hiddenimports = collect_submodules("watchdog") + collect_submodules("send2trash")

a = Analysis(
    [str(ROOT / "src" / "tidyfolder" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(ASSETS / "icon.png"), "tidyfolder/assets"),
        (str(ASSETS / "icon.ico"), "tidyfolder/assets"),
        (str(ROOT / "LICENSE"), "."),
        (str(ROOT / "README.md"), "."),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TidyFolder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ASSETS / "icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TidyFolder",
)
