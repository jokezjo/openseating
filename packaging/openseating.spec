# PyInstaller recipe: gui.py + Python + all libraries -> one folder dist/OpenSeating/
# (OpenSeating.exe on Windows), on macOS also dist/OpenSeating.app. The model is NOT inside:
# the Windows installer downloads it, on macOS the program does on its first start.
# Build from the repository root:  uv run --group build pyinstaller packaging/openseating.spec
import os
import sys

from PyInstaller.utils.hooks import collect_dynamic_libs

a = Analysis(
    ["../gui.py"],
    pathex=[".."],
    binaries=collect_dynamic_libs("llama_cpp"),  # llama.cpp's own .dll/.so files
    excludes=["pytest", "tkinter", "matplotlib"],
    datas=[("icon/app.png", "icon")],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="OpenSeating", console=False, icon="icon/app.ico")
coll = COLLECT(exe, a.binaries, a.datas, name="OpenSeating")
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="OpenSeating.app",
        icon="icon/app.icns",
        bundle_identifier="io.github.jokezjo.openseating",
        version=os.environ.get("APP_VERSION", "0.0.0"),
        info_plist={"LSMinimumSystemVersion": "14.0"},  # what PySide6 needs
    )
