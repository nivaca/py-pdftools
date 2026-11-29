"""El estabilizador del trazo a mano (gui/canvas.py, STEADY; Configuración > General > Estabilizar el trazo),
como la inercia de Xournal++: con él, un trazo tembloroso sale más tranquilo, y acaba donde se soltó."""

from __future__ import annotations

import math

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from gui_helpers import drag
from py_pdftools.core import config


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "s.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 800)
    w.show()
    assert w.open_path(path)
    w.set_mode("annotate")
    w.set_tool("ink")
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.close()


def wobble(points) -> float:
    """How much the stroke trembles: the sum of how far each point is from the middle of its neighbours."""
    return sum(math.hypot(b[0] - (a[0] + c[0]) / 2, b[1] - (a[1] + c[1]) / 2)
               for a, b, c in zip(points, points[1:], points[2:]))


def stroke(w):
    # Una línea que tiembla: arriba y abajo cada pocos puntos
    trail = [(100 + 6 * i, 300 + (8 if i % 2 else -8)) for i in range(40)]
    drag(w, *trail)
    return w.annotations[-1].paths[-1]  # (strokes drawn one after another may be joined: the last)


def test_steadier(window):
    config.set("pen_steady", "off")
    raw = stroke(window)
    config.set("pen_steady", "more")
    calm = stroke(window)
    assert wobble(calm) < wobble(raw) * 0.6
    # Acaba donde se soltó el lápiz, aunque el trazo vaya detrás
    assert abs(calm[-1][0] - (100 + 6 * 39)) < 2


def test_the_setting(window):
    from py_pdftools.core import health
    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    assert d.pen_steady.currentData() == "off"
    d.pen_steady.setCurrentIndex(d.pen_steady.findData("some"))
    d.apply()
    assert config.get("pen_steady") == "some"
    assert health.valid("pen_steady", "more") and not health.valid("pen_steady", "wobbly")
    d.deleteLater()
