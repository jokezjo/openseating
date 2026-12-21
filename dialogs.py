"""Table editor (double click a table, or the + button) and the person picker (click a seat)."""

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                             QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                             QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from project import SHAPES
from i18n import tr

SHAPE_LABELS = {"rect": "Rectangle", "round": "Round", "oval": "Oval"}


class TableEditor(QDialog):
    """Edits a copy of a TableSpec; result() gives (spec, {chair: person name or None})."""

    def __init__(self, parent, project, spec, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 640)
        self.project, self.spec = project, replace(spec)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.name = QLineEdit(spec.name)
        self.number = QSpinBox(minimum=1, maximum=9999, value=spec.number)
        self.shape = QComboBox()
        for key in SHAPES:
            self.shape.addItem(tr(SHAPE_LABELS[key]), key)
        self.shape.setCurrentIndex(SHAPES.index(spec.shape))
        self.length = self._metres(spec.length)
        self.width = self._metres(spec.width)
        self.seats = QSpinBox(minimum=0, maximum=200, value=spec.seats)
        self.rotation = QSpinBox(minimum=0, maximum=359, value=spec.rotation, suffix=" °", wrapping=True)
        self.long_sides = QCheckBox(tr("Only use the long sides"), checked=spec.long_sides_only)
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Number"), self.number)
        form.addRow(tr("Shape"), self.shape)
        self.length_label = QLabel(tr("Length"))
        form.addRow(self.length_label, self.length)
        self.width_label = QLabel(tr("Width"))
        form.addRow(self.width_label, self.width)
        form.addRow(tr("Seats"), self.seats)
        form.addRow(tr("Rotation"), self.rotation)
        form.addRow("", self.long_sides)
        layout.addLayout(form)

        layout.addWidget(QLabel(tr("Seats (assign people):")))
        self.seat_table = QTableWidget(0, 2)
        self.seat_table.setHorizontalHeaderLabels([tr("Seat"), tr("Person")])
        self.seat_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.seat_table.verticalHeader().hide()
        layout.addWidget(self.seat_table, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.names = sorted(project.names(), key=str.lower)
        self.assigned = {c: project.person_at(spec.id, c) for c in range(spec.seats)}
        self.shape.currentIndexChanged.connect(self._shape_changed)
        self.seats.valueChanged.connect(self._fill_seats)
        self._shape_changed()
        self._fill_seats()

    @staticmethod
    def _metres(value):
        box = QDoubleSpinBox(minimum=0.3, maximum=50, singleStep=0.1, decimals=2, suffix=" m")
        box.setValue(value)
        return box

    def _shape_changed(self):
        shape = self.shape.currentData()
        self.length_label.setText(tr("Diameter") if shape == "round" else tr("Length"))
        self.width.setEnabled(shape != "round")
        self.long_sides.setEnabled(shape == "rect")

    def _fill_seats(self):
        for row in range(self.seat_table.rowCount()):  # remember choices before rebuilding
            box = self.seat_table.cellWidget(row, 1)
            self.assigned[row] = None if box.currentText() in ("", tr("(empty)")) else box.currentText()
        self.seat_table.setRowCount(self.seats.value())
        for chair in range(self.seats.value()):
            self.seat_table.setItem(chair, 0, _readonly(tr("Seat {n}", n=chair + 1)))
            box = QComboBox()
            box.addItem(tr("(empty)"))
            box.addItems(self.names)
            box.setEditable(True)  # type to search
            box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            current = self.assigned.get(chair)
            box.setCurrentText(current if current else tr("(empty)"))
            self.seat_table.setCellWidget(chair, 1, box)

    def accept(self):
        chosen = {}
        for chair in range(self.seat_table.rowCount()):
            text = self.seat_table.cellWidget(chair, 1).currentText().strip()
            if text and text != tr("(empty)"):
                if text not in self.names:
                    QMessageBox.warning(self, tr("Unknown person"),
                                        tr("Seat {n}: there is no person '{name}'.", n=chair + 1, name=text))
                    return
                if text in chosen.values():
                    QMessageBox.warning(self, tr("Twice"), tr("'{name}' is assigned to more than one seat.", name=text))
                    return
                chosen[chair] = text
        if not self.name.text().strip():
            QMessageBox.warning(self, tr("Name"), tr("The table needs a name."))
            return
        s = self.spec
        s.name, s.number = self.name.text().strip(), self.number.value()
        s.shape = self.shape.currentData()
        s.length = self.length.value()
        s.width = self.length.value() if s.shape == "round" else self.width.value()
        s.seats, s.rotation, s.long_sides_only = self.seats.value(), self.rotation.value(), self.long_sides.isChecked()
        self.chosen = chosen
        super().accept()


def apply_table_edit(project, spec, chosen, is_new):
    """Write an accepted TableEditor result into the project."""
    if is_new:
        project.tables.append(spec)
    else:
        index = next(i for i, t in enumerate(project.tables) if t.id == spec.id)
        project.tables[index] = spec
    for name, (tid, _) in list(project.seat_of.items()):  # people removed from this table's list
        if tid == spec.id and name not in chosen.values():
            project.unseat(name)
    for chair, name in chosen.items():
        project.seat_of.pop(name, None)
        project.seat_of[name] = (spec.id, chair)
    project.prune_seats()


def _readonly(text):
    item = QTableWidgetItem(text)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    return item


class PersonPicker(QDialog):
    """Choose a person for a seat; unseated people come first."""

    def __init__(self, parent, project, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(320, 420)
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText=tr("Search name or tag…"))
        layout.addWidget(self.search)
        self.list = QListWidget()
        layout.addWidget(self.list, 1)
        hint = QHBoxLayout()
        hint.addWidget(QLabel(tr("Unseated people are listed first.")))
        layout.addLayout(hint)
        unseated = set(project.unseated())
        order = sorted(project.people, key=lambda p: (p.name not in unseated, p.name.lower()))
        for person in order:
            label = person.name + ("" if person.name in unseated else "   (seated)")
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, person.name)
            item.setData(Qt.ItemDataRole.UserRole + 1, " ".join([person.name, *person.tags]).lower())
            if person.name in unseated:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.list.addItem(item)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._choose_first)
        self.list.itemActivated.connect(self._choose)
        self.chosen = None

    def _filter(self, text):
        text = text.lower().strip()
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(text not in item.data(Qt.ItemDataRole.UserRole + 1))

    def _choose_first(self):
        for i in range(self.list.count()):
            if not self.list.item(i).isHidden():
                self._choose(self.list.item(i))
                return

    def _choose(self, item):
        self.chosen = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
