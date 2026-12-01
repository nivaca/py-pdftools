"""El dedo en una pantalla táctil (gui/touch.py): un golpe de lado pasa la página con una página a la vez; con el
lápiz cerca, los toques no cuentan; el desplazamiento con inercia es el de QScroller."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QScroller

from py_pdftools.gui.touch import is_swipe


def test_what_a_swipe_is():
    assert is_swipe(-300, 20, 200, 800) == 1  # (to the left, quick: the next page)
    assert is_swipe(300, -10, 200, 800) == -1
    assert is_swipe(-300, 20, 900, 800) == 0  # (slow: a drag)
    assert is_swipe(-100, 0, 200, 800) == 0  # (short)
    assert is_swipe(-300, 250, 200, 800) == 0  # (more down than across)


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(tmp_path / "d.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.show()
    assert w.open_path(tmp_path / "d.pdf")
    yield w
    w.close()


def test_the_pen_near_turns_the_finger_off(window):
    touch = window._touch
    port = window.canvas.viewport()
    assert QScroller.hasScroller(port) or QScroller.scroller(port) is not None
    from py_pdftools.gui.touch import _Proximity

    near = _Proximity._one
    near.eventFilter(QApplication.instance(), QEvent(QEvent.Type.TabletEnterProximity))
    assert touch.pen_near
    near.eventFilter(QApplication.instance(), QEvent(QEvent.Type.TabletLeaveProximity))
    assert not touch.pen_near
