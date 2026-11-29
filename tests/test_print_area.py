"""Print this area (the menu of Picture of an area): only the area, fitted to the sheet (gui/printing.py render with
a clip), drawn here on a PDF writer instead of a printer."""

from __future__ import annotations

import pymupdf
from PySide6.QtGui import QPageSize, QPdfWriter
from PySide6.QtWidgets import QApplication


def test_only_the_area_fills_the_sheet(tmp_path):
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.printing import render

    doc = pymupdf.open()
    page = doc.new_page(width=600, height=800)
    page.draw_rect(pymupdf.Rect(100, 100, 200, 150), color=(1, 0, 0), fill=(1, 0, 0))  # (the area: red)
    page.draw_rect(pymupdf.Rect(400, 600, 500, 700), color=(0, 0, 1), fill=(0, 0, 1))  # (elsewhere: blue)
    out = tmp_path / "sheet.pdf"
    writer = QPdfWriter(str(out))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setResolution(150)
    assert render(writer, doc, [0], clip=(100, 100, 200, 150))
    sheet = pymupdf.open(out)[0]
    pix = sheet.get_pixmap(dpi=30)
    reds = blues = 0
    for y in range(pix.height):
        for x in range(pix.width):
            r, g, b = pix.pixel(x, y)[:3]
            reds += r > 200 and g < 80 and b < 80
            blues += b > 200 and r < 80 and g < 80
    assert reds > pix.width * pix.height * 0.2 and blues == 0  # (the area, large; nothing else)
