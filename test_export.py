"""Export: name list, splitting over pages, and the written files."""

import os
import sys

import pytest

if sys.platform == "linux":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication

from export import MIN_OVERLAP, ExportOptions, list_rows, page_painters, paint_printer, png_paths, save_png, tile_layout
from people import Person
from project import Project


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def make_project():
    project = Project([Person("Zoe Adams", ["b"]), Person("Emil Özil"), Person("Paul Peters"), Person("Mia"),
                       Person("Not Seated")])
    project.tables = [project.new_table(seats=6)]
    project.tables.append(project.new_table(seats=4, name="Family", x=6, y=3, rotation=30))
    guest = project.add_placeholder("Zoe Adams")
    for name, seat in [("Zoe Adams", (1, 0)), ("Emil Özil", (1, 1)), ("Paul Peters", (2, 0)), ("Mia", (2, 1)), (guest, (1, 2))]:
        project.place(name, *seat)
    return project


def test_name_list_is_sorted_by_last_name_with_guests_after_their_host():
    project = make_project()
    assert list_rows(project) == [
        ("Adams", "Zoe", "1", "1"), ("", "Zoe Adams's Guest 1", "1", "3"), ("", "Mia", "2 · Family", "2"),
        ("Özil", "Emil", "1", "2"), ("Peters", "Paul", "2 · Family", "1")]
    assert list_rows(project, blank_placeholders=True)[1] == ("", "", "1", "3")


@pytest.mark.parametrize("cols, rows", [(1, 1), (2, 1), (2, 2), (4, 3)])
@pytest.mark.parametrize("area", [QRectF(-50, 20, 1000, 700), QRectF(0, 0, 300, 5000)])
def test_tiles_cover_the_room_and_every_name_is_complete_on_one_page(cols, rows, area):
    width, height, block_w, block_h = 2700, 1600, 90, 34
    scale, step_x, step_y, left, top = tile_layout(area, block_w, block_h, cols, rows, width, height)
    for n, page, step, start, size, block in ((cols, width, step_x, left, area.width(), block_w),
                                              (rows, height, step_y, top, area.height(), block_h)):
        assert start >= -1e-6 and start + size * scale <= page + (n - 1) * step + 1e-6  # the room fits
        assert page - step >= MIN_OVERLAP - 1e-6
        for i in range(200):  # a block anywhere in the room
            a = start + (size - block) * scale * i / 199
            assert any(t * step - 1e-6 <= a and a + block * scale <= t * step + page + 1e-6 for t in range(n))


def test_number_of_pages(app):
    project = make_project()
    count = lambda **o: len(page_painters(project, ExportOptions(**o), "T", 2700, 1900))  # noqa: E731
    assert count() == 2 and count(name_list=False) == 1 and count(cols=2, rows=2) == 5
    project.people += [Person(f"P{i} X") for i in range(60)]
    project.tables.append(project.new_table(seats=60, shape="round", length=20))
    for i in range(60):
        project.place(f"P{i} X", 3, i)
    assert count() > 2  # the list continues on more pages


def test_pdf_and_png_files_are_written(app, tmp_path):
    project = make_project()
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "plan.pdf"))
    options = ExportOptions(cols=2)
    printer.setPageLayout(options.page_layout())
    paint_printer(printer, project, options, "Title")
    assert (tmp_path / "plan.pdf").read_bytes().startswith(b"%PDF")
    paths = save_png(tmp_path / "plan.png", project, options, "Title", 50)
    assert [p.name for p in paths] == ["plan-1.png", "plan-2.png", "plan-3.png"]
    image = QImage(str(paths[0]))
    assert abs(image.width() - 297 / 25.4 * 50) < 2 and abs(image.height() - 210 / 25.4 * 50) < 2
    assert png_paths(tmp_path / "a.png", 1) == [tmp_path / "a.png"]
    with pytest.raises(OSError):
        save_png(tmp_path / "missing" / "plan.png", project, options, "Title", 50)


def test_export_settings_are_saved_with_the_plan_and_bad_values_repaired():
    project = make_project()
    project.export = ExportOptions(paper="A3", cols=3, blank_placeholders=True, title="Wedding").to_dict()
    loaded = Project.from_json(project.to_json())
    assert ExportOptions.from_dict(loaded.export) == ExportOptions(paper="A3", cols=3, blank_placeholders=True, title="Wedding")
    repaired = ExportOptions.from_dict({"paper": "B9", "cols": 99, "unknown": 1})
    assert (repaired.paper, repaired.cols, repaired.rows) == ("A4", 4, 1)
