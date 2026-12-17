"""Printing: an options tab (the annotations or not, fitted or at their size, landscape pages turned), and the
printer's settings kept for the next time (gui/printing.py)."""

from __future__ import annotations

import pymupdf
from PySide6.QtGui import QImage, QPageSize, QPdfWriter
from PySide6.QtWidgets import QApplication

from py_pdftools.gui import printing


class Settings(dict):
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value


def test_options_kept():
    QApplication.instance() or QApplication([])
    settings = Settings()
    options = printing.PrintOptions(printing._kept(settings))
    assert options.values() == {"annotations": True, "scale": "fit", "turn": True}
    options.scale.setCurrentIndex(options.scale.findData("actual"))
    options.annotations.setChecked(False)
    printer = printing._printer(settings, {})
    printing._keep(settings, printer, options.values())
    again = printing.PrintOptions(printing._kept(settings))
    assert again.values() == {"annotations": False, "scale": "actual", "turn": True}


def test_landscape_turned_and_actual_size(tmp_path):
    QApplication.instance() or QApplication([])
    doc = pymupdf.open()
    page = doc.new_page(width=842, height=595)  # (lying across)
    page.draw_rect(pymupdf.Rect(0, 0, 842, 60), color=(0, 0, 0), fill=(0, 0, 0))  # (a black band along its top)
    out = tmp_path / "o.pdf"
    writer = QPdfWriter(str(out))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))  # (standing)
    writer.setResolution(72)
    assert printing.render(writer, doc, [0], turn=True)
    del writer
    printed = pymupdf.open(out)[0].get_pixmap(dpi=36)
    image = QImage(printed.samples, printed.width, printed.height, printed.stride, QImage.Format.Format_RGB888)
    # (turned: the black band runs down one side of the standing sheet, not across its top)
    row = [image.pixelColor(x, image.height() // 2).lightness() for x in range(image.width())]
    dark = [x for x, v in enumerate(row) if v < 80]
    # (the band crosses the middle row near one side, a twelfth of the width or so: not across the top)
    assert dark and (max(dark) < image.width() // 4 or min(dark) > image.width() * 3 // 4)
    assert len(dark) < image.width() // 6


def test_pages_written_chosen_and_previewed(tmp_path, monkeypatch):
    """Pages written as ranges ("1-3, 7") or the pages chosen in the thumbnails win over the dialog's range,
    and the preview draws the sheets those give."""
    import pytest
    from PySide6.QtPrintSupport import QPrinter

    from py_pdftools.core.pagesel import PageError

    QApplication.instance() or QApplication([])
    printer = QPrinter()
    options = printing.PrintOptions({}, chosen=0)
    assert options.only_chosen.isHidden()
    assert printing.chosen_numbers(printer, options, 10, 4, []) == list(range(10))
    options.pages.setText("1-3, 7")
    assert printing.chosen_numbers(printer, options, 10, 4, []) == [0, 1, 2, 6]
    options.pages.setText("12")
    with pytest.raises(PageError):
        printing.chosen_numbers(printer, options, 10, 4, [])
    options = printing.PrintOptions({}, chosen=3)
    assert not options.only_chosen.isHidden()
    options.pages.setText("2")
    options.only_chosen.setChecked(True)
    assert not options.pages.isEnabled()
    assert printing.chosen_numbers(printer, options, 10, 4, [1, 5, 8]) == [1, 5, 8]
    # Vista previa: las hojas que se dibujan, sin diálogo a la vista
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    drawn = []
    monkeypatch.setattr(printing, "render", lambda p, d, pages, **kw: drawn.append(pages) or True)

    class Preview:
        def __init__(self, printer, parent):
            from PySide6.QtCore import QObject, Signal

            class Box(QObject):
                paintRequested = Signal(object)
            self.box = Box()
            self.paintRequested = self.box.paintRequested

        def setWindowTitle(self, _):
            pass

        def exec(self):
            self.paintRequested.emit(printer)

        def deleteLater(self):
            pass

    monkeypatch.setattr(printing, "QPrintPreviewDialog", Preview)
    printing.preview(None, printer, lambda them: doc, lambda count: [0, count - 1], options)
    assert drawn == [[0, 3]]
