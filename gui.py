"""Main window: room on the left, people list (top right) and rule text (bottom right).

Workflow: import names -> set tags -> write text -> pre-seat (and lock) people -> Submit Text.
Submit Text runs in a background thread: first half of the bar = rule extraction (local LLM),
second half = seating search. With unchanged text, names and tags the button reads
"Recompute Seating" and only the search runs.

Run: .venv/bin/python gui.py [session.json]
"""

import copy
import html
import math
import sys
from pathlib import Path

from PyQt6.QtCore import QRectF, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPixmap, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                             QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider, QSplitter,
                             QStackedWidget,
                             QTabWidget, QTextBrowser, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from dialogs import PersonPicker, TableEditor, apply_table_edit
from extraction import ExtractionCancelled
from people import all_tags
from people_panel import PeoplePanel
from project import Project
from room_view import RoomView
from seating import SearchCancelled, find_seating

MODEL_FILE = "Qwen3.5-4B-Q4_K_M.gguf"
HERE = Path(__file__).resolve().parent
MODEL_PLACES = [HERE / "models" / MODEL_FILE, HERE / "bench" / "models" / MODEL_FILE]
AUTOSAVE_MS = 5 * 60 * 1000
NOT_UNDERSTOOD = "Colored text parts not understood - please rephrase"

_extractor = None  # loaded once (takes a few seconds), then reused


def model_path():
    for place in MODEL_PLACES:
        if place.exists():
            return place
    raise FileNotFoundError(f"Language model not found. Put {MODEL_FILE} into {HERE / 'models'}.")


class SolveWorker(QThread):
    """Extraction (optional) + search on a copy of the project, off the GUI thread."""

    progress = pyqtSignal(float, str)  # overall fraction, phase text
    extracted = pyqtSignal(object)  # the new project.extraction dict
    solved = pyqtSignal(object, object)  # seat_of (room seat per person), seat_list
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, project, extract):
        super().__init__()
        self.project, self.extract, self.stop = copy.deepcopy(project), extract, False

    def run(self):
        global _extractor
        try:
            p = self.project
            if self.extract:
                if _extractor is None:
                    self.progress.emit(0.0, "Loading language model…")
                    from extraction import Extractor  # imports llama-cpp only when needed
                    _extractor = Extractor(model_path())
                self.progress.emit(0.0, "Extracting rules…")
                result = _extractor.extract(p.text, p.names(), all_tags(p.people), cancel=lambda: self.stop,
                                            progress=lambda f: self.progress.emit(0.5 * f, "Extracting rules…"))
                p.extraction = {"key": p.extraction_key(), "spans": result.sentences, "rules": result.rules,
                                "marked": result.marked, "rejected": result.rejected,
                                "error": result.raw.get("error")}
                self.extracted.emit(p.extraction)
            self.progress.emit(0.5, "Computing seating…")
            M, room, fixed, seat_list = p.search_input()
            seat_of, _ = find_seating(M, room, cancel=lambda: self.stop, fixed=fixed,
                                      progress=lambda f: self.progress.emit(0.5 + 0.5 * f, "Computing seating…"))
            self.solved.emit(seat_of, seat_list)
        except (ExtractionCancelled, SearchCancelled):
            self.cancelled.emit()
        except Exception as error:  # shown to the user instead of crashing the window
            self.failed.emit(f"{type(error).__name__}: {error}")


def stop_icon():
    pixmap = QPixmap(28, 28)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#d32f2f"))
    painter.drawEllipse(0, 0, 28, 28)
    painter.setBrush(QColor("white"))
    painter.drawRect(QRectF(9, 9, 10, 10))
    painter.end()
    return QIcon(pixmap)


class RulesPanel(QTabWidget):
    """Bottom right: "Text Input" tab, plus "Extracted rules" once text was submitted."""

    def __init__(self, on_submit, on_stop, on_text_changed):
        super().__init__()
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        self.hint = QLabel(NOT_UNDERSTOOD)
        self.hint.setStyleSheet("font-weight: bold;")
        self.hint.hide()
        layout.addWidget(self.hint)
        self.text = QPlainTextEdit(placeholderText="Who should sit where? For example:\n"
                                                   "Anna wants to sit next to Max. Tom and Lisa must not sit at the "
                                                   "same table.")
        self.text.textChanged.connect(on_text_changed)
        layout.addWidget(self.text, 1)

        self.bottom = QStackedWidget()
        self.submit = QPushButton("Submit Text")
        self.submit.clicked.connect(on_submit)
        running = QWidget()
        row = QHBoxLayout(running)
        row.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar(maximum=1000)
        self.bar.setTextVisible(True)
        self.stop = QToolButton()
        self.stop.setIcon(stop_icon())
        self.stop.setIconSize(QSize(28, 28))
        self.stop.setAutoRaise(True)
        self.stop.clicked.connect(on_stop)
        row.addWidget(self.bar, 1)
        row.addWidget(self.stop)
        self.bottom.addWidget(self.submit)
        self.bottom.addWidget(running)
        layout.addWidget(self.bottom)
        self.addTab(page, "Text Input")

        self.rules_view = QTextBrowser()
        self.rules_tab_shown = False

    def show_rules_tab(self):
        if not self.rules_tab_shown:
            self.addTab(self.rules_view, "Extracted rules")
            self.rules_tab_shown = True

    def set_running(self, running):
        self.bottom.setCurrentIndex(1 if running else 0)
        self.text.setReadOnly(running)
        if running:
            self.bar.setValue(0)

    def set_progress(self, fraction, phase):
        self.bar.setValue(int(fraction * 1000))
        self.bar.setFormat(f"{phase}  %p%")
        self.stop.setToolTip("Interrupt Rule Extraction" if fraction < 0.5 else "Interrupt Seating Search")

    def show_marks(self, extraction):
        """Color the sentences that were not understood (magenta on light, violet on dark backgrounds)."""
        selections = []
        if extraction and extraction["marked"]:
            dark = self.text.palette().base().color().lightness() < 128
            fmt = QTextCharFormat()
            fmt.setForeground(QColor("#d67bff") if dark else QColor("#c2008f"))
            fmt.setFontUnderline(True)
            for index in sorted(extraction["marked"]):
                start, end = extraction["spans"][index]
                cursor = QTextCursor(self.text.document())
                cursor.setPosition(start)
                cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                selection = QTextEdit.ExtraSelection()
                selection.cursor, selection.format = cursor, fmt
                selections.append(selection)
        self.text.setExtraSelections(selections)
        self.hint.setVisible(bool(selections))

    def show_rules(self, extraction, project):
        if not extraction:
            self.rules_view.setHtml("<p>No rules yet.</p>")
            return
        e = html.escape
        texts = [project.text[a:b] for a, b in extraction["spans"]]
        parts = []
        if extraction.get("error"):
            parts.append(f"<p style='color:#c2008f'><b>Problem:</b> {e(extraction['error'])}</p>")
        parts.append(f"<h3>{len(extraction['rules'])} rules</h3><ul>")
        for r in extraction["rules"]:
            partner = "" if r.partner is None else f" <b>{e(r.partner)}</b>"
            source = "; ".join(f"“{e(texts[i])}”" for i in r.sentences if i < len(texts))
            notes = "".join(f"<br><i>{e(n)}</i>" for n in r.notes)
            parts.append(f"<li><b>{e(r.person)}</b> {e(r.relation.replace('_', ' '))}{partner} "
                         f"(strength {r.strength:g})<br><small>{source}</small>{notes}</li>")
        parts.append("</ul>")
        if extraction["rejected"]:
            parts.append("<h3>Dropped</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in extraction["rejected"]) + "</ul>")
        self.rules_view.setHtml("".join(parts))


class MainWindow(QMainWindow):
    def __init__(self, path=None):
        super().__init__()
        self.resize(1400, 850)
        self.project, self.path, self.dirty, self.worker = Project(), None, False, None
        self.refresh_pending = False

        self.room = RoomView(self.project, self.changed, self.edit_table, self.pick_person)
        self.people = PeoplePanel(self.project, self.changed)
        self.rules = RulesPanel(self.submit, self.stop_worker, self.text_changed)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.room, 1)
        left_layout.addLayout(self._room_controls())

        self.right = QSplitter(Qt.Orientation.Vertical)
        self.right.addWidget(self.people)
        self.right.addWidget(self.rules)
        self.right.setSizes([500, 350])

        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.addWidget(left)
        self.split.addWidget(self.right)
        self.split.setStretchFactor(0, 4)
        self.split.setStretchFactor(1, 3)
        self.split.setSizes([800, 600])
        self.setCentralWidget(self.split)
        self._toolbar()

        self.autosave = QTimer(self, interval=AUTOSAVE_MS)
        self.autosave.timeout.connect(self.autosave_now)
        self.autosave.start()

        if path:
            self.open_path(path)
        else:
            self.load_project(Project())

    # --- layout pieces
    def _toolbar(self):
        bar = self.addToolBar("File")
        bar.setMovable(False)
        for text, key, slot in [("Open…", QKeySequence.StandardKey.Open, self.open_file),
                                ("Save", QKeySequence.StandardKey.Save, self.save),
                                ("Save as…", QKeySequence.StandardKey.SaveAs, self.save_as)]:
            action = QAction(text, self)
            action.setShortcut(key)
            action.triggered.connect(slot)
            bar.addAction(action)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        self.toggle_panel = QAction("Hide side panel", self, checkable=True)
        self.toggle_panel.toggled.connect(self.set_panel_hidden)
        bar.addAction(self.toggle_panel)

    def _room_controls(self):
        row = QHBoxLayout()
        row.setContentsMargins(4, 2, 4, 4)
        add = QPushButton("+")
        add.setFixedSize(32, 32)
        add.setStyleSheet("font-size: 18px; font-weight: bold;")
        add.setToolTip("Add a table")
        add.clicked.connect(self.add_table)
        reset = QPushButton("Reset view")
        reset.setToolTip("Show the whole room")
        reset.clicked.connect(self.room.reset_view)
        self.zoom = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100)
        self.zoom.setFixedWidth(160)
        self.zoom.setToolTip("Zoom (or use the mouse wheel; middle button drag = pan)")
        self.zoom.valueChanged.connect(lambda v: self.room.set_zoom(0.05 * 100 ** (v / 100)))
        self.room.zoomChanged.connect(self._zoom_moved)
        row.addWidget(add)
        row.addWidget(reset)
        empty = QPushButton("Empty all seats")
        empty.setToolTip("Unseat everyone (also locked people)")
        empty.clicked.connect(self.empty_seats)
        row.addWidget(empty)
        row.addWidget(QLabel("Zoom"))
        row.addWidget(self.zoom)
        row.addStretch(1)
        row.addWidget(QLabel("Click a table to move/rotate/resize · double click to edit · "
                             "Del / Ctrl+C / Ctrl+V"))
        return row

    def _zoom_moved(self, factor):
        self.zoom.blockSignals(True)
        self.zoom.setValue(int(round(100 * math.log(factor / 0.05, 100))))
        self.zoom.blockSignals(False)

    def set_panel_hidden(self, hidden):
        self.right.setVisible(not hidden)
        self.toggle_panel.setText("Show side panel" if hidden else "Hide side panel")

    # --- state changes
    def load_project(self, project):
        self.project = project
        self.room.project = self.people.project = project
        self.rules.text.blockSignals(True)
        self.rules.text.setPlainText(project.text)
        self.rules.text.blockSignals(False)
        if project.extraction:
            self.rules.show_rules_tab()
            self.rules.show_rules(project.extraction, project)
            self.rules.show_marks(project.extraction if project.rules_current() else None)
        self.refresh_now()
        self.room.reset_view()
        self.dirty = False
        self.update_title()

    def changed(self):
        """Something in the project changed: redraw soon (not inside the event that caused it)."""
        self.dirty = True
        self.update_title()
        if not self.refresh_pending:
            self.refresh_pending = True
            QTimer.singleShot(0, self.refresh_now)

    def refresh_now(self):
        self.refresh_pending = False
        self.room.refresh()
        self.people.refresh()
        self.update_button()

    def text_changed(self):
        self.project.text = self.rules.text.toPlainText()
        self.dirty = True
        self.update_title()
        self.update_button()

    def update_button(self):
        self.rules.submit.setText("Recompute Seating" if self.project.rules_current() else "Submit Text")

    def update_title(self):
        name = Path(self.path).name if self.path else "unsaved"
        self.setWindowTitle(f"Sitzordnung — {name}{' *' if self.dirty else ''}")

    # --- tables and seats
    def add_table(self):
        x, y = self.room.view_centre()
        spec = self.project.new_table(x=x, y=y)
        self._edit(spec, "Add table", is_new=True)

    def edit_table(self, spec):
        self._edit(spec, f"Edit table {spec.number}", is_new=False)

    def _edit(self, spec, title, is_new):
        dialog = TableEditor(self, self.project, spec, title)
        if dialog.exec():
            apply_table_edit(self.project, dialog.spec, dialog.chosen, is_new)
            self.changed()

    def empty_seats(self):
        if not self.project.seat_of:
            return
        answer = QMessageBox.question(self, "Empty all seats",
                                      f"Unseat all {len(self.project.seat_of)} seated people, locked ones too?")
        if answer == QMessageBox.StandardButton.Yes:
            self.project.empty_all_seats()
            self.changed()

    def pick_person(self, table_id, chair):
        table = self.project.table(table_id)
        picker = PersonPicker(self, self.project, f"Table {table.number}, seat {chair + 1}")
        if picker.exec() and picker.chosen:
            self.project.place(picker.chosen, table_id, chair)
            self.changed()

    # --- extraction + search
    def submit(self):
        if not self.project.people:
            QMessageBox.information(self, "No people", "Import names first (top right).")
            return
        extract = not self.project.rules_current() and bool(self.project.text.strip())
        if not extract and not self.project.text.strip():
            self.project.extraction = None  # no text: seat without wishes
        try:
            self.project.search_input()  # checks seats/tables before starting
        except ValueError as error:
            QMessageBox.warning(self, "Cannot compute seating", str(error))
            return
        if extract:
            self.rules.show_rules_tab()
            self.rules.rules_view.setHtml("<p>Extracting rules…</p>")
        self.worker = SolveWorker(self.project, extract)
        self.worker.progress.connect(self.rules.set_progress)
        self.worker.extracted.connect(self.extraction_done)
        self.worker.solved.connect(self.search_done)
        self.worker.failed.connect(self.worker_failed)
        self.worker.cancelled.connect(lambda: self.statusBar().showMessage("Interrupted.", 5000))
        self.worker.finished.connect(self.worker_finished)
        self.set_running(True)
        self.worker.start()

    def set_running(self, running):
        self.rules.set_running(running)
        self.room.setEnabled(not running)
        self.people.setEnabled(not running)
        for action in self.findChildren(QAction):
            if action.text() in ("Open…",):
                action.setEnabled(not running)

    def stop_worker(self):
        if self.worker:
            self.worker.stop = True

    def extraction_done(self, extraction):
        self.project.extraction = extraction
        self.rules.show_rules(extraction, self.project)
        self.rules.show_marks(extraction)
        self.changed()

    def search_done(self, seat_of, seat_list):
        self.project.apply_seating(seat_of, seat_list)
        self.statusBar().showMessage("Seating computed.", 5000)
        self.changed()

    def worker_failed(self, message):
        QMessageBox.warning(self, "Something went wrong", message)

    def worker_finished(self):
        self.set_running(False)
        self.worker = None
        self.update_button()

    # --- files
    def open_file(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open seating plan", "", "Seating plans (*.json)")
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            project = Project.load(path)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            QMessageBox.warning(self, "Open failed", f"{path}\n\n{error}")
            self.load_project(Project())
            return
        self.path = str(path)
        self.load_project(project)

    def save(self):
        if not self.path:
            return self.save_as()
        try:
            self.project.save(self.path)
        except OSError as error:
            QMessageBox.warning(self, "Save failed", str(error))
            return False
        self.dirty = False
        self.update_title()
        self.statusBar().showMessage(f"Saved {self.path}", 3000)
        return True

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save seating plan", self.path or "seating.json",
                                              "Seating plans (*.json)")
        if not path:
            return False
        if not path.endswith(".json"):
            path += ".json"
        self.path = path
        return self.save()

    def autosave_now(self):
        if self.path and self.dirty and not self.worker:  # only after the first manual save
            self.save()

    def confirm_discard(self):
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, "Unsaved changes", "Save the changes first?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Save:
            return bool(self.save())
        return answer == QMessageBox.StandardButton.Discard

    def closeEvent(self, event):
        if not self.confirm_discard():
            event.ignore()
            return
        if self.worker:
            self.worker.stop = True
            self.worker.wait(5000)
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = MainWindow(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    code = app.exec()
    if _extractor is not None:
        _extractor.llm.close()  # free the model before Python shuts down (avoids a noisy llama-cpp error)
    sys.exit(code)


if __name__ == "__main__":
    main()
