"""The tool buttons show the colour each will use (a stripe), and the pens and the eraser have a pointer of their
own: a dot of the pen's colour and width at the zoom, a ring of the eraser's size."""

from __future__ import annotations

import dataclasses

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication


def test_tool_looks(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    try:
        image = w.tool_actions["highlight"].icon().pixmap(32, 32).toImage()
        assert QColor(image.pixel(16, 30)).name() == w.prefs.style("highlight").color  # (the stripe, at the foot)
        w.set_tool_color("highlight", "#00ff00")
        image = w.tool_actions["highlight"].icon().pixmap(32, 32).toImage()
        assert QColor(image.pixel(16, 30)).name() == "#00ff00"
        style = w.prefs.style("ink")
        w.set_prefs(w.prefs.with_style("ink", dataclasses.replace(style, color="#ff0000", width=4.0)))
        w.set_tool("ink")
        small = w.canvas.tool_cursor().pixmap().width()
        w.canvas.set_zoom(4.0)
        big = w.canvas.tool_cursor().pixmap()
        assert big.width() > small and QColor(big.toImage().pixel(big.width() // 2, big.width() // 2)).red() > 200
        w.set_tool("eraser")
        assert w.canvas.tool_cursor().pixmap().width() > 10
    finally:
        w.close()
