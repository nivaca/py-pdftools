"""The mouse's side buttons go Back and Forward in the history of jumps, over the pages or a panel
(gui/sidebuttons.py)."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication


def press(widget, button):
    pos = QPointF(10, 10)
    QApplication.sendEvent(widget, QMouseEvent(QEvent.Type.MouseButtonPress, pos, widget.mapToGlobal(pos), button,
                                               button, Qt.KeyboardModifier.NoModifier))


def test_side_buttons(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(5):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        steps = []
        monkeypatch.setattr(w, "history_step", lambda back: steps.append(back))
        w.a_back.triggered.disconnect()
        w.a_back.triggered.connect(lambda: w.history_step(True))
        w.a_forward.triggered.disconnect()
        w.a_forward.triggered.connect(lambda: w.history_step(False))
        w.a_back.setEnabled(True)  # (a history to go through: without one they are off, and do nothing)
        w.a_forward.setEnabled(True)
        press(w.canvas.viewport(), Qt.MouseButton.BackButton)
        press(w.pages.viewport(), Qt.MouseButton.ForwardButton)  # (over the thumbnails too)
        press(w.canvas.viewport(), Qt.MouseButton.MiddleButton)  # (another button: not a step)
        assert steps == [True, False]
    finally:
        w.close()
