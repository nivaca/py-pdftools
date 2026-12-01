"""Al dibujar, el punto se ajusta a una esquina, un punto medio o un centro cercano de la página, de una anotación o
de una imagen (snapping.py); Alt lo deja libre, y Editar > Organizar > Ajustar al dibujar lo apaga."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    page = doc.new_page(width=400, height=600)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    pix.clear_with(200)
    page.insert_image(pymupdf.Rect(100, 300, 200, 400), pixmap=pix)  # (a picture: its corners attract too)
    doc.save(tmp_path / "d.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda *a, **k: True  # (closed with annotations not saved: not asked)
    w.resize(900, 900)
    w.show()
    assert w.open_path(tmp_path / "d.pdf")
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def test_points_snap_to_what_is_near(window, monkeypatch):
    from py_pdftools.gui import snapping

    canvas = window.canvas
    page = canvas.pages[0]
    canvas.set_mode("rect")
    near = 2 / canvas.zoom()  # (two pixels of the screen away)
    assert canvas._clamp(page, QPointF(near, near)) == QPointF(0, 0)  # (the corner of the page)
    assert canvas._clamp(page, QPointF(200 + near, 300 - near)) == QPointF(200, 300)  # (the middle of its top)
    assert canvas._clamp(page, QPointF(100 + near, 400 - near)) == QPointF(100, 400)  # (a corner of the picture)
    assert canvas._snap_mark is not None and canvas._snap_mark.isVisible()
    free = QPointF(137, 251)
    assert canvas._clamp(page, free) == free and canvas._snap_mark is None  # (nothing near: as it is)
    far = snapping.REACH * 3 / canvas.zoom()
    assert canvas._clamp(page, QPointF(far, far)) == QPointF(far, far)
    monkeypatch.setattr(QApplication, "keyboardModifiers", staticmethod(lambda: Qt.KeyboardModifier.AltModifier))
    assert canvas._clamp(page, QPointF(near, near)) == QPointF(near, near)  # (Alt: free)
    monkeypatch.undo()
    window.a_snap.trigger()  # (off)
    assert not canvas.snap and canvas._clamp(page, QPointF(near, near)) == QPointF(near, near)
    assert window.settings.value("snap", True, type=bool) is False
    window.a_snap.trigger()
    assert canvas.snap


def test_annotations_attract_but_not_those_chosen(window):
    canvas = window.canvas
    page = canvas.pages[0]
    a = window.new_annotation("rect", 0, (250, 100, 350, 150))
    window.add(a)
    QApplication.processEvents()
    canvas.set_mode("rect")
    near = 2 / canvas.zoom()
    item = next(i for i in canvas.items_ if tuple(i.annot.rect) == tuple(a.rect))
    item.chosen = False
    assert canvas._clamp(page, QPointF(350 - near, 150 + near)) == QPointF(350, 150)  # (its corner)
    assert canvas._clamp(page, QPointF(300 + near, 125 - near)) == QPointF(300, 125)  # (its centre)
    item.chosen = True  # (chosen, being moved or changed: it doesn't attract)
    assert canvas._clamp(page, QPointF(350 - near, 150 + near)) == QPointF(350 - near, 150 + near)


class _Pen:
    """(what _side_tool reads of a tablet's event: its buttons)"""

    def __init__(self, button, buttons):
        self._b, self._bs = button, buttons

    def button(self):
        return self._b

    def buttons(self):
        return self._bs


def test_the_pen_side_button_as_a_tool(window):
    """Settings > Annotations > Pen side button can be a tool, used while the button is held (Xournal++): the side
    button pressed by itself is taken (no menu); the tip pressed with it held uses that tool, and the one before
    comes back when it is let go."""
    from py_pdftools.annotate.settings import PEN_BUTTON, PEN_TOOLS

    canvas = window.canvas
    assert set(PEN_TOOLS) <= set(PEN_BUTTON)
    canvas.set_mode("rect")
    canvas.pen_button = "pan"
    assert not canvas._side_tool(_Pen(Qt.MouseButton.RightButton, Qt.MouseButton.RightButton))
    canvas.pen_button = "eraser"
    assert canvas._side_tool(_Pen(Qt.MouseButton.RightButton, Qt.MouseButton.RightButton))  # (by itself: taken)
    assert canvas.mode == "rect"
    tip = _Pen(Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton)
    assert not canvas._side_tool(tip) and canvas.mode == "eraser"
    canvas._end_pen_eraser()  # (let go)
    assert canvas.mode == "rect"
    assert not canvas._side_tool(_Pen(Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton))  # (tip alone)
    assert canvas.mode == "rect"
