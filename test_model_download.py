"""Model download inside the program, against a small local web server; and where macOS keeps its files."""

import hashlib
import os
import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

if sys.platform == "linux":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

import model_download
import settings
from model_download import ModelDownload

CONTENT = [os.urandom(300_000), os.urandom(200_000)]
SHA256 = hashlib.sha256(b"".join(CONTENT)).hexdigest()


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def urls(tmp_path):
    folder = tmp_path / "server"
    folder.mkdir()
    for i, part in enumerate(CONTENT, 1):
        (folder / f"part{i}").write_bytes(part)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield [f"http://127.0.0.1:{server.server_port}/part{i}" for i in (1, 2)]
    server.shutdown()
    server.server_close()


def run(download):
    loop, result = QEventLoop(), []
    download.finished.connect(lambda error: (result.append(error), loop.quit()))
    download.start()
    if not result:
        QTimer.singleShot(10_000, loop.quit)
        loop.exec()
    return result


def test_parts_are_joined_and_checked(app, urls, tmp_path):
    target = tmp_path / "models" / "model.gguf"
    assert run(ModelDownload(target, urls, 500_000, SHA256)) == [""]
    assert target.read_bytes() == b"".join(CONTENT)
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize("problem", ["damaged", "missing part", "no space"])
def test_failed_download_leaves_no_model(app, urls, tmp_path, problem):
    target = tmp_path / "models" / "model.gguf"
    size, sha256 = 500_000, SHA256
    if problem == "damaged":
        sha256 = "0" * 64
    elif problem == "missing part":
        urls[1] += "x"
    else:
        size = 10 ** 18
    result = run(ModelDownload(target, urls, size, sha256))
    assert len(result) == 1 and result[0]
    assert list(target.parent.iterdir()) == []


def test_cancel_removes_the_partial_file(app, urls, tmp_path):
    target = tmp_path / "models" / "model.gguf"
    download = ModelDownload(target, urls, 500_000, SHA256)
    result = []
    download.finished.connect(result.append)
    download.start()
    download.cancel()
    assert result == [] and list(target.parent.iterdir()) == []


def test_installer_and_program_download_the_same_model():
    script = Path("packaging/openseating.iss").read_text(encoding="utf-8")
    defined = dict(re.findall(r'#define (Model\w+) "?([^"\n]+)"?', script))
    assert defined == {"ModelFile": settings.MODEL_FILE, "ModelSize": str(model_download.MODEL_SIZE),
                       "ModelSHA256": model_download.MODEL_SHA256, "ModelURL": model_download.MODEL_URL}


def test_macos_app_keeps_the_model_outside_and_uninstalls_everything(monkeypatch, tmp_path):
    bundle = tmp_path / "Applications" / "OpenSeating.app"
    program = bundle / "Contents" / "MacOS" / "OpenSeating"
    program.parent.mkdir(parents=True)
    program.touch()
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(program))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    support = tmp_path / "Library" / "Application Support" / "OpenSeating"
    assert settings.model_dir() == support / "models"
    settings.model_dir().mkdir(parents=True)
    (settings.model_dir() / settings.MODEL_FILE).touch()
    assert settings.default_model() == settings.model_dir() / settings.MODEL_FILE

    trashed = []
    monkeypatch.setattr("PySide6.QtCore.QFile.moveToTrash", lambda path: trashed.append(Path(path)) or True)
    assert settings.can_uninstall() and settings.uninstall()
    assert trashed == [bundle.resolve()] and not support.exists()
