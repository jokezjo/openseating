"""People list (top right): import, search by name or tag, edit names and tags, drag onto seats."""

from PyQt6.QtCore import QMimeData, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                             QLineEdit, QMenu, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QToolButton,
                             QVBoxLayout, QWidget)

from people import IMPORT_FORMAT, Person, load_people
from room_view import PERSON_MIME

UNSEATED_BG, UNSEATED_FG = QColor("#ffd8a8"), QColor("#000000")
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


class PeoplePanel(QWidget):
    def __init__(self, project, on_change):
        super().__init__()
        self.project, self.on_change = project, on_change
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        top = QHBoxLayout()
        self.import_button = QPushButton("Import names")
        self.import_button.clicked.connect(self.import_names)
        help_button = QToolButton(text="?")
        help_button.setToolTip("File format")
        help_button.clicked.connect(lambda: QMessageBox.information(self, "Name file format", IMPORT_FORMAT))
        self.search = QLineEdit(placeholderText="Search name or tag…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.apply_filter)
        top.addWidget(self.import_button)
        top.addWidget(help_button)
        top.addWidget(self.search, 1)
        layout.addLayout(top)

        self.count = QLabel()
        layout.addWidget(self.count)

        self.table = PeopleTable(0, 3)
        self.table.setHorizontalHeaderLabels(["Name", "Tags (comma separated)", "Seat"])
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
            seat_text = f"{labels[seat[0]].number} · seat {seat[1] + 1}" if seat else "not seated"
            cells = [QTableWidgetItem(person.name), QTableWidgetItem(", ".join(person.tags)),
                     QTableWidgetItem(seat_text)]
            cells[SEAT].setFlags(cells[SEAT].flags() & ~Qt.ItemFlag.ItemIsEditable)
            for col, item in enumerate(cells):
                if not seat:
                    item.setBackground(UNSEATED_BG)
                    item.setForeground(UNSEATED_FG)
                    item.setToolTip("Not seated")
                self.table.setItem(row, col, item)
        unseated = len(project.unseated())
        seats = sum(t.seats for t in project.tables)
        self.count.setText(f"{len(project.people)} people · {seats} seats · {unseated} not seated")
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
                    QMessageBox.warning(self, "Name", f"'{new}' is empty or already taken.")
                else:
                    self.project.rename(person.name, new)
        elif item.column() == TAGS:
            person.tags = list(dict.fromkeys(t.strip() for t in item.text().split(",") if t.strip()))
        self.on_change()

    def import_names(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import names", "", "Name lists (*.csv *.txt);;All files (*)")
        if not path:
            return
        try:
            people = load_people(path)
        except (ValueError, OSError, UnicodeDecodeError) as error:
            QMessageBox.warning(self, "Import failed", str(error))
            return
        if self.project.people:
            answer = QMessageBox.question(
                self, "Import names", "Replace the current list?\n\nYes = replace (seats are cleared), "
                "No = add the new names to the list.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                return
            if answer == QMessageBox.StandardButton.Yes:
                self.project.people, self.project.seat_of = [], {}
        known = set(self.project.names())
        added = [p for p in people if p.name not in known]
        self.project.people.extend(added)
        skipped = len(people) - len(added)
        if skipped:
            QMessageBox.information(self, "Import", f"{skipped} names were already in the list and were skipped.")
        self.on_change()

    def context_menu(self, pos):
        row = self.table.rowAt(pos.y())
        menu = QMenu(self)
        add = menu.addAction("Add person")
        remove = menu.addAction("Delete person") if row >= 0 else None
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is add:
            name, ok = QInputDialog.getText(self, "Add person", "Name:")
            name = name.strip()
            if ok and name:
                if name in self.project.names():
                    QMessageBox.warning(self, "Name", f"'{name}' is already in the list.")
                    return
                self.project.people.append(Person(name))
                self.on_change()
        elif remove is not None and chosen is remove:
            self.project.remove_person(self.project.people[row].name)
            self.on_change()
