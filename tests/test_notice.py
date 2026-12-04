"""A notice with Undo after a deletion (gui/notice.py): annotations deleted with Delete, which said nothing, and
pages; its Undo takes back that step only. A long text with buttons is read whole, at any width; a short one
keeps its buttons beside it."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication, QWidget

from py_pdftools.gui.notice import Notice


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


LONG = ("This file is in a temporary folder, which may be emptied: save it elsewhere to keep it and what you do "
        "with it. A file for print (a PDF/X output intent): its annotations are kept beside it, in a file of their "
        "own, so that the PDF is not changed; what changes the content of its pages asks first.")


def test_a_long_text_is_whole():
    QApplication.instance() or QApplication([])
    for width in (300, 420, 700, 1200):
        host = QWidget()
        host.resize(width, 600)
        host.show()
        n = Notice(host)
        n.show_notice(LONG, [("Save as…", lambda: None), ("Treat it as an ordinary file", lambda: None)])
        QApplication.processEvents()
        # (el texto tiene la altura que pide a su ancho, y cabe en el aviso, como los botones)
        assert n.text.height() >= n.text.heightForWidth(n.text.width())
        assert n.text.geometry().bottom() < n.height() and n.holder.geometry().bottom() < n.height()
        assert n.holder.geometry().top() >= n.text.geometry().bottom()  # (the buttons under the text)
        host.close()


def test_a_short_text_keeps_its_buttons_beside_it():
    QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(900, 600)
    host.show()
    n = Notice(host)
    n.show_notice("3 annotations deleted", [("Undo", lambda: None)])
    QApplication.processEvents()
    assert abs(n.holder.geometry().center().y() - n.text.geometry().center().y()) <= 3
    assert n.holder.geometry().left() > n.text.geometry().left()
    host.close()
