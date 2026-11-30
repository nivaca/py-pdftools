"""View > Full screen for reading (Ctrl+F11): the menus, toolbars and status bar hidden, the window full screen,
every tool still there; Alt shows the menus; Escape (with nothing chosen) or Ctrl+F11 brings everything back."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication


def test_reading_full_screen(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    try:
        assert w.open_path(path)
        shown = [b for b in w.toolbars() if b.isVisible()]
        status = w.statusBar().isVisible()
        assert shown and w.menuBar().isVisible()
        assert w.reading_full_screen() and w.a_reading_full.isChecked()
        assert not any(b.isVisible() for b in w.toolbars()) and not w.menuBar().isVisible()
        assert not w.statusBar().isVisible()
        app = QApplication.instance()
        filt = w._reading_keys()
        filt.eventFilter(w, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Alt, Qt.KeyboardModifier.AltModifier))
        monkeypatch.setattr(w, "isActiveWindow", lambda: True)
        filt.eventFilter(w, QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Alt, Qt.KeyboardModifier.NoModifier))
        assert w.menuBar().isVisible()  # (Alt alone: the menus for a moment)
        assert filt.eventFilter(w, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
        assert not w.a_reading_full.isChecked() and all(b.isVisible() for b in shown)
        assert w.statusBar().isVisible() == status
        assert app is QApplication.instance()
    finally:
        w.close()
