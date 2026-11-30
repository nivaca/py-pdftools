"""A notice with Undo after a deletion (gui/notice.py): annotations deleted with Delete, which said nothing, and
pages; its Undo takes back that step only."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_deleted_with_undo(tmp_path, monkeypatch):
    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda: True
    w.resize(900, 700)
    w.show()
    try:
        assert w.open_path(path)
        w.add(Annotation("rect", 0, (100, 100, 200, 200), "#ff0000"))
        w.selected = [0]
        w.delete_selected()
        assert w.notice.isVisible() and "1 annotation deleted" in w.notice.text.text()
        undo = w.notice.buttons[0]
        undo.click()
        assert len(w.annotations) == 1 and not w.notice.isVisible()
        # (an Undo of a step no longer the last: refused, said)
        w.selected = [0]
        w.delete_selected()
        stale = w.notice.buttons[0]
        w.add(Annotation("rect", 1, (100, 100, 200, 200), "#ff0000"))
        stale.click()
        assert len(w.annotations) == 1 and "since" in w.statusBar().currentMessage()
        # Páginas borradas, también con Deshacer
        assert w.delete_pages([2, 3], ask=False) and w.count == 2
        assert "2 pages deleted" in w.notice.text.text()
        w.notice.buttons[0].click()
        assert w.count == 4
        w.annotations = w.saved = []
    finally:
        w.close()
