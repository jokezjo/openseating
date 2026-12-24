import re
from pathlib import Path

import i18n

GUI_FILES = ["gui.py", "room_view.py", "dialogs.py", "people_panel.py", "settings_dialog.py", "project.py",
             "export.py", "export_dialog.py", "model_download.py"]


def test_every_visible_text_has_a_german_translation():
    keys = set()
    for name in GUI_FILES:
        source = Path(name).read_text(encoding="utf-8")
        for call in re.finditer(r'tr\(\s*((?:"(?:[^"\\]|\\.)*"\s*)+)', source):
            keys.add("".join(eval(part) for part in re.findall(r'"(?:[^"\\]|\\.)*"', call.group(1))))
    assert keys and not [k for k in keys if k not in i18n.DE]
