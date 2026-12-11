"""Leer por columnas (Ver > Zoom > Leer por columnas, como en KOReader y SumatraPDF): las partes de una página en su
orden (un título a lo ancho, dos columnas, una nota debajo), y Av Pág que baja por cada una y pasa a la siguiente,
luego a la página siguiente; Re Pág, al revés."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core.readingorder import page_regions


def two_columns(doc):
    p = doc.new_page(width=600, height=800)
    p.insert_text((150, 60), "A TITLE ACROSS BOTH COLUMNS OF THE PAGE", fontsize=14)
    for i in range(30):
        p.insert_text((50, 120 + 16 * i), f"left column line {i} with words", fontsize=10)
        p.insert_text((330, 120 + 16 * i), f"right column line {i} more", fontsize=10)
    p.insert_text((50, 700), "A footnote across the whole width of the page, under both columns", fontsize=9)


def test_the_parts_of_a_page():
    doc = pymupdf.open()
    two_columns(doc)
    parts = page_regions(doc[0].get_text("words"))
    assert len(parts) == 4
    title, left, right, note = parts
    assert title[1] < left[1] and left[0] < right[0] and abs(left[1] - right[1]) < 2 and note[1] > left[3]
    one = doc.new_page()
    for i in range(10):
        one.insert_text((72, 72 + 30 * i), f"a paragraph {i}")
    assert len(page_regions(one.get_text("words"))) == 1  # (no columns: one part, its paragraphs together)
    assert page_regions([]) == []
    # Una página guardada de lado y mostrada derecha (/Rotate 90): las mismas partes, en la página como se ve
    side = pymupdf.open()
    page = side.new_page(width=800, height=600)
    page.show_pdf_page(page.rect, doc, 0, rotate=90)
    page.set_rotation(90)
    turned = page_regions(page.get_text("words"), page.rotation_matrix)
    assert len(turned) == 4 and all(abs(a - b) < 2 for r, s in zip(turned, parts) for a, b in zip(r, s))
    # (and the copy for small screens, made from its blocks, is the same as that of the page upright)
    from py_pdftools.pages.reflow import to_html

    first = pymupdf.open()
    first.insert_pdf(doc, to_page=0)  # (only the page with columns, the one turned)
    upright = to_html(first, pymupdf.Archive())
    # (each line of the page runs across both columns, one block of MuPDF: the gutter parts it, a column after the
    # other)
    assert upright.index("left column line 29") < upright.index("right column line 0")
    assert to_html(side, pymupdf.Archive()) == upright


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    two_columns(doc)
    two_columns(doc)
    doc.save(tmp_path / "d.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 500)
    w.show()
    assert w.open_path(tmp_path / "d.pdf")
    QApplication.processEvents()
    yield w
    w.close()


def test_page_down_goes_column_after_column(window):
    w = window
    w.a_read_columns.trigger()
    assert w._read_columns and w._column == (0, 0)
    parts = w.column_regions(0)
    seen = [w._column]
    for _ in range(40):  # (Page Down: down each part, then to the next)
        w.turn_page(1)
        QApplication.processEvents()
        if w._column != seen[-1]:
            seen.append(w._column)
        if w._column == (1, 0):
            break
    assert seen[:len(parts) + 1] == [(0, i) for i in range(len(parts))] + [(1, 0)]
    # The column in view is as wide as the window (with its margin)
    x0, _y0, x1, _y1 = w.column_regions(1)[0]
    shown = (x1 - x0 + 2 * w.COLUMN_MARGIN) * w.canvas.zoom()
    assert abs(shown - w.canvas.viewport().width()) < 3
    w.turn_page(-1)  # (Page Up from the top of the first part: the foot of the last part of the page before)
    assert w._column == (0, len(parts) - 1)
    w.a_fit_width.trigger()  # (another zoom: no longer by columns)
    assert not w._read_columns and not w.a_read_columns.isChecked()
