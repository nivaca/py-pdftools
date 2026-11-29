"""Choose the pages by what they hold (core/pagepick.py; the thumbnails' menu > Choose the pages)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication

from py_pdftools.core import pagepick


def book(path):
    doc = pymupdf.open()
    doc.new_page()  # (0: blank)
    doc.new_page().insert_text((72, 100), "Arma virumque cano", fontsize=12)  # (1: text)
    page = doc.new_page(width=842, height=595)  # (2: landscape, a picture, no text)
    page.insert_image(pymupdf.Rect(100, 100, 300, 300), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 8, 8), 0))
    doc.new_page().insert_text((72, 100), "Troiae qui primus ab oris", fontsize=12)  # (3: text)
    doc.save(path)
    return pymupdf.open(path)


def test_kinds(tmp_path):
    doc = book(tmp_path / "b.pdf")
    assert pagepick.pick(doc, "blank") == [0]
    assert pagepick.pick(doc, "pictures") == [2]
    assert pagepick.pick(doc, "no_text") == [0, 2]
    assert pagepick.pick(doc, "landscape") == [2]
    assert pagepick.pick(doc, "word", "TROIAE") == [3] and pagepick.pick(doc, "word", "") == []


def test_chosen_in_the_thumbnails(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    book(tmp_path / "b.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "b.pdf")
        assert w.choose_pages("no_text") == [0, 2]
        assert w.selected_pages() == [1, 3]  # (1-based)
        assert w.choose_pages("word", "arma") == [1] and w.selected_pages() == [2]
    finally:
        w.close()
