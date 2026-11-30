"""Pages chosen in the thumbnails by number: odd, even, the others, or a list with exceptions ('1-20, !5-7');
the status bar says which are chosen."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_choose_by_number(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(10):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        assert w.choose_by_number("odd") == [0, 2, 4, 6, 8]
        assert w.statusBar().currentMessage().endswith("chosen, of 10")
        assert w.choose_by_number("invert") == [1, 3, 5, 7, 9]
        assert w.choose_by_number("2-8, !4-5") == [1, 2, 5, 6, 7]
        assert w.choose_by_number("!1") == list(range(1, 10))
        assert w.choose_by_number("99") == [] and w.statusBar().currentMessage()
    finally:
        w.close()
