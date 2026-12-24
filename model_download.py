"""Download of the default language model from inside the program.

On Windows the installer already does this. A macOS .dmg has no installer that could, so the
program asks on its first start (and again before the first extraction, if the user said "no").
Same source as the installer: two parts on a GitHub release, joined and checked with SHA-256.
"""

import hashlib
import os
import shutil

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QMessageBox, QProgressDialog

import settings as app_settings
from i18n import tr

# the same values are in packaging/openseating.iss (test_model_download.py compares them)
MODEL_SIZE = 2740937888
MODEL_SHA256 = "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
MODEL_URL = "https://github.com/jokezjo/OpenSeating/releases/download/model-qwen3.5-4b/"
PARTS = [f"{MODEL_URL}{app_settings.MODEL_FILE}.part{i}" for i in (1, 2)]
STALLED_MS = 60_000  # give up when nothing arrives for this long


class ModelDownload(QObject):
    """Writes the parts one after the other into <target>.download and renames it only when the
    checksum is right, so a broken or half-finished file is never used as the model."""

    progress = Signal(float)  # 0..1
    finished = Signal(str)  # error text, empty = success

    def __init__(self, target, urls=PARTS, size=MODEL_SIZE, sha256=MODEL_SHA256, parent=None):
        super().__init__(parent)
        self.target, self.urls, self.size, self.sha256 = target, list(urls), size, sha256
        self.temp = target.with_name(target.name + ".download")
        self.manager = QNetworkAccessManager(self)
        self.file = self.reply = None
        self.hash, self.received = hashlib.sha256(), 0

    def start(self):
        try:
            self.target.parent.mkdir(parents=True, exist_ok=True)
            self.temp.unlink(missing_ok=True)  # left over from a crash
            if shutil.disk_usage(self.target.parent).free < self.size:
                self._end(tr("There is not enough free disk space."))
                return
            self.file = open(self.temp, "wb")
        except OSError as error:
            self._end(str(error))
            return
        self._next_part()

    def cancel(self):
        self._end(None)

    def _next_part(self):
        request = QNetworkRequest(QUrl(self.urls.pop(0)))
        request.setTransferTimeout(STALLED_MS)
        self.reply = self.manager.get(request)
        self.reply.readyRead.connect(self._store)
        self.reply.finished.connect(self._part_done)

    def _store(self):
        data = self.reply.readAll().data()
        try:
            self.file.write(data)
        except OSError as error:  # e.g. disk full
            self._end(str(error))
            return
        self.hash.update(data)
        self.received += len(data)
        self.progress.emit(min(self.received / self.size, 1.0))

    def _part_done(self):
        if self.reply.error() != QNetworkReply.NetworkError.NoError:
            self._end(self.reply.errorString())
            return
        self.reply.deleteLater()
        if self.urls:
            self._next_part()
            return
        if self.hash.hexdigest() != self.sha256:
            self._end(tr("The downloaded file is damaged (checksum does not match)."))
            return
        try:
            self.file.close()
            os.replace(self.temp, self.target)
        except OSError as error:
            self._end(str(error))
            return
        self._end("")

    def _end(self, error):
        """Stop and clean up. error: "" = success, None = cancelled by the user (no signal)."""
        if self.reply is not None:
            self.reply.readyRead.disconnect(self._store)
            self.reply.finished.disconnect(self._part_done)
            self.reply.abort()
            self.reply.deleteLater()
            self.reply = None
        if self.file is not None:
            try:
                self.file.close()
            except OSError:  # disk full: the rest of the buffer cannot be written either
                pass
            self.file = None
            self.temp.unlink(missing_ok=True)  # already renamed after a success
        if error is not None:
            self.finished.emit(error)


def ensure_model(parent):
    """True if a language model is there. Otherwise offer the download and wait for it."""
    path, _ = app_settings.model_choice(app_settings.load())
    if path is not None:
        return True
    answer = QMessageBox.question(parent, tr("Download the language model?"), tr(
        "OpenSeating needs a language model to understand your wishes. It is downloaded once (2.7 GB); "
        "afterwards the program works offline.\n\nDownload it now?"))
    if answer != QMessageBox.StandardButton.Yes:
        return False

    dialog = QProgressDialog(tr("Downloading the language model (2.7 GB). This can take a while."),
                             tr("Cancel"), 0, 1000, parent)
    dialog.setWindowTitle(tr("Language model"))
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    result = []  # stays empty when the user cancels
    download = ModelDownload(app_settings.model_dir() / app_settings.MODEL_FILE, parent=dialog)
    download.progress.connect(lambda f: dialog.setValue(int(1000 * f)))
    download.finished.connect(lambda error: (result.append(error), dialog.accept()))
    dialog.open()
    download.start()
    if not result:  # start() can already fail, e.g. without disk space
        dialog.exec()
    if not result:
        download.cancel()
    dialog.deleteLater()
    if result and result[0]:
        QMessageBox.warning(parent, tr("Download failed"), tr(
            "The language model could not be downloaded:\n{error}\n\nPlease try again later.", error=result[0]))
    return result == [""]
