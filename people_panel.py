"""People list (top right): import, search by name or tag, edit names and tags, drag onto seats."""

import os

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QColor, QCursor, QDrag
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                             QLineEdit, QMenu, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QToolButton,
                             QVBoxLayout, QWidget)

from people import Person, load_people, save_people
from room_view import PERSON_MIME
from i18n import import_format, tr
from icons import symbol_button

UNSEATED_BG, UNSEATED_FG = QColor("#ffd8a8"), QColor("#000000")
EXCLUDED_FG = QColor("#9e9e9e")
NAME, TAGS, SEAT = range(3)


class PeopleTable(QTableWidget):
    """Drag a row out = drag that person (onto a seat)."""

    def mimeData(self, items):
        mime = QMimeData()
        if items:
            mime.setData(PERSON_MIME, self.item(items[0].row(), NAME).text().encode())
        return mime

    def mimeTypes(self):
        return [PERSON_MIME]

    def startDrag(self, actions):
        """Drag picture = only the name cell, not the whole row."""
        item = self.item(self.currentRow(), NAME)
        if item is None:
            return
        rect = self.visualItemRect(item)
        drag = QDrag(self)
        drag.setMimeData(self.mimeData([item]))
        drag.setPixmap(self.viewport().grab(rect))
        drag.setHotSpot(self.viewport().mapFromGlobal(QCursor.pos()) - rect.topLeft())
        drag.exec(Qt.DropAction.MoveAction)


class PeoplePanel(QWidget):
    def __init__(self, project, on_change):
        super().__init__()
        self.project, self.on_change = project, on_change
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        top = QHBoxLayout()
        self.import_button = QPushButton(tr("Import names"))
        self.import_button.clicked.connect(self.import_names)
        self.import_button.setToolTip(tr("Load names (and tags) from a .csv or .txt file"))
        help_button = symbol_button("help", tr("Show the name file format"),
                                    lambda: QMessageBox.information(self, tr("Name file format"), import_format()))
        self.search = QLineEdit(placeholderText=tr("Search name or tag…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        add_button = symbol_button("add_person", tr("Add a person"), self.add_person)
        placeholder_button = symbol_button("add_placeholder", tr("Add a placeholder guest (name not known yet)"),
                                           lambda: self.add_placeholder())
        top.addWidget(self.import_button)
        top.addWidget(help_button)
        top.addWidget(add_button)
        top.addWidget(placeholder_button)
        top.addWidget(self.search, 1)
        layout.addLayout(top)

        self.count = QLabel()
        self.export_button = QPushButton(tr("Export list"))
        self.export_button.setToolTip(tr("Save all names and tags as a .csv or .txt file (can be imported again)"))
        self.export_button.clicked.connect(self.export_list)
        self.remove_button = QPushButton(tr("Remove list"))
        self.remove_button.setToolTip(tr("Remove all people from the list (tables and wishes stay)"))
        self.remove_button.clicked.connect(self.remove_list)
        list_row = QHBoxLayout()
        list_row.addWidget(self.count, 1)
        list_row.addWidget(self.export_button)
        list_row.addWidget(self.remove_button)
        layout.addLayout(list_row)

        self.table = PeopleTable(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Name"), tr("Tags (comma separated)"), tr("Seat")])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(NAME, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(TAGS, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(SEAT, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setDragEnabled(True)
        self.table.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.itemChanged.connect(self.cell_edited)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        layout.addWidget(self.table, 1)
        self.filling = False

    def refresh(self):
        self.filling = True
        scroll = self.table.verticalScrollBar().value()
        project = self.project
        labels = {t.id: t for t in project.tables}
        self.table.setRowCount(len(project.people))
        for row, person in enumerate(project.people):
            seat = project.seat_of.get(person.name)
            seat_text = (tr("{table} · seat {seat}", table=labels[seat[0]].number, seat=seat[1] + 1) if seat
                         else tr("excluded") if person.excluded else tr("not seated"))
            cells = [QTableWidgetItem(person.name), QTableWidgetItem(", ".join(person.tags)),
                     QTableWidgetItem(seat_text)]
            cells[SEAT].setFlags(cells[SEAT].flags() & ~Qt.ItemFlag.ItemIsEditable)
            for col, item in enumerate(cells):
                if person.placeholder:
                    font = item.font()
                    font.setItalic(True)
                    item.setFont(font)
                    item.setToolTip(tr("Placeholder: rename it once the name is known"))
                if person.excluded:
                    item.setForeground(EXCLUDED_FG)
                    item.setToolTip(tr("Excluded from seating (right click to include)"))
                elif not seat:
                    item.setBackground(UNSEATED_BG)
                    item.setForeground(UNSEATED_FG)
                    item.setToolTip(tr("Not seated"))
                self.table.setItem(row, col, item)
        unseated = len(project.unseated())
        seats = sum(t.seats for t in project.tables)
        excluded = len(project.people) - len(project.included())
        self.count.setText(tr("{people} people · {seats} seats · {unseated} not seated",
                              people=len(project.people), seats=seats, unseated=unseated)
                           + (tr(" · {n} excluded", n=excluded) if excluded else ""))
        self.export_button.setEnabled(bool(project.people))
        self.remove_button.setEnabled(bool(project.people))
        self.apply_filter()
        self.table.verticalScrollBar().setValue(scroll)
        self.filling = False

    def apply_filter(self):
        text = self.search.text().lower().strip()
        for row, person in enumerate(self.project.people):
            haystack = " ".join([person.name, *person.tags]).lower()
            self.table.setRowHidden(row, bool(text) and text not in haystack)

    def cell_edited(self, item):
        if self.filling:
            return
        person = self.project.people[item.row()]
        if item.column() == NAME:
            new = item.text().strip()
            if new != person.name:
                if not new or new in self.project.names():
                    QMessageBox.warning(self, tr("Name"), tr("'{name}' is empty or already taken.", name=new))
                else:
                    self.project.rename(person.name, new)
        elif item.column() == TAGS:
            person.tags = list(dict.fromkeys(t.strip() for t in item.text().split(",") if t.strip()))
        self.on_change()

    def import_names(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Import names"), "", tr("Name lists (*.csv *.txt);;All files (*)"))
        if not path:
            return
        try:
            people = load_people(path)
        except (ValueError, OSError, UnicodeDecodeError) as error:
            QMessageBox.warning(self, tr("Import failed"), str(error))
            return
        if self.project.people:
            answer = QMessageBox.question(
                self, tr("Import names"), tr("Replace the current list?\n\nYes = replace (seats are cleared), "
                                             "No = add the new names to the list."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return
            if answer == QMessageBox.StandardButton.Yes:
                self.project.remove_everyone()
        known = set(self.project.names())
        added = [p for p in people if p.name not in known]
        self.project.people.extend(added)
        skipped = len(people) - len(added)
        if skipped:
            QMessageBox.information(self, tr("Import"), tr("{n} names were already in the list and were skipped.", n=skipped))
        self.on_change()

    def export_list(self):
        path, chosen = QFileDialog.getSaveFileName(self, tr("Export list"), "names.csv",
                                                   "CSV (*.csv);;" + tr("Text (*.txt)"))
        if not path:
            return
        if not path.lower().endswith((".csv", ".txt")):
            path += ".txt" if "*.txt" in chosen else ".csv"
            if os.path.exists(path) and QMessageBox.question(  # the file dialog only checked the name without ending
                    self, tr("Export list"),
                    tr("{path} already exists. Replace it?", path=path)) != QMessageBox.StandardButton.Yes:
                return
        try:
            save_people(self.project.people, path)
        except OSError as error:
            QMessageBox.warning(self, tr("Export failed"), str(error))

    def remove_list(self):
        answer = QMessageBox.question(
            self, tr("Remove list"), tr("Remove all {n} people from the list?\n\nTables and wishes stay. "
                                        "This cannot be undone.", n=len(self.project.people)))
        if answer == QMessageBox.StandardButton.Yes:
            self.project.remove_everyone()
            self.on_change()

    def add_person(self):
        name, ok = QInputDialog.getText(self, tr("Add person"), tr("Name:"))
        name = name.strip()
        if not (ok and name):
            return
        if name in self.project.names():
            QMessageBox.warning(self, tr("Name"), tr("'{name}' is already in the list.", name=name))
            return
        self.project.people.append(Person(name))
        self.on_change()
        self.table.scrollToBottom()

    def add_placeholder(self, host=None):
        """Ask whose guest it is (pre-selected: the clicked or selected person), then add it."""
        if host is None:
            nobody = tr("(nobody)")
            hosts = [p.name for p in self.project.named()]
            row = self.table.currentRow()
            current = self.project.people[row].name if 0 <= row < len(self.project.people) else None
            start = hosts.index(current) + 1 if current in hosts else 0
            host, ok = QInputDialog.getItem(self, tr("Add placeholder"), tr("Placeholder guest of:"),
                                            [nobody, *hosts], start, False)
            if not ok:
                return
            host = None if host == nobody else host
        self.project.add_placeholder(host)
        self.on_change()
        self.table.scrollToBottom()

    def context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        person = self.project.people[row] if row >= 0 else None
        menu = QMenu(self)
        add = menu.addAction(tr("Add person"))
        exclude = remove = guest = None
        if person and not person.placeholder:
            guest = menu.addAction(tr("Add a guest of {name}", name=person.name))
        if person:
            exclude = menu.addAction(tr("Include in seating") if person.excluded else tr("Exclude from seating"))
            remove = menu.addAction(tr("Delete person"))
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is None:
            return
        if chosen is add:
            self.add_person()
        elif chosen is guest:
            self.add_placeholder(person.name)
        elif chosen is exclude:
            self.project.set_excluded(person.name, not person.excluded)
            self.on_change()
        elif chosen is remove:
            self.project.remove_person(person.name)
            self.on_change()
