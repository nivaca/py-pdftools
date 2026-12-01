"""Pinch to zoom (a touchpad's native gesture), about the fingers and at once (Canvas.pinch, viewportEvent)."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QNativeGestureEvent, QPointingDevice
from PySide6.QtWidgets import QApplication


def test_pinch_zooms_about_the_fingers(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    try:
        assert w.open_path(path)
        QApplication.processEvents()
        canvas = w.canvas
        before = canvas.zoom()
        port = canvas.viewport()
        local = QPointF(port.width() / 2, port.height() / 3)
        spot = canvas.mapToScene(local.toPoint())
        # (each place as Qt means it: in the view, in the window, on the screen; the window's was the view's
        # before, and on macOS, where Qt places the event by it, the spot fell 49 pixels off, the toolbars' height)
        in_window = QPointF(port.mapTo(port.window(), local.toPoint()))
        event = QNativeGestureEvent(Qt.NativeGestureType.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(),
                                    2, local, in_window, QPointF(port.mapToGlobal(local.toPoint())), 0.25,
                                    QPointF(0, 0))
        QApplication.sendEvent(port, event)
        assert abs(canvas.zoom() - before * 1.25) < 1e-6 and canvas.fit == ""
        assert (canvas.mapFromScene(spot) - local.toPoint()).manhattanLength() <= 2  # (under the fingers still)
    finally:
        w.close()
