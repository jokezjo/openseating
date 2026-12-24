"""App settings (language, custom model) and where the program's files live.

Settings are one small JSON file in the user's config folder:
  Windows: %APPDATA%\\OpenSeating\\settings.json
  Linux:   ~/.config/openseating/settings.json   (or $XDG_CONFIG_HOME)
  macOS:   ~/Library/Application Support/OpenSeating/settings.json
On macOS the default model lies there too (in models/). Uninstalling deletes that folder, so nothing is left behind.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

APP = "OpenSeating"
MODEL_FILE = "Qwen3.5-4B-Q4_K_M.gguf"
DOCS_URL = "https://github.com/jokezjo/OpenSeating/tree/main/docs"
REPO_URL = "https://github.com/jokezjo/OpenSeating"
DEFAULTS = {"language": "en", "model": None}  # model: path to a custom .gguf, None = default model


def program_dir():
    """Folder of the program: next to the .exe when installed, else the source folder."""
    if installed():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def icon_path():
    if installed():  # PyInstaller unpacks data files into _internal
        return Path(sys._MEIPASS) / "icon" / "app.png"
    return Path(__file__).resolve().parent / "packaging" / "icon" / "app.png"


def config_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / APP
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP.lower()


def installed():
    """True in the packed program (PyInstaller), False when run from source."""
    return getattr(sys, "frozen", False)


def model_dir():
    """Where the default model belongs: next to the program, except for the macOS app. An .app is
    replaced as a whole by an update and must not change after signing, so the model stays outside."""
    if installed() and sys.platform == "darwin":
        return config_dir() / "models"
    return program_dir() / "models"


def default_model():
    """The model that was installed or downloaded (from source also the benchmark's copy)."""
    for place in (model_dir() / MODEL_FILE, program_dir() / "bench" / "models" / MODEL_FILE):
        if place.exists():
            return place
    return None


def can_uninstall():
    return installed() and (sys.platform == "darwin" or (program_dir() / "unins000.exe").exists())


def uninstall():
    """Remove program, model and settings; the program must quit right after this.
    False: the user has to put the program into the trash by hand (macOS)."""
    if sys.platform == "darwin":
        from PySide6.QtCore import QFile
        shutil.rmtree(config_dir(), ignore_errors=True)
        app = Path(sys.executable).resolve().parents[2]  # OpenSeating.app/Contents/MacOS/OpenSeating
        return bool(QFile.moveToTrash(str(app)))
    subprocess.Popen([str(program_dir() / "unins000.exe"), "/SILENT"])  # Inno Setup removes itself after we quit
    return True


def load():
    try:
        with open(config_dir() / "settings.json", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    return {key: data.get(key, value) for key, value in DEFAULTS.items()}


def save(settings):
    folder = config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "settings.json", "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)


def model_choice(settings):
    """(path or None, missing custom path or None).

    A custom model that was moved or deleted is reported (so the user gets a loud warning)
    and the default model is used instead."""
    custom = settings.get("model")
    if custom and Path(custom).is_file():
        return Path(custom), None
    return default_model(), custom or None
