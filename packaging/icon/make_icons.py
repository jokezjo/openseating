"""Draws the app icon (app.png/.ico/.icns) and the installer icon (setup.png/.ico) from the chair sketch.
Run: .venv/bin/python packaging/icon/make_icons.py"""
import struct
import sys
from pathlib import Path
from PySide6.QtCore import QBuffer, QLineF, QPointF, QRectF, Qt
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
        cx = 850
        shaft, head = QLineF(cx, 90, cx, 270), [QPointF(cx - 80, 195), QPointF(cx, 275), QPointF(cx + 80, 195)]
        for color, width in [(bg, 110), (QColor("#2f80ed"), 52)]:  # background border first, so it stands apart
            p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawLine(shaft)
            p.drawPolyline(QPolygonF(head))
    p.end()
    return img


def png_bytes(img, size):
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    img.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(buffer, "PNG")
    return bytes(buffer.data())


def save_ico(img, path, sizes=(256, 64, 48, 32, 24, 16)):
    """Windows .ico with several sizes, each stored as PNG (Qt itself writes only one size)."""
    pngs = [png_bytes(img, size) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset, entries = 6 + 16 * len(sizes), b""
    for size, png in zip(sizes, pngs):
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    path.write_bytes(header + entries + b"".join(pngs))


def save_icns(img, path):
    """macOS .icns: one PNG per size; the four-letter type tells macOS the size (@2x = for Retina screens)."""
    types = [(b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic13", 256), (b"ic08", 256), (b"ic14", 512),
             (b"ic09", 512), (b"ic10", 1024)]
    entries = b""
    for kind, size in types:
        png = png_bytes(img, size)
        entries += kind + struct.pack(">I", len(png) + 8) + png
    path.write_bytes(b"icns" + struct.pack(">I", len(entries) + 8) + entries)


app = QGuiApplication(sys.argv)
for name, dark, arrow in [("app", False, False), ("setup", True, True)]:
    img = draw(dark, arrow)
    img.save(str(HERE / f"{name}.png"))
    save_ico(img, HERE / f"{name}.ico")
    if name == "app":
        save_icns(img, HERE / "app.icns")
