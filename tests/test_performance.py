"""Settings > Performance (gui/performance.py): the memory profile sets the caches, the transparency of
selections and the antialiasing of text and graphics; the dialog keeps and applies them."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config, rendering
from py_pdftools.gui import canvas, performance, renderer, window as window_module

NORMAL = {"memory": "normal", "transparency": True, "text_antialias": True, "graphics_antialias": True}


@pytest.fixture(autouse=True)
def usual():
    QApplication.instance() or QApplication([])
    yield
    performance.apply(dict(NORMAL))


@pytest.fixture
def text_pdf(tmp_path):
    path = tmp_path / "text.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=200)
    for i in range(4):
        page.insert_text((20, 40 + i * 30), "Antialiasing smooths the edges", fontsize=14)
    page.draw_line((20, 170), (280, 190), width=1.5)
    doc.save(path)
    return path


def test_the_profiles(monkeypatch):
    performance.apply({**NORMAL, "memory": "low"})
    assert (canvas.CACHE_BYTES, canvas.MAX_TILES, window_module.MAX_THUMBS, renderer.WORKERS["view"]) == \
        (64 << 20, 12, 100, 1)
    performance.apply(dict(NORMAL))
    assert (canvas.CACHE_BYTES, canvas.MAX_TILES, window_module.MAX_THUMBS, canvas.AHEAD) == \
        (256 << 20, 48, 400, 0.5)
    monkeypatch.setattr(performance, "available_memory", lambda: 8 << 30)
    performance.apply({**NORMAL, "memory": "all"})
    assert canvas.CACHE_BYTES == 4 << 30 and window_module.ALL_THUMBS
    assert window_module.MAX_THUMBS >= 400 and canvas.AHEAD > 1


def test_every_thumbnail_with_the_profile_all(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "long.pdf"
    doc = pymupdf.open()
    for _ in range(60):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1000, 600)
    w.show()
    assert w.open_path(path)
    assert len(w._thumb_rows()) < 60
    performance.apply({**NORMAL, "memory": "all"})
    rows = w._thumb_rows()
    assert sorted(rows) == list(range(60)) and rows[0] == 0
    w.close()


def grey_pixels(path, antialias) -> int:
    """How many pixels of the page are neither white nor black: the soft edges of antialiasing."""
    st = path.stat()
    width, height, stride, data = rendering.render(str(path), "", (st.st_mtime_ns, st.st_size), 0, 2.0,
                                                   antialias=antialias)
    return sum(1 for v in data[::3] if 40 < v < 215)


def test_antialiasing(text_pdf):
    smooth = grey_pixels(text_pdf, (8, 8))
    hard = grey_pixels(text_pdf, (0, 0))
    text_only = grey_pixels(text_pdf, (8, 0))
    assert smooth > 200 and hard < smooth / 10 and hard < text_only < smooth
    performance.apply({**NORMAL, "text_antialias": False, "graphics_antialias": False})
    assert performance.ANTIALIAS == (0, 0, 0.0)  # (text, graphics, and thin lines as they are)


def test_the_dialog_and_transparency(tmp_path, monkeypatch, text_pdf):
    from py_pdftools.gui.prefs import SettingsDialog
    from py_pdftools.gui.window import MainWindow

    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(text_pdf)
    dialog = SettingsDialog(w.prefs, w)
    assert dialog.memory.currentData() == "high" and dialog.transparency.isChecked()  # (at first)
    config.set("memory", "normal")
    dialog = SettingsDialog(w.prefs, w)
    dialog.memory.setCurrentIndex(dialog.memory.findData("high"))
    dialog.transparency.setChecked(False)
    dialog.accept()
    assert config.get("memory") == "high" and config.get("transparency") is False
    assert canvas.CACHE_BYTES == 768 << 20 and not canvas.TRANSPARENT
    w.set_tool("selecttext")
    w.canvas.select_all_text(0)
    marks = w.canvas._sel_marks
    assert marks and all(m.brush().style().name == "NoBrush" for m in marks)  # (outlined, not shaded)
    w.close()


def test_the_pages_kept_are_counted_in_bytes(monkeypatch):
    """The renderings kept are limited by the memory they take, not by their number: small ones, many; a
    large one alone may pass the limit, as the last one drawn."""
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    view = canvas.PageCanvas()
    monkeypatch.setattr(canvas, "CACHE_BYTES", 10 * 100 * 100 * 4)  # (ten pictures of 100 × 100)
    for n in range(30):
        view._keep((1, n, 1.0), QImage(100, 100, QImage.Format.Format_RGB32))
    assert list(view._cache) == [(1, n, 1.0) for n in range(20, 30)]
    view._keep((1, 99, 9.0), QImage(1000, 1000, QImage.Format.Format_RGB32))
    assert list(view._cache) == [(1, 99, 9.0)]


def test_the_fingerprint_comes_with_the_drawing(tmp_path):
    """The process that draws a page works out its fingerprint too (not the window, where a page with large pictures
    held it 20 ms), the same the window would: so the pictures of pages a change didn't touch are carried over."""
    import pymupdf

    from py_pdftools.core import rendering
    from py_pdftools.core.pageprint import Prints

    path = tmp_path / "p.pdf"
    doc = pymupdf.open()
    for i in range(2):
        doc.new_page().insert_text((72, 100), f"Page {i}", fontsize=12)
    doc[1].add_text_annot((100, 100), "A note")
    doc.save(path)
    st = path.stat()
    stamp = (st.st_mtime_ns, st.st_size)
    for n in (0, 1):
        drawn = rendering.render(str(path), "", stamp, n, 1.0, bare=True, prints=True)
        assert drawn[4]["print"] == Prints(pymupdf.open(path)).page(n)  # (also from the copy without annotations)
    assert len(rendering.render(str(path), "", stamp, 0, 1.0)) == 4  # (nothing more asked: four values)


def test_annotations_read_in_one_go_as_pymupdf_reads_them(tmp_path, monkeypatch):
    """read() takes the points of each annotation from its array, turned by the page's matrix in single precision
    as MuPDF does (not point by point through PyMuPDF): the same annotations, to the hundredth, on pages turned
    every way, for markup, lines, polygons, ink and callouts."""
    import pymupdf

    from py_pdftools.annotate import annots

    doc = pymupdf.open()
    for rotation in (0, 90, 180, 270):
        page = doc.new_page(width=595.3, height=841.9)
        page.insert_text((72.37, 100.11), "Some words to mark here", fontsize=11.3)
        words = page.get_text("words")
        page.add_highlight_annot([pymupdf.Rect(w[:4]) for w in words[:2]])
        page.add_underline_annot(pymupdf.Rect(words[3][:4]))
        page.add_line_annot((60.123, 300.456), (250.789, 340.012))
        page.add_polygon_annot([(100.1, 400.3), (180.7, 420.9), (140.5, 480.55)])
        page.add_ink_annot([[(300.33, 500.17), (320.71, 510.29)], [(330.13, 520.87), (350.49, 530.51)]])
        callout = page.add_freetext_annot(pymupdf.Rect(300, 200, 420, 240), "A box", fontsize=10,
                                          callout=((250.5, 260.25), (280.75, 230.5)))
        callout.update()
        page.set_rotation(rotation)
    path = tmp_path / "turned.pdf"
    doc.save(path)
    doc = pymupdf.open(path)
    fast = annots.read(doc)
    # (as before: the matrices not kept, so PyMuPDF gives the points)
    monkeypatch.setattr(annots, "_keep_matrices", lambda page: setattr(page, annots._KEPT, (
        tuple(page.rotation_matrix), None, annots.user_unit(page))))
    assert fast == annots.read(doc)
    assert {a.kind for a in fast} >= {"highlight", "underline", "line", "polygon", "ink"}


def test_the_cells_that_changed_are_grouped_by_their_rule():
    """pages/visual._boxes: cells at most two apart (also diagonally) are one group, three apart are two."""
    from py_pdftools.pages.visual import _boxes

    def grid(cells, columns=12, rows=8):
        g = bytearray(columns * rows)
        for x, y in cells:
            g[y * columns + x] = 1
        return bytes(g), columns, rows

    assert _boxes(*grid([(1, 1), (3, 3)])) == [(1, 1, 4, 4)]  # (two apart, diagonally: one)
    assert _boxes(*grid([(1, 1), (4, 1)])) == [(1, 1, 2, 2), (4, 1, 5, 2)]  # (three apart: two)
    assert _boxes(*grid([(0, 0), (11, 7)])) == [(0, 0, 1, 1), (11, 7, 12, 8)]
    assert _boxes(*grid([(5, 0), (5, 2), (5, 4), (5, 6)])) == [(5, 0, 6, 7)]  # (a chain, two apart each time)
    assert _boxes(*grid([])) == []
