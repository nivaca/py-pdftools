"""La barra de lectura (gui/readingbar.py, Ver > Barra de lectura): las líneas de una página (las de un mismo
renglón juntas), las flechas que la mueven de línea en línea y de página en página, Mayús para cubrir más
líneas, y la penumbra del resto."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from py_pdftools.gui.readingbar import text_lines


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "r.pdf"
    doc = pymupdf.open()
    for p in range(2):
        page = doc.new_page()
        for i in range(3):
            page.insert_text((72, 100 + 30 * i), f"Line {i + 1} of page {p + 1}", fontsize=12)
        page.insert_text((400, 100), "margin", fontsize=9)  # (on the height of the first line)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    assert w.open_path(path)
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.close()


def key(w, code, mods=Qt.KeyboardModifier.NoModifier):
    w.canvas.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, code, mods))


def test_the_lines(window):
    lines = text_lines(window.canvas.page_words(0))
    assert len(lines) == 3  # (the margin note joins the first line)
    assert lines[0][2] > 400 and lines[0][1] < lines[1][1] < lines[2][1]


def test_moving_it(window):
    c = window.canvas
    window.a_reading_bar.setChecked(True)
    assert c.bar_on and c.bar_at == (0, 0) and c._bar_items
    key(window, Qt.Key.Key_Down)
    key(window, Qt.Key.Key_Down)
    assert c.bar_at == (0, 2)
    key(window, Qt.Key.Key_Down)  # (past the last line: the first of the next page)
    assert c.bar_at == (1, 0)
    key(window, Qt.Key.Key_Up)
    assert c.bar_at == (0, 2)
    c.bar_at = (0, 0)
    key(window, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert c.bar_lines == 2 and window.settings.value("bar_lines") in (2, "2")
    n, band = c.bar_rect()
    assert band.height() > 30  # (two lines)
    key(window, Qt.Key.Key_Down)  # (two lines at a time now)
    assert c.bar_at == (0, 2)
    window.a_bar_dim.setChecked(True)
    assert isinstance(c._bar_items[0], QGraphicsPathItem)
    window.a_reading_bar.setChecked(False)
    assert not c.bar_on and not c._bar_items


def test_the_arrows_scroll_without_it(window):
    c = window.canvas
    bar = c.verticalScrollBar()
    bar.setValue(0)
    key(window, Qt.Key.Key_Down)
    assert c.bar_at is None and bar.value() > 0  # (as before: the view scrolls)
