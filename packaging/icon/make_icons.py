"""Draws the app icon (app.png/.ico) and the installer icon (setup.png/.ico) from the chair sketch.
Run: .venv/bin/python packaging/icon/make_icons.py"""
import sys
from pathlib import Path
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

SIZE = 1024
HERE = Path(__file__).parent
# chair in sketch coordinates (x 60..490, y 60..630): back, seat, legs
LINES = [
    [(180, 320), (180, 60), (490, 60), (490, 540)],  # backrest + back right leg
    [(180, 320), (490, 320), (375, 410), (60, 410), (180, 320)],  # seat
    [(60, 410), (60, 630)], [(375, 410), (375, 630)], [(180, 410), (180, 560)],  # front legs, back left leg
]


def draw(dark, arrow):
    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    bg, fg = (QColor("#1d1d1f"), QColor("white")) if dark else (QColor("white"), QColor("#1d1d1f"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(16, 16, SIZE - 32, SIZE - 32), 200, 200)  # rounded tile
    if not dark:  # thin outline so the white tile is visible on white backgrounds
        p.setPen(QPen(QColor("#d0d0d0"), 6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(19, 19, SIZE - 38, SIZE - 38), 197, 197)
    scale, ox, oy = 1.2, SIZE / 2 - 275 * 1.2, SIZE / 2 - 345 * 1.2
    p.setPen(QPen(fg, 62, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for line in LINES:
        p.drawPolyline(QPolygonF([QPointF(ox + x * scale, oy + y * scale) for x, y in line]))
    if arrow:  # blue download arrow, top right
        blue, cx = QColor("#2f80ed"), 800
        p.setPen(QPen(blue, 56, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QLineF(cx, 110, cx, 300))
        p.drawPolyline(QPolygonF([QPointF(cx - 85, 220), QPointF(cx, 305), QPointF(cx + 85, 220)]))
    p.end()
    return img


app = QGuiApplication(sys.argv)
for name, dark, arrow in [("app", False, False), ("setup", True, True)]:
    img = draw(dark, arrow)
    img.save(str(HERE / f"{name}.png"))
    img.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(str(HERE / f"{name}.ico"))
