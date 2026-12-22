"""The room on screen: tables, chairs and name blocks, with zoom, pan, move, rotate and resize.

Scene units: PX pixels per metre. Room y points up, screen y points down, so a room point
(x, y) is drawn at (x * PX, -y * PX), and a room rotation r (counterclockwise) is Qt rotation -r.
"""

import math

import numpy as np
from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QGraphicsItem, QGraphicsScene, QGraphicsView, QMenu, QMessageBox

from room import rotate
from i18n import tr

PX = 100  # pixels per metre
PERSON_MIME = "application/x-sitzordnung-person"
CHAIR_RADIUS = 0.1 * PX  # empty chair circle
NUMBER_BOX = 0.2 * PX  # half size of the box the chair number is drawn in (number keeps its size)
LOCK_SIZE = 12
BLANK_WIDTH = 60  # writing space of an empty placeholder block
PAD = 3  # padding inside a name block
HANDLE = 8  # size of a resize handle in pixels
ROTATE_GAP = 40  # distance of the rotation handle from the table
MIN_SIZE = 0.3  # metres
TABLE_FILL, TABLE_EDGE = QColor("#e9dcc0"), QColor("#7a6a4f")
TAG_COLORS = ["#8ecae6", "#ffb703", "#90be6d", "#f28482", "#cdb4db", "#f4a261", "#80ed99",
              "#ffd6a5", "#a0c4ff", "#e9c46a", "#bdb2ff", "#caffbf"]
NO_TAG_COLOR = "#f1f1f1"


def short_name(name):
    """First name, middle names as initials, last name: "Anna Maria Schmidt" -> "Anna M. Schmidt"."""
    parts = name.split()
    if len(parts) <= 2:
        return name
    return " ".join([parts[0], *(p[0] + "." for p in parts[1:-1]), parts[-1]])


def tag_colors(indices):
    """{tag: QColor} from the project's {tag: palette index}."""
    return {t: QColor(TAG_COLORS[i % len(TAG_COLORS)]) for t, i in indices.items()}


def to_scene(x, y):
    return QPointF(x * PX, -y * PX)


def draw_lock(painter, rect, locked):
    """A small padlock; open = shackle lifted to one side."""
    painter.save()
    painter.setPen(QPen(QColor("#333"), 1.4))
    painter.setBrush(QColor("#333") if locked else QColor("#fff"))
    body = QRectF(rect.left() + 2, rect.center().y() - 1, rect.width() - 4, rect.height() / 2 + 1)
    painter.drawRoundedRect(body, 1.5, 1.5)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    w = body.width() - 4
    shackle = QRectF(body.left() + 2, rect.top() + 1, w, rect.height() / 2 + 2)
    if not locked:
        shackle.translate(w / 2, -2)
    painter.drawArc(shackle, 0, 180 * 16)
    painter.restore()


def name_lines(name, host=None):
    """("Richard P.", "Feynman"): first name (+ middle initials) above the last name.
    A placeholder named after its host keeps the host on one line: ("Anna Schmidt's", "Guest 1")."""
    if host and host in name:
        before, after = name.split(host, 1)
        glued, _, rest = after.partition(" ")  # "'s" belongs to the host's line
        lines = (before.strip(), short_name(host) + glued, rest.strip())
        return tuple(line for line in lines if line)
    parts = short_name(name).split()
    return (" ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else (name,)


class SeatItem(QGraphicsItem):
    """One chair, and the name block of whoever sits there, drawn on top of the chair.
    A top-level item (not a child of its table) so name blocks are always above every table;
    the table moves its seats along while it is dragged or rotated. Text is always horizontal."""

    def __init__(self, view, table_item, chair, local, overlapping):
        super().__init__()
        self.view, self.table_item, self.chair, self.local = view, table_item, chair, local
        self.overlapping = overlapping
        self.setZValue(10)
        self.setAcceptDrops(True)
        self.press = None
        self.drop_hover = False
        self.name = self.person()
        self.font = QFont("Sans")
        self.font.setPixelSize(11)
        self._layout()

    def _layout(self):
        """Block = [number. | first line / last line | lock], centred on the chair."""
        if not self.name:
            self.block = QRectF()
            return
        metrics = QFontMetricsF(self.font)
        person = self.view.project.person(self.name)
        blank = person.placeholder and self.view.blank_placeholders  # export: room to write the name in by hand
        self.lines = ("", "") if blank else name_lines(self.name, person.guest_of if person.placeholder else None)
        self.number = f"{self.chair + 1}."
        self.number_w = metrics.horizontalAdvance(self.number)
        text_w = BLANK_WIDTH if blank else max(metrics.horizontalAdvance(line) for line in self.lines)
        self.line_h = metrics.height()
        lock = LOCK_SIZE + PAD if self.view.show_locks else 0
        width = PAD + self.number_w + PAD + text_w + lock + PAD
        height = max(len(self.lines) * self.line_h, LOCK_SIZE) + 2 * PAD
        self.block = QRectF(-width / 2, -height / 2, width, height)

    def lock_rect(self):
        return QRectF(self.block.right() - PAD - LOCK_SIZE, -LOCK_SIZE / 2, LOCK_SIZE, LOCK_SIZE)

    def boundingRect(self):
        chair = QRectF(-NUMBER_BOX, -NUMBER_BOX, 2 * NUMBER_BOX, 2 * NUMBER_BOX)
        return chair.united(self.block).adjusted(-3, -3, 3, 3)

    def shape(self):
        path = QPainterPath()
        path.addEllipse(QPointF(0, 0), NUMBER_BOX, NUMBER_BOX)  # click/drop target keeps the old size
        if self.name:
            path.addRect(self.block)
        return path

    def person(self):
        return self.view.project.person_at(self.table_item.spec.id, self.chair)

    def follow_table(self):
        self.setPos(self.table_item.mapToScene(self.local))

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = QPen(QColor("#d00000"), 3) if self.overlapping else QPen(QColor("#666"), 1)
        if not self.name:
            painter.setPen(edge)
            painter.setBrush(QColor("#ffe08a") if self.drop_hover else QColor("#d9d9d9"))
            painter.drawEllipse(QPointF(0, 0), CHAIR_RADIUS, CHAIR_RADIUS)
            painter.setPen(QColor("#555"))
            font = QFont("Sans")
            font.setPixelSize(9)  # pixels, not points: points would grow with a printer's resolution
            painter.setFont(font)
            painter.drawText(QRectF(-NUMBER_BOX, -NUMBER_BOX, 2 * NUMBER_BOX, 2 * NUMBER_BOX),
                             Qt.AlignmentFlag.AlignCenter, str(self.chair + 1))
            return
        person = self.view.project.person(self.name)
        block = self.block
        colors = [self.view.colors[t] for t in person.tags if t in self.view.colors] or [QColor(NO_TAG_COLOR)]
        stripe = block.width() / len(colors)  # several tags: vertical stripes side by side
        painter.setPen(Qt.PenStyle.NoPen)
        for i, color in enumerate(colors):
            painter.setBrush(QColor("#ffe08a") if self.drop_hover else color)
            painter.drawRect(QRectF(block.left() + i * stripe, block.top(), stripe, block.height()))
        if self.overlapping:
            painter.setPen(edge)
        else:
            pen = QPen(QColor("#222"), 2 if person.locked and self.view.show_locks else 1)
            if person.placeholder:  # name not known yet
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(block)
        painter.setPen(QColor("#111"))
        font = QFont(self.font)
        font.setItalic(person.placeholder)
        painter.setFont(font)
        x = block.left() + PAD
        painter.drawText(QRectF(x, block.top(), self.number_w, block.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.number)
        x += self.number_w + PAD
        top = -len(self.lines) * self.line_h / 2
        for i, line in enumerate(self.lines):
            painter.drawText(QRectF(x, top + i * self.line_h, block.right() - x, self.line_h),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, line)
        if self.view.show_locks:
            draw_lock(painter, self.lock_rect(), person.locked)

    # --- mouse: click = pick a person, drag = move/swap, lock = toggle, right click = menu
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press = event.pos()
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        name = self.person()
        if self.press is None or not name:
            return
        if (event.pos() - self.press).manhattanLength() < QApplication.startDragDistance():
            return
        self.press = None
        drag = QDrag(event.widget())
        mime = QMimeData()
        mime.setData(PERSON_MIME, name.encode())
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def mouseReleaseEvent(self, event):
        if self.press is None:
            return
        self.press = None
        name = self.person()
        if name and self.view.show_locks and self.lock_rect().adjusted(-3, -3, 3, 3).contains(event.pos()):
            person = self.view.project.person(name)
            person.locked = not person.locked
            self.view.commit()
            return
        self.view.pick_person(self.table_item.spec.id, self.chair)

    def contextMenuEvent(self, event):
        name = self.person()
        menu = QMenu()
        remove = menu.addAction(tr("Remove from seat"))
        remove.setEnabled(bool(name))
        lock = None
        if name:
            lock = menu.addAction(tr("Unlock") if self.view.project.person(name).locked else tr("Lock"))
        chosen = menu.exec(event.screenPos())
        if chosen is remove and name:
            self.view.project.unseat(name)
            self.view.commit()
        elif chosen is lock and lock is not None:
            person = self.view.project.person(name)
            person.locked = not person.locked
            self.view.commit()

    # --- drops from the people list or another seat
    def dragEnterEvent(self, event):
        ok = event.mimeData().hasFormat(PERSON_MIME)
        event.setAccepted(ok)
        self.drop_hover = ok
        self.update()

    def dragLeaveEvent(self, event):
        self.drop_hover = False
        self.update()

    def dropEvent(self, event):
        self.drop_hover = False
        name = bytes(event.mimeData().data(PERSON_MIME)).decode()
        self.view.project.place(name, self.table_item.spec.id, self.chair)
        event.acceptProposedAction()
        self.view.commit()


class TableItem(QGraphicsItem):
    """A table in its own unrotated frame (Qt rotates the item). Click selects it; then drag to
    move, drag the round handle to rotate (Shift: 15 degree steps), drag the dashed box's handles
    to resize. New sizes and angles are applied on mouse release."""

    def __init__(self, view, spec, table, overlaps):
        super().__init__()
        self.view, self.spec = view, spec
        self.setPos(to_scene(spec.x, spec.y))
        self.setRotation(-spec.rotation)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                      | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setZValue(0)
        if table.corners is not None:
            self.outline = QPolygonF([QPointF(x * PX, -y * PX) for x, y in table.corners])
            self.ellipse = None
        else:
            rx, ry = table.radii * PX
            self.ellipse = QRectF(-rx, -ry, 2 * rx, 2 * ry)
            self.outline = None
        self.half = QPointF(spec.length * PX / 2, (spec.length if spec.shape == "round" else spec.width) * PX / 2)
        self.mode, self.preview = None, None  # ("rotate",) / ("resize", sx, sy) while dragging a handle
        local = rotate(table.chairs - table.centre, -spec.rotation)  # chairs in the unrotated frame
        self.seat_items = [SeatItem(view, self, chair, QPointF(lx * PX, -ly * PX), (spec.id, chair) in overlaps)
                           for chair, (lx, ly) in enumerate(local)]

    def add_to(self, scene):
        scene.addItem(self)
        for seat in self.seat_items:
            scene.addItem(seat)
            seat.follow_table()

    def itemChange(self, change, value):
        if change in (QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged,
                      QGraphicsItem.GraphicsItemChange.ItemRotationHasChanged):
            for seat in getattr(self, "seat_items", []):
                seat.follow_table()
        return super().itemChange(change, value)

    def box(self):
        if self.preview is not None and self.mode[0] == "resize":
            return self.preview
        return QRectF(-self.half.x(), -self.half.y(), 2 * self.half.x(), 2 * self.half.y())

    def handles(self):
        """[(rect, sx, sy)]: sx/sy = which box sides the handle moves (0 = that axis stays)."""
        box = self.box()
        out = []
        for sx in (-1, 0, 1):
            for sy in (-1, 0, 1):
                if sx or sy:
                    x = box.center().x() + sx * box.width() / 2
                    y = box.center().y() + sy * box.height() / 2
                    out.append((QRectF(x - HANDLE / 2, y - HANDLE / 2, HANDLE, HANDLE), sx, sy))
        return out

    def rotate_handle(self):
        top = self.box().top() - ROTATE_GAP
        return QRectF(-7, top - 7, 14, 14)

    def boundingRect(self):
        return self.box().adjusted(-HANDLE, -ROTATE_GAP - 2 * HANDLE, HANDLE, HANDLE)

    def body(self):
        path = QPainterPath()
        if self.outline is not None:
            path.addPolygon(self.outline)
            path.closeSubpath()
        else:
            path.addEllipse(self.ellipse)
        return path

    def shape(self):
        path = self.body()
        if self.isSelected():
            for rect, _, _ in self.handles():
                path.addRect(rect)
            path.addEllipse(self.rotate_handle())
        return path

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(TABLE_EDGE, 2))
        painter.setBrush(TABLE_FILL)
        painter.save()
        box = self.box()  # while resizing: the preview size, so nothing is drawn outside boundingRect
        painter.scale(box.width() / (2 * self.half.x()), box.height() / (2 * self.half.y()))
        painter.drawPath(self.body())
        painter.restore()
        size = max(12, min(self.half.x(), self.half.y()) * 0.9)
        font = QFont("Sans")
        font.setPixelSize(int(size))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(122, 106, 79, 170))
        painter.save()  # keep the number upright, whatever the table's rotation
        painter.rotate(-self.rotation())
        painter.drawText(QRectF(-box.width(), -box.height(), 2 * box.width(), 2 * box.height()),
                         Qt.AlignmentFlag.AlignCenter, str(self.spec.number))
        painter.restore()
        if not self.isSelected():
            return
        painter.setPen(QPen(QColor("#1565c0"), 1, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self.box())
        painter.setPen(QPen(QColor("#1565c0"), 1))
        painter.setBrush(QColor("white"))
        for rect, _, _ in self.handles():
            painter.drawRect(rect)
        handle = self.rotate_handle()
        painter.drawLine(QPointF(0, self.box().top()), QPointF(0, handle.bottom()))
        painter.drawEllipse(handle)
        painter.drawArc(handle.adjusted(3, 3, -3, -3), 30 * 16, 270 * 16)

    def mousePressEvent(self, event):
        if self.isSelected() and event.button() == Qt.MouseButton.LeftButton:
            if self.rotate_handle().adjusted(-3, -3, 3, 3).contains(event.pos()):
                self.mode = ("rotate",)
                event.accept()
                return
            for rect, sx, sy in self.handles():
                if rect.adjusted(-3, -3, 3, 3).contains(event.pos()):
                    self.mode = ("resize", sx, sy)
                    event.accept()
                    return
        self.mode = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.mode is None:
            super().mouseMoveEvent(event)
            return
        self.prepareGeometryChange()
        if self.mode[0] == "rotate":
            d = event.scenePos() - self.pos()
            angle = math.degrees(math.atan2(-d.y(), d.x())) - 90  # the handle sits "above" the table
            step = 15 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            self.preview = int(round(angle / step) * step) % 360
            self.setRotation(-self.preview)
        else:
            _, sx, sy = self.mode
            p = event.pos()
            hx = abs(p.x()) if sx else self.half.x()
            hy = abs(p.y()) if sy else self.half.y()
            hx, hy = max(hx, MIN_SIZE * PX / 2), max(hy, MIN_SIZE * PX / 2)
            self.preview = QRectF(-hx, -hy, 2 * hx, 2 * hy)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.mode is None:
            super().mouseReleaseEvent(event)
            moved = False
            for item in self.scene().selectedItems():
                if isinstance(item, TableItem):
                    x, y = round(item.pos().x() / PX, 3), round(-item.pos().y() / PX, 3)
                    if (x, y) != (item.spec.x, item.spec.y):
                        item.spec.x, item.spec.y = x, y
                        moved = True
            if moved:
                self.view.commit()
            return
        if self.preview is not None:
            if self.mode[0] == "rotate":
                self.spec.rotation = self.preview
            else:
                length, width = self.preview.width() / PX, self.preview.height() / PX
                if self.spec.shape == "round" and abs(length - width) > 0.005:
                    self.spec.shape = "oval"
                self.spec.length, self.spec.width = round(length, 3), round(width, 3)
            self.view.commit()
        self.mode, self.preview = None, None

    def mouseDoubleClickEvent(self, event):
        self.view.edit_table(self.spec)


class RoomView(QGraphicsView):
    """Shows a Project's tables. Every edit calls commit(), which tells the main window."""

    zoomChanged = Signal(float)
    blank_placeholders = False  # only used by the export, see export.PlanScene

    def __init__(self, project, on_change, edit_table, pick_person):
        super().__init__()
        self.project, self.on_change = project, on_change
        self.edit_table, self.pick_person = edit_table, pick_person
        self.colors, self.show_locks, self.clipboard = {}, True, []
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)  # drag on empty space: select several tables
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.panning, self.pending_selection = None, None

    def commit(self):
        self.on_change()

    def refresh(self):
        """Rebuild all items from the project (keeps the selection)."""
        selected = {i.spec.id for i in self.scene().selectedItems() if isinstance(i, TableItem)}
        if self.pending_selection is not None:
            selected, self.pending_selection = self.pending_selection, None
        self.scene().clear()
        built = self.project.built_tables()
        overlaps = self.project.overlapping_seats(built) if built else set()
        self.colors = tag_colors(self.project.colour_indices())
        for spec, table in zip(self.project.tables, built):
            item = TableItem(self, spec, table, overlaps)
            item.add_to(self.scene())
            item.setSelected(spec.id in selected)
        if not built:
            hint = self.scene().addText(tr("Press + (bottom left) to add a table"))
            hint.setDefaultTextColor(QColor("#888"))
        area = self.scene().itemsBoundingRect()
        self.setSceneRect(area.adjusted(-3000, -3000, 3000, 3000))
        self.viewport().update()  # every item was replaced: repaint all, or old name blocks can leave traces

    def selected_specs(self):
        return [i.spec for i in self.scene().selectedItems() if isinstance(i, TableItem)]

    # --- grid: one line per metre
    def drawBackground(self, painter, rect):
        painter.fillRect(rect, QColor("#fafafa"))
        painter.setPen(QPen(QColor("#e6e6e6"), 0))
        left, top = math.floor(rect.left() / PX) * PX, math.floor(rect.top() / PX) * PX
        for x in np.arange(left, rect.right(), PX):
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
        for y in np.arange(top, rect.bottom(), PX):
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

    # --- zoom and pan
    def scale_factor(self):
        return self.transform().m11()

    def set_zoom(self, factor):
        factor = min(max(factor, 0.05), 5.0)
        self.scale(factor / self.scale_factor(), factor / self.scale_factor())
        self.zoomChanged.emit(self.scale_factor())

    def wheelEvent(self, event):
        self.set_zoom(self.scale_factor() * 1.15 ** (event.angleDelta().y() / 120))

    def reset_view(self):
        area = self.scene().itemsBoundingRect().adjusted(-40, -40, 40, 40)
        self.fitInView(area, Qt.AspectRatioMode.KeepAspectRatio)
        if self.scale_factor() > 2:
            self.set_zoom(2)
        self.zoomChanged.emit(self.scale_factor())

    def view_centre(self):
        """Room coordinates (metres) of the middle of the visible area."""
        c = self.mapToScene(self.viewport().rect().center())
        return round(c.x() / PX, 2), round(-c.y() / PX, 2)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.panning = event.position()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.panning is not None:
            delta = event.position() - self.panning
            self.panning = event.position()
            self.horizontalScrollBar().setValue(int(self.horizontalScrollBar().value() - delta.x()))
            self.verticalScrollBar().setValue(int(self.verticalScrollBar().value() - delta.y()))
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton and self.panning is not None:
            self.panning = None
            self.viewport().unsetCursor()
            return
        super().mouseReleaseEvent(event)

    # --- keys: Delete, Ctrl+C, Ctrl+V, Ctrl+A
    def keyPressEvent(self, event):
        specs = self.selected_specs()
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and specs:
            seated = [n for n, (tid, _) in self.project.seat_of.items() if tid in {s.id for s in specs}]
            if seated:
                answer = QMessageBox.question(self, tr("Delete tables"), tr(
                    "{n} people sit at the selected tables and will be unseated. Delete anyway?", n=len(seated)))
                if answer != QMessageBox.StandardButton.Yes:
                    return
            for spec in specs:
                self.project.remove_table(spec.id)
            self.commit()
        elif event.key() == Qt.Key.Key_C and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.clipboard = list(specs)
        elif event.key() == Qt.Key.Key_V and event.modifiers() & Qt.KeyboardModifier.ControlModifier and self.clipboard:
            copies = []
            for spec in self.clipboard:
                copy = self.project.copy_table(spec)
                self.project.tables.append(copy)
                copies.append(copy)
            self.clipboard = copies  # pasting again shifts further
            self.pending_selection = {c.id for c in copies}
            self.commit()
        elif event.key() == Qt.Key.Key_A and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            for item in self.scene().items():
                if isinstance(item, TableItem):
                    item.setSelected(True)
        else:
            super().keyPressEvent(event)
