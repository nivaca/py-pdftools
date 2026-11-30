"""A copy made says so in a notice with Open in a tab and Show in the folder (MainWindow.status_made), as PDFsam
does when a task ends; the document itself, saved, only in the status bar."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_a_copy_made(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    other = tmp_path / "copy.pdf"
    doc.save(other)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda: True
    w.resize(900, 700)
    w.show()
    try:
        assert w.open_path(path)
        shown = []
        monkeypatch.setattr(w, "reveal_file", lambda p: shown.append(p) or True)
        w.status_made(other, "Saved copy.pdf")
        labels = [b.text() for b in w.notice.buttons]
        assert labels == ["Open in a tab", "Show in the folder"] and "Saved copy.pdf" in w.statusBar().currentMessage()
        w.notice.buttons[1].click()
        assert shown == [other]
        w.status_made(path, "Saved d.pdf")  # (the document open: nothing to open)
        assert [b.text() for b in w.notice.buttons] == ["Show in the folder"]
    finally:
        w.close()
