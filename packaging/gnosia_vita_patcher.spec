# PyInstaller spec used by build_windows.ps1.
# One-file executable: the patcher, Tkinter and kit.zip
# (engine source, port scripts and tools; no game content).
import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
KIT = ROOT / "vita_patcher" / "kit.zip"
if not KIT.is_file():
    raise SystemExit(f"Missing {KIT}: make it with packaging/build_kit.py first")

analysis = Analysis(
    [str(Path(SPECPATH) / "gnosia_vita_patcher.py")],
    pathex=[str(ROOT)],
    datas=[(str(KIT), "vita_patcher"), (str(ROOT / "vita_patcher" / "wheels.json"), "vita_patcher")],
    hiddenimports=["vita_patcher.gui", "vita_patcher.saves", "vita_patcher.build", "vita_patcher.toolchain"],
    excludes=["unittest", "pydoc", "test"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="GnosiaVitaPatcher",
    console=False,
    upx=False,
)
