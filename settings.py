"""App settings (language, custom model) and where the program's files live.

Settings are one small JSON file in the user's config folder:
  Windows: %APPDATA%\\OpenSeating\\settings.json
  Linux:   ~/.config/openseating/settings.json   (or $XDG_CONFIG_HOME)
  macOS:   ~/Library/Application Support/OpenSeating/settings.json
The uninstaller deletes that folder too, so nothing is left behind.
"""

import json
import os
import sys
from pathlib import Path

APP = "OpenSeating"
MODEL_FILE = "Qwen3.5-4B-Q4_K_M.gguf"
DOCS_URL = "https://github.com/jokezjo/OpenSeating/tree/main/docs"
REPO_URL = "https://github.com/jokezjo/OpenSeating"
DEFAULTS = {"language": "en", "model": None}  # model: path to a custom .gguf, None = default model


def program_dir():
    """Folder of the program: next to the .exe when installed, else the source folder."""
    if getattr(sys, "frozen", False):  # built with PyInstaller
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def icon_path():
    if getattr(sys, "frozen", False):  # installed: PyInstaller unpacks data files into _internal
        return Path(sys._MEIPASS) / "icon" / "app.png"
    return Path(__file__).resolve().parent / "packaging" / "icon" / "app.png"


def config_dir():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / APP
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP.lower()


def default_model():
    """The model the installer put next to the program (or, when run from source, a downloaded copy)."""
    for place in (program_dir() / "models" / MODEL_FILE, program_dir() / "bench" / "models" / MODEL_FILE):
        if place.exists():
            return place
    return None


def uninstaller():
    """The installer's uninstaller (Windows), or None when run from source."""
    path = program_dir() / "unins000.exe"
    return path if path.exists() else None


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
