"""Export: draws the seating plan and the name list onto pages, for the preview, printer, PDF and PNG.

All of them use the same pages: page_painters() returns one draw function per page, working in
UNITS per millimetre on an area of the given size. Only paint_printer() and save_png() know the device.
"""

import unicodedata
from dataclasses import asdict, dataclass, fields

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsScene

from i18n import tr
from room_view import TableItem, tag_colors

UNITS = 10  # drawing units per millimetre
MARGIN = 10  # page margin in mm
PAPERS = {"A4": QPageSize.PageSizeId.A4, "A3": QPageSize.PageSizeId.A3, "Letter": QPageSize.PageSizeId.Letter}
MAX_TILES = 4  # columns or rows
MIN_OVERLAP = 10 * UNITS  # neighbouring pages show at least this much of the same part of the room
GUTTER = 7 * UNITS  # strip around a tile for the arrows to its neighbours
FOOTER = 6 * UNITS
ROW = 7 * UNITS  # height of a name list row
INK, GREY = QColor("#111"), QColor("#777")


@dataclass
class ExportOptions:
    """Saved with the plan. title None = file name and date of the day of the export."""

    paper: str = "A4"
    landscape: bool = True
    cols: int = 1
    rows: int = 1
    name_list: bool = True
    blank_placeholders: bool = False
    title: str | None = None

    @classmethod
    def from_dict(cls, data):
        options = cls(**{f.name: data[f.name] for f in fields(cls) if f.name in data})
        options.paper = options.paper if options.paper in PAPERS else "A4"
        options.cols, options.rows = (min(max(int(n), 1), MAX_TILES) for n in (options.cols, options.rows))
        return options

    to_dict = asdict

    def page_layout(self):
        orientation = QPageLayout.Orientation.Landscape if self.landscape else QPageLayout.Orientation.Portrait
        return QPageLayout(QPageSize(PAPERS[self.paper]), orientation, QMarginsF(MARGIN, MARGIN, MARGIN, MARGIN),
                           QPageLayout.Unit.Millimeter)


class PlanScene:
    """The room as it is printed: no grid, no locks, no selection, no red overlap marks."""

    show_locks = False

    def __init__(self, project, blank_placeholders=False):
        self.project, self.blank_placeholders = project, blank_placeholders
        self.colors = tag_colors(project.colour_indices())
        self.scene = QGraphicsScene()
        self.items = [TableItem(self, spec, table, set())
                      for spec, table in zip(project.tables, project.built_tables())]
        self.area, self.block_w, self.block_h = QRectF(), 0, 0
        for item in self.items:
            item.add_to(self.scene)
            self.area = self.area.united(item.mapRectToScene(item.box()))
            for seat in item.seat_items:
                self.area = self.area.united(seat.sceneBoundingRect())
                self.block_w = max(self.block_w, seat.block.width())
                self.block_h = max(self.block_h, seat.block.height())
        self.area.adjust(-5, -5, 5, 5)


# --- name list ---------------------------------------------------------------------------

def split_name(name):
    """(last name, first names); a single name counts as first name."""
    first, _, last = name.strip().rpartition(" ")
    return (last, first) if first else ("", last)


def _sort_key(text):
    """Sort umlauts and accents like their base letters (Ö like O)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))


def list_rows(project, blank_placeholders=False):
    """[(last name, first name, table, seat)] of all seated people, sorted by last name.
    A placeholder follows its host; with blank_placeholders its name is left empty."""
    rows = []
    for person in project.people:
        if person.name not in project.seat_of:
            continue
        table_id, chair = project.seat_of[person.name]
        spec = project.table(table_id)
        default_names = ("", f"Table {spec.number}", f"Tisch {spec.number}")
        table = str(spec.number) if spec.name.strip() in default_names else f"{spec.number} · {spec.name}"
        last, first = split_name(person.name)
        key = (_sort_key(last or first), _sort_key(first), 0, "")
        if person.placeholder:
            last, first = "", person.name
            key = (_sort_key(first), "", 1, "")
            if person.guest_of:
                host_last, host_first = split_name(person.guest_of)
                key = (_sort_key(host_last or host_first), _sort_key(host_first), 1, _sort_key(first))
            if blank_placeholders:
                first = ""
        rows.append((key, (last, first, table, str(chair + 1))))
    return [row for _, row in sorted(rows, key=lambda r: r[0])]


# --- pages -------------------------------------------------------------------------------

def tile_layout(area, block_w, block_h, cols, rows, width, height):
    """(scale, step_x, step_y, left, top): how to spread `area` (scene) over cols x rows pages.

    Tile (c, r) shows the canvas from (c * step_x, r * step_y), size width x height; the room starts
    at (left, top) on the canvas. The overlap is as large as the largest name block, so a name
    cut off at the edge of one page is complete on the next one."""
    scales = []
    for n, page, size, block in ((cols, width, area.width(), block_w), (rows, height, area.height(), block_h)):
        scales.append(n * page / (size + (n - 1) * block))
        scales.append((n * page - (n - 1) * MIN_OVERLAP) / size)
    scale = min(scales)
    step_x = width - max(MIN_OVERLAP, block_w * scale)
    step_y = height - max(MIN_OVERLAP, block_h * scale)
    left = (width + (cols - 1) * step_x - area.width() * scale) / 2
    top = (height + (rows - 1) * step_y - area.height() * scale) / 2
    return scale, step_x, step_y, left, top


def _font(mm, bold=False):
    font = QFont("Sans")
    font.setPixelSize(round(mm * UNITS))
    font.setBold(bold)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)  # same letter widths at every scale
    return font


def _text(p, rect, text, font, align=Qt.AlignmentFlag.AlignLeft, color=INK):
    p.setFont(font)
    p.setPen(color)
    text = QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, rect.width())
    p.drawText(rect, align | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, text)


def _legend_lines(colors, max_width):
    """Break the tag legend into lines: [[(tag, color, width), ...], ...]."""
    metrics = QFontMetricsF(_font(3.2))
    lines, used = [[]], 0
    for tag, color in colors.items():
        width = min(metrics.horizontalAdvance(tag) + 75, max_width)  # swatch, gaps and text
        if lines[-1] and used + width > max_width:
            lines.append([])
            used = 0
        lines[-1].append((tag, color, width))
        used += width
    return lines


def _draw_header(p, width, title, legend=()):
    _text(p, QRectF(0, 0, width * (0.5 if any(legend) else 1), 80), title, _font(5, bold=True))
    for i, line in enumerate(legend):
        x, y = width - sum(w for _, _, w in line), i * 50 + 15
        for tag, color, w in line:
            p.setPen(QPen(GREY, 1))
            p.setBrush(color)
            p.drawRect(QRectF(x + 20, y + 8, 34, 34))
            _text(p, QRectF(x + 62, y, w - 62, 50), tag, _font(3.2))
            x += w


def _draw_arrow(p, rect, dx, dy, number):
    """A small arrow with the neighbour's page number, centred in rect (part of the gutter)."""
    c = rect.center()
    side = QPointF(0, 28) if dx else QPointF(32, 0)
    tip, base = c - side + QPointF(dx, dy) * 16, c - side - QPointF(dx, dy) * 12
    across = QPointF(dy, dx) * 14
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(GREY)
    p.drawPolygon(QPolygonF([tip, base + across, base - across]))
    p.setBrush(Qt.BrushStyle.NoBrush)
    _text(p, QRectF(c.x() + side.x() / 2 - 35, c.y() + side.y() / 2 - 25, 70, 50), str(number), _font(3.6),
          Qt.AlignmentFlag.AlignHCenter, GREY)


def page_painters(project, options, title, width, height):
    """[draw(painter)] for every page of a printable area of width x height units."""
    pages = []
    plan = PlanScene(project, options.blank_placeholders)
    legend = _legend_lines(plan.colors, width / 2)
    header = max(90, len(legend) * 50 + 30)
    tiled = options.cols * options.rows > 1
    gutter = GUTTER if tiled else 0
    view = QRectF(gutter, header + gutter, width - 2 * gutter, height - header - FOOTER - 2 * gutter)

    def footer(p, number):
        _text(p, QRectF(0, height - FOOTER, width, FOOTER), f"{number} / {len(pages)}", _font(3.2),
              Qt.AlignmentFlag.AlignRight, GREY)

    scale, step_x, step_y, left, top = tile_layout(plan.area, plan.block_w, plan.block_h, options.cols, options.rows,
                                                   view.width(), view.height())

    def draw_tile(p, col, row):
        number = row * options.cols + col + 1
        _draw_header(p, width, title, legend)
        source = QRectF(plan.area.left() + (col * step_x - left) / scale, plan.area.top() + (row * step_y - top) / scale,
                        view.width() / scale, view.height() / scale)
        p.save()
        plan.scene.render(p, view, source, Qt.AspectRatioMode.KeepAspectRatio)
        p.restore()
        if tiled:
            p.setPen(QPen(QColor("#bbb"), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(view)
        for dx, dy, there, rect in (
                (-1, 0, col > 0, QRectF(0, view.top(), gutter, view.height())),
                (1, 0, col < options.cols - 1, QRectF(view.right(), view.top(), gutter, view.height())),
                (0, -1, row > 0, QRectF(view.left(), header, view.width(), gutter)),
                (0, 1, row < options.rows - 1, QRectF(view.left(), view.bottom(), view.width(), gutter))):
            if there:
                _draw_arrow(p, rect, dx, dy, number + dx + dy * options.cols)
        footer(p, number)

    for row in range(options.rows):
        for col in range(options.cols):
            pages.append(lambda p, col=col, row=row: draw_tile(p, col, row))

    if options.name_list:
        rows = list_rows(project, options.blank_placeholders)
        per_page = max(1, int((height - 100 - ROW - FOOTER - 20) // ROW))
        columns = [(tr("Last name"), 0.32), (tr("First name"), 0.36), (tr("Table"), 0.2), (tr("Seat"), 0.12)]

        def draw_list(p, part, number):
            _draw_header(p, width, title)
            y = 100
            for i, line in enumerate([[name for name, _ in columns], *part]):
                x = 0
                for text, (_, share) in zip(line, columns):
                    _text(p, QRectF(x + 10, y, width * share - 20, ROW), text, _font(3.8, bold=i == 0))
                    x += width * share
                y += ROW
                p.setPen(QPen(INK if i == 0 else QColor("#ccc"), 3 if i == 0 else 1))
                p.drawLine(QPointF(0, y), QPointF(width, y))
            footer(p, number)

        for start in range(0, max(len(rows), 1), per_page):
            pages.append(lambda p, part=rows[start:start + per_page], number=len(pages) + 1: draw_list(p, part, number))
    return pages


# --- devices -----------------------------------------------------------------------------

def paint_printer(printer, project, options, title):
    """Paint all pages on a QPrinter (preview, real printer or PDF); uses the paper set on the printer."""
    unit = printer.resolution() / 25.4 / UNITS  # device pixels per drawing unit
    area = printer.pageLayout().paintRectPixels(printer.resolution())
    pages = page_painters(project, options, title, area.width() / unit, area.height() / unit)
    first, last = printer.fromPage() or 1, printer.toPage() or len(pages)  # 0 = all
    painter = QPainter()
    if not painter.begin(printer):
        raise OSError(tr("The file or printer cannot be written to. Is the file open in another program?"))
    for i, draw in enumerate(pages[first - 1:last]):
        if i and not printer.newPage():
            painter.end()
            raise OSError(tr("Printing was stopped."))
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(unit, unit)
        draw(painter)
        painter.restore()
    if not painter.end():
        raise OSError(tr("Printing was stopped."))


def png_paths(path, n):
    """plan.png for one page, else plan-1.png, plan-2.png, ..."""
    return [path] if n == 1 else [path.with_name(f"{path.stem}-{i + 1}{path.suffix}") for i in range(n)]


def png_pages(project, options, title):
    area = options.page_layout().paintRect(QPageLayout.Unit.Millimeter)
    return page_painters(project, options, title, area.width() * UNITS, area.height() * UNITS)


def save_png(path, project, options, title, dpi):
    """One PNG per page, each as large as the paper at `dpi`. Returns the written paths."""
    size = options.page_layout().fullRectPixels(dpi).size()
    pages = png_pages(project, options, title)
    paths = png_paths(path, len(pages))
    for target, draw in zip(paths, pages):
        image = QImage(size, QImage.Format.Format_RGB32)
        image.setDotsPerMeterX(round(dpi / 0.0254))
        image.setDotsPerMeterY(round(dpi / 0.0254))
        image.fill(Qt.GlobalColor.white)
        painter = QPainter(image)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        unit = dpi / 25.4 / UNITS
        painter.scale(unit, unit)
        painter.translate(MARGIN * UNITS, MARGIN * UNITS)
        draw(painter)
        painter.end()
        if not image.save(str(target), "PNG"):
            raise OSError(tr("Could not write {path}", path=target))
    return paths
