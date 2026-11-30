"""A document opened says what it holds that a hidden panel would show (bookmarks, layers, attached files,
signatures), with a button for each, once a session (MainWindow.document_notice)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_what_the_document_holds(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.set_toc([[1, "One", 1], [1, "Two", 2]])
    doc.embfile_add("notes.txt", b"hello")
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    try:
        w.outline_dock.hide()
        w.attach_dock.hide()
        assert w.open_path(path)
        text = w.notice.text.text()
        assert "1 attached file" in text and "2 bookmarks" in text
        buttons = {b.text(): b for b in w.notice.buttons}
        buttons["Bookmarks"].click()
        assert w.outline_dock.isVisible()
        w.notice.hide()
        assert w.open_path(path) and not w.notice.isVisible()  # (once a session)
    finally:
        w.close()
