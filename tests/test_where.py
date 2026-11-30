"""Where one is, always in the status bar (the chapter, the page of how many, how far), and the document's
title in the window bar when it asks for it (DisplayDocTitle)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_where_and_title(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "download (3).pdf"
    doc = pymupdf.open()
    for _ in range(10):
        doc.new_page()
    doc.set_toc([[1, "Prologue", 1], [1, "Chapter on Rhetoric", 5]])
    doc.set_metadata({"title": "A Rhetoric of Argument"})
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        w.go_place(6)
        w._page_shown(6)
        assert w.where_label.text() == "Chapter on Rhetoric · page 7 of 10 (70 %)"
        assert "download (3).pdf" in w.windowTitle()
        w.doc.xref_set_key(w.doc.pdf_catalog(), "ViewerPreferences", "<</DisplayDocTitle true>>")
        w._update_title()
        assert w.windowTitle().startswith("A Rhetoric of Argument")
    finally:
        w.close()
