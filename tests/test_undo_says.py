"""Undo and Redo say what they take back or make again (in the menu, its tooltip and the status bar), and bring
the annotations they bring back into view, flashed (MainWindow.step_text, _show_step)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_undo_says_what(tmp_path, monkeypatch):
    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(6):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda: True  # (closed without asking, even after a failure)
    try:
        assert w.open_path(path)
        w.add(Annotation("rect", 4, (100, 100, 200, 200), "#ff0000"))
        assert w.a_undo.text().startswith("Undo: ") and "page 5" in w.a_undo.text()
        w.selected = [0]
        w.delete_selected()
        assert "deleted" in w.a_undo.text()
        flashed = []
        monkeypatch.setattr(w.canvas, "flash", lambda page, rect: flashed.append(page))
        w.go_place(0)
        w.undo()
        QApplication.processEvents()
        assert flashed == [4] and "Undone:" in w.statusBar().currentMessage()
        assert w.a_redo.text().startswith("Redo: ") and "deleted" in w.a_redo.text()
        w.redo()
        QApplication.processEvents()
        assert "Redone:" in w.statusBar().currentMessage()
        w.annotations = w.saved = []
    finally:
        w.close()
