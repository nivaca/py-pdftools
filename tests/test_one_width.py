"""View > Page layout > Pages at one width: a page wider or narrower than most is shown, and drawn, at their width;
what is on it (its words, annotations) stays in its place on it."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication


def test_one_width(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for i, width in enumerate((595, 595, 640, 560, 595)):
        doc.new_page(width=width, height=842).insert_text((72, 100), f"Page {i + 1}", fontsize=30)
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")
        c = w.canvas
        widths = lambda: [round(c.pages[n].sceneBoundingRect().width()) for n in range(5)]  # noqa: E731
        assert widths() == [595, 595, 640, 560, 595]
        w.a_one_width.setChecked(True)
        assert widths() == [595] * 5 and w.settings.value("one_width") == "true"
        assert abs(c.factor(2) - 595 / 640) < 1e-6 and c.factor(0) == 1
        assert c._scale_for(2) == round(c.zoom() * c.devicePixelRatioF() * 595 / 640, 3)
        # (a word of the page, under the mouse where it shows)
        item = c.pages[2]
        x0, y0, x1, y1 = c.page_words(2)[0][0]
        at = item.mapFromScene(item.mapToScene(QPointF((x0 + x1) / 2, (y0 + y1) / 2)))
        assert c.word_at(2, at) == "Page"
        w.a_one_width.setChecked(False)
        assert widths() == [595, 595, 640, 560, 595]
    finally:
        w.close()
