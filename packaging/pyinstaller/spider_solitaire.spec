# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys


ROOT = Path(SPECPATH).resolve()
while not (ROOT / "main.py").exists() and ROOT.parent != ROOT:
    ROOT = ROOT.parent
if not (ROOT / "main.py").exists():
    raise RuntimeError("Could not locate project root from SPECPATH")
FONT_DIR = ROOT / "assets" / "fonts"

datas = [
    (str(ROOT / "assets" / "icon.png"), "assets"),
    (str(FONT_DIR / "NotoSansCJKsc-Regular.otf"), "assets/fonts"),
    (str(FONT_DIR / "DejaVuSans.ttf"), "assets/fonts"),
    (str(FONT_DIR / "OFL.txt"), "assets/fonts"),
    (str(FONT_DIR / "DejaVu-LICENSE.txt"), "assets/fonts"),
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=["spider_core", "spider_ui", "spider_solver"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "spider_solitaire"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SpiderSolitaire",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=(
        str(ROOT / "assets" / "icon.ico")
        if sys.platform == "win32" else None
    ),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="SpiderSolitaire",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Spider Solitaire.app",
        icon=None,
        bundle_identifier="org.yangbx.spidersolitaire",
        info_plist={
            "CFBundleDisplayName": "蜘蛛纸牌",
            "NSHighResolutionCapable": True,
        },
    )
