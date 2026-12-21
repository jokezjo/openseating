"""Settings window (⚙ top right): language, language model, links, uninstall."""

import subprocess
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
                             QLabel, QMessageBox, QPushButton, QVBoxLayout)

import settings as app_settings
from i18n import LANGUAGES, language, tr


class SettingsDialog(QDialog):
    def __init__(self, parent, on_uninstall, on_model_changed):
        super().__init__(parent)
        self.setWindowTitle(tr("Settings"))
        self.setMinimumWidth(520)
        self.config = app_settings.load()
        self.on_uninstall, self.on_model_changed = on_uninstall, on_model_changed
        layout = QVBoxLayout(self)

        # language
        box = QGroupBox(tr("Language"))
        form = QFormLayout(box)
        self.language = QComboBox()
        for code, label in LANGUAGES.items():
            self.language.addItem(label, code)
        self.language.setCurrentIndex(self.language.findData(self.config["language"]))
        self.language.currentIndexChanged.connect(self.language_changed)
        form.addRow(self.language)
        self.restart_hint = QLabel(tr("The new language is used after a restart."))
        self.restart_hint.setVisible(False)
        form.addRow(self.restart_hint)
        layout.addWidget(box)

        # language model
        box = QGroupBox(tr("Language model"))
        column = QVBoxLayout(box)
        self.model_label = QLabel(wordWrap=True)
        column.addWidget(self.model_label)
        row = QHBoxLayout()
        choose = QPushButton(tr("Choose…"))
        choose.setToolTip(tr("Use another .gguf model file"))
        choose.clicked.connect(self.choose_model)
        default = QPushButton(tr("Use default"))
        default.setToolTip(tr("Go back to the model that came with the program"))
        default.clicked.connect(lambda: self.set_model(None))
        row.addWidget(choose)
        row.addWidget(default)
        row.addStretch(1)
        column.addLayout(row)
        layout.addWidget(box)
        self.show_model()

        # links
        box = QGroupBox(tr("Help and project"))
        row = QHBoxLayout(box)
        for text, url in [(tr("Documentation"), app_settings.DOCS_URL), (tr("Source code on GitHub"), app_settings.REPO_URL)]:
            link = QPushButton(text)
            link.setToolTip(url)
            link.clicked.connect(lambda _, u=url: QDesktopServices.openUrl(QUrl(u)))
            row.addWidget(link)
        row.addStretch(1)
        layout.addWidget(box)

        # uninstall
        box = QGroupBox(tr("Uninstall"))
        row = QHBoxLayout(box)
        uninstall = QPushButton(tr("Uninstall everything…"))
        uninstall.setStyleSheet("color: #b00020;")
        uninstall.setEnabled(app_settings.uninstaller() is not None)
        if not uninstall.isEnabled():
            uninstall.setToolTip(tr("Only available in the installed program."))
        else:
            uninstall.setToolTip(tr("Remove the program, the model and the settings from this computer"))
        uninstall.clicked.connect(self.uninstall)
        row.addWidget(uninstall)
        row.addStretch(1)
        layout.addWidget(box)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr("Close"))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def language_changed(self):
        self.config["language"] = self.language.currentData()
        app_settings.save(self.config)
        self.restart_hint.setVisible(self.config["language"] != language())

    def show_model(self):
        path, missing = app_settings.model_choice(self.config)
        default = app_settings.default_model()
        text = f"{tr('Default model')}: {app_settings.MODEL_FILE}" if path == default and not self.config["model"] \
            else str(path)
        if missing:
            text = f"⚠ {missing}\n→ {path or '—'}"
        self.model_label.setText(text)

    def choose_model(self):
        start = str(Path(self.config["model"]).parent) if self.config["model"] else ""
        path, _ = QFileDialog.getOpenFileName(self, tr("Choose a language model"), start, tr("Language models (*.gguf)"))
        if path:
            self.set_model(path)

    def set_model(self, path):
        self.config["model"] = path
        app_settings.save(self.config)
        self.on_model_changed()  # the loaded model is replaced on the next extraction
        self.show_model()

    def uninstall(self):
        answer = QMessageBox.question(self, tr("Uninstall everything…"), tr(
            "Remove the program, the language model and all settings?\n\nYour own saved seating plans are kept."))
        if answer != QMessageBox.StandardButton.Yes:
            return
        subprocess.Popen([str(app_settings.uninstaller()), "/SILENT"])  # Inno Setup removes itself after we quit
        self.accept()
        self.on_uninstall()
