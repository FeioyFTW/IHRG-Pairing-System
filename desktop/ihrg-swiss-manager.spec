# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build of the IHRG Swiss Manager desktop app. Run build-windows.ps1 or build-mac.sh
# (they call PyInstaller with this file).
#   Windows: dist/IHRG Swiss Manager.exe        (one file)
#   macOS:   dist/IHRG Swiss Manager.app        (app bundle)
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

HERE = Path(SPECPATH)
ROOT = HERE.parent
APP_NAME = "IHRG Swiss Manager"
# The header logo (two rectangles); redraw with make_icon.py if the logo changes.
ICON_WIN = str(HERE / "icon.ico")
ICON_MAC = str(HERE / "icon.icns")

datas = [
    (str(ROOT / "app" / "pages"), "app/pages"),
    (str(HERE / "ihrg-swiss-manager.marker"), "."),
]

# uvicorn loads its protocol and loop modules by name, so PyInstaller can't see them.
hiddenimports = collect_submodules("uvicorn") + ["app.main", "app.engine.tiebreaks", "app.engine.dutch_swiss"]

excludes = ["tkinter", "pytest", "IPython", "numpy", "scipy", "pandas", "matplotlib", "PIL",
            "lxml", "pygraphviz", "pydot", "sympy", "uvloop", "httptools", "watchfiles",
            "websockets", "wsproto"]

a = Analysis(
    [str(HERE / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=APP_NAME,
        debug=False,
        strip=False,
        upx=False,
        console=False,
        argv_emulation=False,
    )
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP_NAME)
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=ICON_MAC,
        bundle_identifier="org.ihrg.swiss-manager",
        info_plist={
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": "1.0.0",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=APP_NAME,
        debug=False,
        strip=False,
        upx=False,                # UPX-packed .exe files trip antivirus programs more often
        console=False,            # no black console window
        runtime_tmpdir=None,
        icon=ICON_WIN,
    )
