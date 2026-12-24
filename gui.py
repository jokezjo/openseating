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
import traceback
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPixmap, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                             QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider, QSplitter,
                             QStackedWidget,
                             QTabWidget, QTextBrowser, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from dialogs import PersonPicker, TableEditor, apply_table_edit
from export_dialog import ExportDialog
from extraction import ExtractionCancelled
import settings as app_settings
from i18n import set_language, tr
from icons import icon, symbol_button
from model_download import ensure_model
from settings_dialog import SettingsDialog
from people import all_tags
from people_panel import PeoplePanel
from project import Project
from room_view import RoomView
from seating import SearchCancelled, find_seating

AUTOSAVE_MS = 5 * 60 * 1000

_extractor = None  # loaded once (takes a few seconds), then reused


def model_path():
    path, _ = app_settings.model_choice(app_settings.load())
    if path is None:
        raise FileNotFoundError(tr("Language model not found. Choose a .gguf file in the settings (⚙ top right) "
                                   "or reinstall the program."))
    return path


class SolveWorker(QThread):
    """Extraction (optional) + search on a copy of the project, off the GUI thread."""

    progress = Signal(float, str)  # overall fraction, phase text
    extracted = Signal(object)  # the new project.extraction dict
    solved = Signal(object, object)  # seat_of (room seat per person), seat_list
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, project, extract):
        super().__init__()
        self.project, self.extract, self.stop = copy.deepcopy(project), extract, False

    def run(self):
        global _extractor
        try:
            p = self.project
            if self.extract:
                if _extractor is None:
                    self.progress.emit(0.0, tr("Loading language model…"))
                    from extraction import Extractor  # imports llama-cpp only when needed
                    _extractor = Extractor(model_path())
                self.progress.emit(0.0, tr("Extracting rules…"))
                result = _extractor.extract(p.text, [q.name for q in p.named()], all_tags(p.named()), cancel=lambda: self.stop,
                                            progress=lambda f: self.progress.emit(0.5 * f, tr("Extracting rules…")))
                p.extraction = {"key": p.extraction_key(), "spans": result.sentences, "rules": result.rules,
                                "marked": result.marked, "rejected": result.rejected,
                                "error": result.raw.get("error")}
                self.extracted.emit(p.extraction)
            self.progress.emit(0.5, tr("Computing seating…"))
            M, room, fixed, seat_list = p.search_input()
            seat_of, _ = find_seating(M, room, cancel=lambda: self.stop, fixed=fixed,
                                      progress=lambda f: self.progress.emit(0.5 + 0.5 * f, tr("Computing seating…")))
            self.solved.emit(seat_of, seat_list)
        except (ExtractionCancelled, SearchCancelled):
            self.cancelled.emit()
        except Exception as error:  # shown to the user instead of crashing the window
            self.failed.emit(f"{type(error).__name__}: {error}")


def unload_model():
    global _extractor
    if _extractor is not None:
        _extractor.llm.close()
        _extractor = None


class RulesPanel(QTabWidget):
    """Bottom right: "Text Input" tab, plus "Extracted rules" once text was submitted."""

    def __init__(self, on_submit, on_stop, on_text_changed):
        super().__init__()
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 4, 4)
        self.hint = QLabel(tr("Colored text parts not understood - please rephrase"))
        self.hint.setStyleSheet("font-weight: bold;")
        self.hint.hide()
        layout.addWidget(self.hint)
        self.text = QPlainTextEdit(placeholderText=tr(
            "Who should sit where? For example:\nAnna wants to sit next to Max. "
            "Tom and Lisa must not sit at the same table."))
        self.text.textChanged.connect(on_text_changed)
        layout.addWidget(self.text, 1)

        self.bottom = QStackedWidget()
        self.submit = QPushButton(tr("Submit Text"))
        self.submit.clicked.connect(on_submit)
        self.submit.setToolTip(tr("Turn the text into rules, then compute the seating"))
        running = QWidget()
        row = QHBoxLayout(running)
        row.setContentsMargins(0, 0, 0, 0)
        # two halves: rule extraction, then seating search
        self.bars = [QProgressBar(maximum=1000, textVisible=True) for _ in range(2)]
        self.labels = [tr("Rules"), tr("Seating")]
        self.stop = QToolButton()
        self.stop.setIcon(icon("stop"))
        self.stop.setIconSize(QSize(22, 22))
        self.stop.setAutoRaise(True)
        self.stop.clicked.connect(on_stop)
        for bar in self.bars:
            row.addWidget(bar, 1)
        row.addWidget(self.stop)
        self.bottom.addWidget(self.submit)
        self.bottom.addWidget(running)
        layout.addWidget(self.bottom)
        self.addTab(page, tr("Text Input"))

        self.rules_view = QTextBrowser()
        self.rules_tab_shown = False

    def show_rules_tab(self):
        if not self.rules_tab_shown:
            self.addTab(self.rules_view, tr("Extracted rules"))
            self.rules_tab_shown = True

    def set_running(self, running):
        self.bottom.setCurrentIndex(1 if running else 0)
        self.text.setReadOnly(running)
        if running:
            self.set_progress(0.0, "")

    def set_progress(self, fraction, phase):
        active = 0 if fraction < 0.5 else 1
        for i, bar in enumerate(self.bars):
            bar.setValue(int(min(max(2 * fraction - i, 0), 1) * 1000))
            bar.setFormat(f"{phase if i == active and phase else self.labels[i]}  %p%")
        self.stop.setToolTip(tr("Interrupt Rule Extraction") if fraction < 0.5 else tr("Interrupt Seating Search"))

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
            self.rules_view.setHtml(f"<p>{tr('No rules yet.')}</p>")
            return
        e = html.escape
        texts = [project.text[a:b] for a, b in extraction["spans"]]
        parts = []
        if extraction.get("error"):
            parts.append(f"<p style='color:#c2008f'><b>{tr('Problem:')}</b> {e(extraction['error'])}</p>")
        parts.append(f"<h3>{tr('{n} rules', n=len(extraction['rules']))}</h3><ul>")
        for r in extraction["rules"]:
            partner = "" if r.partner is None else f" <b>{e(r.partner)}</b>"
            source = "; ".join(f"“{e(texts[i])}”" for i in r.sentences if i < len(texts))
            notes = "".join(f"<br><i>{e(n)}</i>" for n in r.notes)
            parts.append(f"<li><b>{e(r.person)}</b> {e(tr(r.relation.replace('_', ' ')))}{partner} "
                         f"({tr('strength {s}', s=f'{r.strength:g}')})<br><small>{source}</small>{notes}</li>")
        parts.append("</ul>")
        if extraction["rejected"]:
            parts.append(f"<h3>{tr('Dropped')}</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in extraction["rejected"]) + "</ul>")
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
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        for text, tip, key, slot in [(tr("Open"), tr("Open a seating plan"), QKeySequence.StandardKey.Open, self.open_file),
                                     (tr("Save"), tr("Save the seating plan"), QKeySequence.StandardKey.Save, self.save),
                                     (tr("Save as…"), tr("Save in a new file"), QKeySequence.StandardKey.SaveAs, self.save_as),
                                     (tr("Export…"), tr("Print the seating plan or save it as PDF or picture"),
                                      QKeySequence.StandardKey.Print, self.export)]:
            action = QAction(text, self)
            action.setShortcut(key)
            action.setToolTip(f"{tip} ({QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText)})")
            action.triggered.connect(slot)
            bar.addAction(action)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        bar.addWidget(spacer)
        self.toggle_panel = symbol_button("collapse", tr("Hide side panel"))
        self.toggle_panel.setCheckable(True)
        self.toggle_panel.toggled.connect(self.set_panel_hidden)
        bar.addWidget(self.toggle_panel)
        bar.addWidget(symbol_button("gear", tr("Settings"), self.open_settings))

    def _room_controls(self):
        row = QHBoxLayout()
        row.setContentsMargins(4, 2, 4, 4)
        row.addWidget(symbol_button("add_table", tr("Add a table"), self.add_table))
        row.addWidget(symbol_button("home", tr("Show the whole room"), self.room.reset_view))
        clear = QPushButton(tr("Clear seats"))
        clear.setToolTip(tr("Unseat everyone (also locked people)"))
        clear.clicked.connect(self.empty_seats)
        row.addWidget(clear)
        row.addSpacing(12)
        self.zoom = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100)
        self.zoom.setFixedWidth(160)
        self.zoom.setToolTip(tr("Zoom (or use the mouse wheel; middle button drag = pan)"))
        self.zoom.valueChanged.connect(lambda v: self.room.set_zoom(0.05 * 100 ** (v / 100)))
        self.room.zoomChanged.connect(self._zoom_moved)
        magnifier = QLabel()
        magnifier.setPixmap(icon("zoom").pixmap(20, 20))
        magnifier.setToolTip(self.zoom.toolTip())
        row.addWidget(magnifier)
        row.addWidget(self.zoom)
        controls = tr("Click a table to move/rotate/resize · double click to edit · Del / Ctrl+C / Ctrl+V")
        row.addWidget(symbol_button("help", tr("How to use the room") + ": " + controls,
                                    lambda: QMessageBox.information(self, tr("How to use the room"),
                                                                    controls.replace(" · ", "\n"))))
        row.addStretch(1)
        return row

    def _zoom_moved(self, factor):
        self.zoom.blockSignals(True)
        self.zoom.setValue(int(round(100 * math.log(factor / 0.05, 100))))
        self.zoom.blockSignals(False)

    def set_panel_hidden(self, hidden):
        self.right.setVisible(not hidden)
        self.toggle_panel.setToolTip(tr("Show side panel") if hidden else tr("Hide side panel"))
        self.toggle_panel.setIcon(icon("expand" if hidden else "collapse"))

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
        self.rules.submit.setText(tr("Recompute Seating") if self.project.rules_current() else tr("Submit Text"))

    def update_title(self):
        name = Path(self.path).name if self.path else tr("unsaved")
        self.setWindowTitle(f"OpenSeating — {name}{' *' if self.dirty else ''}")

    # --- tables and seats
    def add_table(self):
        x, y = self.room.view_centre()
        spec = self.project.new_table(x=x, y=y)
        self._edit(spec, tr("Add table"), is_new=True)

    def edit_table(self, spec):
        self._edit(spec, tr("Edit table {n}", n=spec.number), is_new=False)

    def _edit(self, spec, title, is_new):
        dialog = TableEditor(self, self.project, spec, title)
        if dialog.exec():
            apply_table_edit(self.project, dialog.spec, dialog.chosen, is_new)
            self.changed()

    def empty_seats(self):
        if not self.project.seat_of:
            return
        answer = QMessageBox.question(self, tr("Empty all seats"),
                                      tr("Unseat all {n} seated people, locked ones too?", n=len(self.project.seat_of)))
        if answer == QMessageBox.StandardButton.Yes:
            self.project.empty_all_seats()
            self.changed()

    def pick_person(self, table_id, chair):
        table = self.project.table(table_id)
        picker = PersonPicker(self, self.project, tr("Table {n}, seat {s}", n=table.number, s=chair + 1))
        if picker.exec() and picker.chosen:
            self.project.place(picker.chosen, table_id, chair)
            self.changed()

    # --- extraction + search
    def submit(self):
        if not self.project.people:
            QMessageBox.information(self, tr("No people"), tr("Import names first (top right)."))
            return
        extract = not self.project.rules_current() and bool(self.project.text.strip())
        if not extract and not self.project.text.strip():
            self.project.extraction = None  # no text: seat without wishes
        try:
            self.project.check_room()  # before starting; rules may still be re-extracted
            if not extract:
                self.project.search_input()  # also checks that the rules' names still exist
        except ValueError as error:
            QMessageBox.warning(self, tr("Cannot compute seating"), str(error))
            return
        if extract and not ensure_model(self):
            return
        if extract:
            self.rules.show_rules_tab()
            self.rules.rules_view.setHtml("<p>Extracting rules…</p>")
        self.worker = SolveWorker(self.project, extract)
        self.worker.progress.connect(self.rules.set_progress)
        self.worker.extracted.connect(self.extraction_done)
        self.worker.solved.connect(self.search_done)
        self.worker.failed.connect(self.worker_failed)
        self.worker.cancelled.connect(lambda: self.statusBar().showMessage(tr("Interrupted."), 5000))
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
        self.statusBar().showMessage(tr("Seating computed."), 5000)
        self.changed()

    def worker_failed(self, message):
        QMessageBox.warning(self, tr("Something went wrong"), message)

    def worker_finished(self):
        self.set_running(False)
        self.worker = None
        self.update_button()

    # --- files
    def open_file(self):
        if not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, tr("Open a seating plan"), "", tr("Seating plans (*.json)"))
        if path:
            self.open_path(path)

    def open_path(self, path):
        try:
            project = Project.load(path)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            QMessageBox.warning(self, tr("Open failed"), f"{path}\n\n{error}")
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
            QMessageBox.warning(self, tr("Save failed"), str(error))
            return False
        self.dirty = False
        self.update_title()
        self.statusBar().showMessage(tr("Saved {path}", path=self.path), 3000)
        return True

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Save the seating plan"), self.path or "seating.json",
                                              tr("Seating plans (*.json)"))
        if not path:
            return False
        if not path.endswith(".json"):
            path += ".json"
        self.path = path
        return self.save()

    def export(self):
        if not self.project.tables:
            QMessageBox.information(self, tr("Export"), tr("Add at least one table first."))
            return
        dialog = ExportDialog(self, self.project, self.path)
        dialog.exec()
        options = dialog.options.to_dict()
        if options != self.project.export:  # remembered in the plan
            self.project.export = options
            self.dirty = True
            self.update_title()

    def autosave_now(self):
        if self.path and self.dirty and not self.worker:  # only after the first manual save
            self.save()

    def confirm_discard(self):
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, tr("Unsaved changes"), tr("Save the changes first?"),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Save:
            return bool(self.save())
        return answer == QMessageBox.StandardButton.Discard

    def open_settings(self):
        SettingsDialog(self, self.close_for_uninstall, unload_model).exec()

    def close_for_uninstall(self):
        """Offer to save, then uninstall and close."""
        if self.confirm_discard():
            self.dirty = False
            if not app_settings.uninstall():
                QMessageBox.information(self, tr("Uninstall"), tr(
                    "The model and the settings were removed. Please drag OpenSeating from the Applications folder "
                    "to the Trash yourself."))
            QApplication.quit()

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
    app.setWindowIcon(QIcon(str(app_settings.icon_path())))

    def show_error(kind, error, tb):  # an unexpected error: tell the user instead of closing the window
        traceback.print_exception(kind, error, tb)
        QMessageBox.critical(None, tr("Unexpected error"), tr(
            "Something went wrong:\n\n{error}\n\nYour work is still open. Please save it and report this error.",
            error=f"{type(error).__name__}: {error}"))
    sys.excepthook = show_error
    config = app_settings.load()
    set_language(config["language"])
    _, missing = app_settings.model_choice(config)
    window = MainWindow(sys.argv[1] if len(sys.argv) > 1 else None)
    window.show()
    if missing:
        QMessageBox.warning(window, tr("Custom model missing"), tr(
            "The chosen language model was not found:\n{path}\n\nThe default model is used instead. "
            "You can choose the file again in the settings.", path=missing))
    if app_settings.installed():  # macOS has no installer that brings the model
        ensure_model(window)
    code = app.exec()
    unload_model()  # free the model before Python shuts down (avoids a noisy llama-cpp error)
    sys.exit(code)


if __name__ == "__main__":
    main()
