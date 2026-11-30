"""Settings > Documents > Keep the place on the page when turning pages: Next page shows the new page at the
same height as the one left, not its top (as SumatraPDF's rememberViewOffsetOnPageTurn)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config


def offset(w):
    page = w.canvas.pages[w.page]
    return w.canvas.mapToScene(0, 0).y() - page.sceneBoundingRect().top()


def test_keep_the_place(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(5):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    try:
        assert w.open_path(path)
        w.canvas.set_zoom(3.0)
        QApplication.processEvents()
        w.show_page(1)
        bar = w.canvas.verticalScrollBar()
        bar.setValue(bar.value() + 900)  # (down the page, zoomed in)
        QApplication.processEvents()
        w._page_shown(1)
        before = offset(w)
        assert before > 200
        w.a_next.trigger()
        QApplication.processEvents()
        assert w.page == 2 and abs(offset(w)) < 20  # (off: the top of the next page, its margin above)
        config.set("keep_offset", True)
        bar.setValue(bar.value() + 900)
        QApplication.processEvents()
        w._page_shown(2)
        before = offset(w)
        w.a_next.trigger()
        QApplication.processEvents()
        assert w.page == 3 and abs(offset(w) - before) < 3  # (on: the same height)
    finally:
        w.close()
