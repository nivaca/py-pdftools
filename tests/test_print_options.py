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
