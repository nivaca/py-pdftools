"""Brillo, contraste y gamma de la vista (Ver > Colores de lectura > Brillo y contraste), para escaneos pálidos:
solo la vista cambia, todas las ventanas, y se guardan."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import rendering
from py_pdftools.gui import reading


@pytest.fixture(autouse=True)
def normal():
    yield
    reading.LEVELS = reading.NORMAL_LEVELS


def test_the_table():
    grey = bytes([10, 128, 240] * 2)
    assert rendering.levelled(2, 1, 6, grey, (0, 0, 1.0)) == grey  # (normal: as it was)
    darker = rendering.levelled(2, 1, 6, grey, (0, 0, 2.0))
    assert darker[1] < 128 and darker[2] > 200  # (the greys darker, the paper nearly as white)
    assert rendering.levelled(2, 1, 6, grey, (50, 0, 1.0))[1] > 128  # (brighter)
    contrast = rendering.levelled(2, 1, 6, grey, (0, 80, 1.0))
    assert contrast[0] == 0 and contrast[2] == 255  # (the ends pushed out)


def test_the_view_drawn_with_them(tmp_path):
    from py_pdftools.gui.canvas import page_image

    doc = pymupdf.open()
    doc.new_page().draw_rect(pymupdf.Rect(50, 50, 200, 200), fill=(0.6, 0.6, 0.6), color=None)
    assert reading.view_sharpness() == reading.SHARPEN  # (normal: nothing more in the key)
    plain = page_image(doc[0], 1.0).pixelColor(100, 100).lightness()
    reading.LEVELS = (0, 0, 2.0)
    assert len(reading.view_sharpness()) == 6
    darker = page_image(doc[0], 1.0).pixelColor(100, 100).lightness()
    assert darker < plain - 30


def test_the_dialog_and_the_setting(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from py_pdftools.gui.levels_dialog import LevelsDialog
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    try:
        d = LevelsDialog(w.set_levels, w)
        d.gamma.setValue(180)
        d.brightness.setValue(10)
        d._apply()
        assert reading.LEVELS == (10, 0, 1.8) and w.settings.value("levels") == "10,0,1.8"
        d.reject()  # (Cancel: as before)
        assert reading.LEVELS == reading.NORMAL_LEVELS
        d = LevelsDialog(w.set_levels, w)
        d.contrast.setValue(30)
        d.accept()
        assert reading.LEVELS == (0, 30, 1.0)
        d = LevelsDialog(w.set_levels, w)
        d.normal()
        d.accept()
        assert reading.LEVELS == reading.NORMAL_LEVELS
    finally:
        w.close()
