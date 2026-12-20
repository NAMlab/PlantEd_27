# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build of the desktop game (client and simulation server in one program).
# Build with:  uv run --group build python tools/build_windows.py
# Output: dist/PlantEd/PlantEd.exe (a folder, zipped by the build script).
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

datas, binaries, hiddenimports = [], [], []
# Game data: model, weather, images, sounds, texts. Tests and caches are left out.
datas += collect_data_files("PlantEd", excludes=["**/tests/**", "**/__pycache__/**"])
hiddenimports += ["PlantEd.server.server", "PlantEd.client.game"]
# Packages that load files, plug-ins or their own version at run time.
for package in ["cobra", "optlang", "libsbml", "swiglpk", "highspy", "depinfo"]:
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
for package in ["cobra", "optlang", "python-libsbml", "highspy", "depinfo", "pygame"]:
    datas += copy_metadata(package)

a = Analysis(
    [str(SRC / "PlantEd" / "client" / "start.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "tkinter", "IPython", "PlantEd.tests"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PlantEd",
    icon=None,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="PlantEd")
