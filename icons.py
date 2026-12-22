"""Pictograms for all symbol buttons, drawn with the same pen so they look like one set.

Every symbol button is made by symbol_button(): same size, same line width, same colour, and
always a tooltip saying what it does.
"""

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QToolButton

SIZE = 32  # button size in pixels
ICON = 20  # drawn area inside the button
LINE = 2.0


def _dots(p, path, n, closed):
    """n round dots evenly along path (a pen dash pattern looks ragged at icon size)."""
    old_pen, old_brush = p.pen(), p.brush()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(old_pen.color())
    steps = n if closed else n - 1  # a closed path must not put a dot twice on its start
    for i in range(n):
        p.drawEllipse(path.pointAtPercent(i / steps), LINE * 0.6, LINE * 0.6)
    p.setPen(old_pen)
    p.setBrush(old_brush)


def _draw(kind, p, c):
    """Draw pictogram `kind` into a ICON x ICON square, centre c."""
    r = ICON / 2 - 2
    if kind == "plus":
        p.drawLine(QPointF(c.x() - r, c.y()), QPointF(c.x() + r, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - r), QPointF(c.x(), c.y() + r))
    elif kind in ("add_person", "add_placeholder", "add_table"):  # the object, with a small + at the top right
        if kind in ("add_person", "add_placeholder"):  # head + shoulders
            head = QPainterPath()
            head.addEllipse(QPointF(c.x() - r * 0.3, c.y() - r * 0.35), r * 0.35, r * 0.35)
            body = QPainterPath(QPointF(c.x() - r * 1.0, c.y() + r))
            body.cubicTo(QPointF(c.x() - r * 1.0, c.y() + r * 0.1), QPointF(c.x() + r * 0.4, c.y() + r * 0.1),
                         QPointF(c.x() + r * 0.4, c.y() + r))
            for path, dots, closed in ((head, 6, True), (body, 7, False)):
                if kind == "add_person":
                    p.drawPath(path)
                else:  # dotted outline: someone whose name is not known yet
                    _dots(p, path, dots, closed)
        else:  # table seen slightly from above, like the chair in the app icon
            back, front, foot = c.y() + r * 0.05, c.y() + r * 0.45, c.y() + r
            top = [QPointF(c.x() - r * 0.55, back), QPointF(c.x() + r * 0.75, back),
                   QPointF(c.x() + r * 0.45, front), QPointF(c.x() - r * 1.0, front)]
            p.drawPolygon(QPolygonF(top))
            for x in (c.x() - r * 1.0, c.x() + r * 0.45):  # front legs
                p.drawLine(QPointF(x, front), QPointF(x, foot))
            p.drawLine(QPointF(c.x() + r * 0.75, back), QPointF(c.x() + r * 0.75, c.y() + r * 0.75))  # back leg
        px, py, pr = c.x() + r * 0.65, c.y() - r * 0.6, r * 0.35
        p.drawLine(QPointF(px - pr, py), QPointF(px + pr, py))
        p.drawLine(QPointF(px, py - pr), QPointF(px, py + pr))
    elif kind == "home":  # house: roof + body with a door
        p.drawPolyline(QPolygonF([QPointF(c.x() - r, c.y()), QPointF(c.x(), c.y() - r), QPointF(c.x() + r, c.y())]))
        p.drawPolyline(QPolygonF([QPointF(c.x() - r * 0.7, c.y() - r * 0.2), QPointF(c.x() - r * 0.7, c.y() + r),
                                  QPointF(c.x() + r * 0.7, c.y() + r), QPointF(c.x() + r * 0.7, c.y() - r * 0.2)]))
        p.drawRect(QRectF(c.x() - r * 0.2, c.y() + r * 0.35, r * 0.4, r * 0.65))
    elif kind == "zoom":  # magnifying glass
        lens = QPointF(c.x() - r * 0.2, c.y() - r * 0.2)
        p.drawEllipse(lens, r * 0.6, r * 0.6)
        p.drawLine(QPointF(lens.x() + r * 0.45, lens.y() + r * 0.45), QPointF(c.x() + r, c.y() + r))
    elif kind == "help":
        font = p.font()
        font.setPixelSize(ICON - 2)
        font.setBold(True)
        p.setFont(font)
        p.drawText(QRectF(c.x() - r - 2, c.y() - r - 2, 2 * r + 4, 2 * r + 4), Qt.AlignmentFlag.AlignCenter, "?")
    elif kind in ("collapse", "expand"):  # double chevron » / «
        d = 1 if kind == "collapse" else -1
        for off in (-r * 0.45, r * 0.45):
            x = c.x() + off - d * r * 0.25
            p.drawPolyline(QPolygonF([QPointF(x, c.y() - r * 0.7), QPointF(x + d * r * 0.5, c.y()),
                                      QPointF(x, c.y() + r * 0.7)]))
    elif kind == "gear":
        teeth = 8
        path = QPainterPath()
        for i in range(teeth * 2):
            a = math.pi * i / teeth
            radius = r if i % 2 == 0 else r * 0.72
            for da in (-0.17, 0.17):
                pt = QPointF(c.x() + radius * math.cos(a + da), c.y() + radius * math.sin(a + da))
                path.moveTo(pt) if path.elementCount() == 0 else path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(c, r * 0.3, r * 0.3)
    elif kind == "stop":  # white square on a red circle
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(Qt.GlobalColor.red)
        p.drawEllipse(c, r + 1, r + 1)
        p.setBrush(Qt.GlobalColor.white)
        p.drawRect(QRectF(c.x() - r * 0.4, c.y() - r * 0.4, r * 0.8, r * 0.8))
    else:
        raise ValueError(f"unknown pictogram {kind}")


def icon(kind):
    pixmap = QPixmap(ICON * 2, ICON * 2)  # drawn at 2x for sharp edges on high-DPI screens
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QApplication.palette().windowText().color(), LINE)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    _draw(kind, p, QPointF(ICON / 2, ICON / 2))
    p.end()
    return QIcon(pixmap)


def symbol_button(kind, tooltip, slot=None):
    """A square button with pictogram `kind`; the tooltip says what it does."""
    button = QToolButton()
    button.setIcon(icon(kind))
    button.setIconSize(QSize(ICON, ICON))
    button.setFixedSize(SIZE, SIZE)
    button.setToolTip(tooltip)
    if slot:
        button.clicked.connect(slot)
    return button
