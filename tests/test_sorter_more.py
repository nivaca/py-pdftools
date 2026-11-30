"""The page sorter: Ctrl+Z and Ctrl+Shift+Z step by step, Alt+Up and Alt+Down move the pages chosen, Ctrl and the
wheel change the size (remembered); Ctrl and the wheel change that of the thumbnails too."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication


def wheel(widget, up: bool):
    QApplication.sendEvent(widget, QWheelEvent(QPointF(5, 5), QPointF(widget.mapToGlobal(QPoint(5, 5))), QPoint(0, 0),
                                               QPoint(0, 120 if up else -120), Qt.MouseButton.NoButton,
                                               Qt.KeyboardModifier.ControlModifier, Qt.ScrollPhase.NoScrollPhase,
                                               False))


def test_the_sorter(tmp_path, monkeypatch):
    from py_pdftools.gui.pages.sorter_dialog import SorterDialog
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
        d = SorterDialog(w)
        d.grid.item(0).setSelected(True)
        assert d.move(1)
        order = lambda: [p for p, _t in d._state()]  # noqa: E731
        assert order() == [2, 1, 3, 4, 5]
        d.turn(90)
        assert d.undo() and order() == [2, 1, 3, 4, 5] and d._state()[1][1] == 0
        assert d.undo() and order() == [1, 2, 3, 4, 5] and not d.undo()
        assert d.redo() and order() == [2, 1, 3, 4, 5]
        before = d.size.value()
        wheel(d.grid.viewport(), True)
        assert d.size.value() == before + 20 and int(w.settings.value("sorter_side")) == before + 20
        d.deleteLater()
        thumbs = w.thumb_slider.value()
        wheel(w.pages.viewport(), False)
        assert w.thumb_slider.value() == thumbs - 16
    finally:
        w.close()
