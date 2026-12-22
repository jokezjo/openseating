# PyInstaller recipe: gui.py + Python + all libraries -> one folder dist/Sitzordnung/
# (Sitzordnung.exe on Windows). The model is NOT inside: the installer downloads it.
# Build from the repository root:  uv run --group build pyinstaller packaging/sitzordnung.spec
from PyInstaller.utils.hooks import collect_dynamic_libs

a = Analysis(
    ["../gui.py"],
    pathex=[".."],
    binaries=collect_dynamic_libs("llama_cpp"),  # llama.cpp's own .dll/.so files
    excludes=["pytest", "tkinter", "matplotlib"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Sitzordnung", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Sitzordnung")
