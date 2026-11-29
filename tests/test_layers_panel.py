"""El panel Capas (gui/layers.py): las capas del contenido de las páginas, mostradas u ocultas en la vista sin
tocar el archivo; los procesos que dibujan reciben lo mismo (core/rendering.apply_layers)."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from py_pdftools.core import rendering


@pytest.fixture
def layered(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    red, blue = d.add_ocg("Red", on=True), d.add_ocg("Blue", on=False)
    p.draw_rect((50, 50, 150, 150), fill=(1, 0, 0), oc=red)
    p.draw_rect((200, 50, 300, 150), fill=(0, 0, 1), oc=blue)
    d.save(tmp_path / "l.pdf")
    return tmp_path / "l.pdf"


def pixel(data: tuple, x: int, y: int) -> tuple:
    width, height, stride, samples = data[:4]
    at = y * stride + x * 3
    return tuple(samples[at:at + 3])


def test_apply_layers(layered):
    path, stamp = str(layered), (1, 1)
    drawn = rendering.render(path, "", stamp, 0, 1.0)
    assert pixel(drawn, 100, 100) == (255, 0, 0) and pixel(drawn, 250, 100) == (255, 255, 255)
    drawn = rendering.render(path, "", stamp, 0, 1.0, layers=((0, False), (1, True)))
    assert pixel(drawn, 100, 100) == (255, 255, 255) and pixel(drawn, 250, 100) == (0, 0, 255)
    drawn = rendering.render(path, "", stamp, 0, 1.0)  # (nothing changed: as the file has them again)
    assert pixel(drawn, 100, 100) == (255, 0, 0) and pixel(drawn, 250, 100) == (255, 255, 255)


def test_the_panel(layered, tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    before = layered.read_bytes()
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(layered)
        w.show()
        w.a_layers.trigger()
        QApplication.processEvents()
        tree = w.layers_tree
        assert [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())] == ["Red", "Blue"]
        assert tree.topLevelItem(0).checkState(0) == Qt.CheckState.Checked
        assert tree.topLevelItem(1).checkState(0) == Qt.CheckState.Unchecked
        tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Unchecked)  # (Red hidden)
        assert w.layer_overrides == ((0, False),)
        assert w.canvas.source[4] == ((0, False),)
        pm = w.doc[0].get_pixmap()
        assert pm.pixel(100, 100) == (255, 255, 255)
        assert w.layers_reset.isEnabled()
        w.reset_layers()
        assert w.layer_overrides == () and w.doc[0].get_pixmap().pixel(100, 100) == (255, 0, 0)
        assert layered.read_bytes() == before  # (the file untouched)
    finally:
        w.annotations = w.saved = []
        w.close()
