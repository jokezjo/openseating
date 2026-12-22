"""Export window: page settings on the left, live preview on the right; prints or saves PDF/PNG."""

from datetime import date
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewWidget
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                             QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout)

from export import MAX_TILES, PAPERS, ExportOptions, PlanScene, paint_printer, png_pages, png_paths, save_png
from i18n import language, tr


def default_title(path):
    day = date.today()
    text = day.strftime("%d.%m.%Y") if language() == "de" else day.isoformat()
    return f"{Path(path).stem} · {text}" if path else text


class ExportDialog(QDialog):
    """options holds the chosen settings afterwards; the caller stores them in the plan."""

    def __init__(self, parent, project, path):
        super().__init__(parent)
        self.setWindowTitle(tr("Export"))
        self.resize(1100, 750)
        self.project, self.path, self.default_title = project, path, default_title(path)
        if project.export:
            self.options = ExportOptions.from_dict(project.export)
        else:
            area = PlanScene(project).area
            self.options = ExportOptions(landscape=area.width() >= area.height())
        o = self.options

        self.title = QLineEdit(o.title if o.title is not None else self.default_title)
        self.paper = QComboBox()
        self.paper.addItems(PAPERS)
        self.paper.setCurrentText(o.paper)
        self.orientation = QComboBox()
        self.orientation.addItems([tr("Portrait"), tr("Landscape")])
        self.orientation.setCurrentIndex(int(o.landscape))
        self.cols = QSpinBox(minimum=1, maximum=MAX_TILES, value=o.cols)
        self.rows = QSpinBox(minimum=1, maximum=MAX_TILES, value=o.rows)
        for box in (self.cols, self.rows):
            box.setToolTip(tr("Split a large room over several pages, to be glued together"))
        self.name_list = QCheckBox(tr("Add name list"))
        self.name_list.setChecked(o.name_list)
        self.blank = QCheckBox(tr("Placeholders as empty blocks"))
        self.blank.setToolTip(tr("Leaves room to write the names in by hand"))
        self.blank.setChecked(o.blank_placeholders)
        self.dpi = QComboBox()
        for dpi in (150, 300, 600):
            self.dpi.addItem(f"{dpi} dpi", dpi)
        self.dpi.setCurrentIndex(1)

        form = QFormLayout()
        form.addRow(tr("Title"), self.title)
        form.addRow(tr("Paper"), self.paper)
        form.addRow(tr("Orientation"), self.orientation)
        form.addRow(tr("Pages side by side"), self.cols)
        form.addRow(tr("Pages below each other"), self.rows)
        form.addRow(self.name_list)
        form.addRow(self.blank)

        left = QVBoxLayout()
        left.addLayout(form)
        missing = project.unseated()
        if missing:
            note = QLabel(tr("Without a seat, so missing in the export: {n}", n=len(missing)))
            note.setWordWrap(True)
            note.setStyleSheet("color: #b35c00;")
            left.addWidget(note)
        left.addStretch(1)
        for text, tip, slot in ((tr("Print…"), tr("Open the print window of your computer"), self.print_pages),
                                (tr("Save PDF…"), tr("Save all pages in one PDF file"), self.save_pdf)):
            left.addWidget(self._button(text, tip, slot))
        png = QHBoxLayout()
        png.addWidget(self._button(tr("Save PNG…"), tr("Save every page as a picture"), self.save_pngs), 1)
        self.dpi.setToolTip(tr("Resolution of the pictures: 300 dpi is good for printing"))
        png.addWidget(self.dpi)
        left.addLayout(png)
        left.addWidget(self._button(tr("Close"), tr("Close this window"), self.accept))

        self.printer = QPrinter(QPrinter.PrinterMode.HighResolution)  # only for the preview
        self.printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        self.printer.setPageLayout(o.page_layout())
        self.preview = QPrintPreviewWidget(self.printer)
        self.preview.paintRequested.connect(self.paint_preview)

        layout = QHBoxLayout(self)
        layout.addLayout(left, 1)
        layout.addWidget(self.preview, 3)

        self.delay = QTimer(self, singleShot=True, interval=250)  # not for every typed letter
        self.delay.timeout.connect(self.update_preview)
        self.title.textChanged.connect(self.changed)
        for combo in (self.paper, self.orientation):
            combo.currentIndexChanged.connect(self.changed)
        for box in (self.cols, self.rows):
            box.valueChanged.connect(self.changed)
        for check in (self.name_list, self.blank):
            check.toggled.connect(self.changed)

    def _button(self, text, tip, slot):
        button = QPushButton(text)
        button.setToolTip(tip)
        button.setAutoDefault(False)  # Enter in the title field must not print
        button.clicked.connect(slot)
        return button

    def changed(self):
        title = self.title.text()
        self.options = ExportOptions(
            paper=self.paper.currentText(), landscape=bool(self.orientation.currentIndex()), cols=self.cols.value(),
            rows=self.rows.value(), name_list=self.name_list.isChecked(), blank_placeholders=self.blank.isChecked(),
            title=None if title == self.default_title else title)
        self.delay.start()

    def update_preview(self):
        self.printer.setPageLayout(self.options.page_layout())
        self.preview.updatePreview()
        self.preview.setAllPagesViewMode()  # show all pages at once, also when their number changed

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.update_preview)  # it can only fit the pages once it has its size

    def paint_preview(self, printer):
        paint_printer(printer, self.project, self.options, self.title.text())

    # --- output
    def _ask_path(self, caption, suffix, file_filter):
        start = Path(self.path).with_suffix(suffix) if self.path else Path(tr("seating plan") + suffix)
        path, _ = QFileDialog.getSaveFileName(self, caption, str(start), file_filter)
        if not path:
            return None
        return Path(path if path.lower().endswith(suffix) else path + suffix)

    def _run(self, action):
        """Run an export; True if it worked, else show why not."""
        try:
            action()
        except OSError as error:
            QMessageBox.warning(self, tr("Export failed"), str(error))
            return False
        return True

    def print_pages(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageLayout(self.options.page_layout())
        printer.setDocName(self.title.text() or "OpenSeating")
        dialog = QPrintDialog(printer, self)
        if dialog.exec():
            self._run(lambda: paint_printer(printer, self.project, self.options, self.title.text()))

    def save_pdf(self):
        path = self._ask_path(tr("Save PDF"), ".pdf", tr("PDF files (*.pdf)"))
        if path is None:
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(path))
        printer.setPageLayout(self.options.page_layout())
        printer.setDocName(self.title.text() or "OpenSeating")
        if self._run(lambda: paint_printer(printer, self.project, self.options, self.title.text())):
            QMessageBox.information(self, tr("Export"), tr("Saved {path}", path=path))

    def save_pngs(self):
        path = self._ask_path(tr("Save PNG"), ".png", tr("Pictures (*.png)"))
        if path is None:
            return
        # the save dialog only asked about the chosen name, not about plan-1.png, plan-2.png, ...
        targets = png_paths(path, len(png_pages(self.project, self.options, self.title.text())))
        existing = [p.name for p in targets if p != path and p.exists()]
        if existing and QMessageBox.question(self, tr("Overwrite?"), tr("These files already exist. Overwrite them?")
                                             + "\n\n" + "\n".join(existing)) != QMessageBox.StandardButton.Yes:
            return
        if self._run(lambda: save_png(path, self.project, self.options, self.title.text(), self.dpi.currentData())):
            QMessageBox.information(self, tr("Export"), tr("Saved {path}", path="\n".join(map(str, targets))))
