"""La navegación con el cursor de texto (caret.py): palabras, líneas, párrafos, páginas; Mayús o v seleccionan,
y o Ctrl+C copian; un clic lo pone en una palabra."""

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((72, 100), "Arma virumque cano", fontsize=12)
    p.insert_text((72, 116), "Troiae qui primus", fontsize=12)
    p.insert_text((72, 300), "Italiam fato profugus", fontsize=12)
    doc.new_page()  # (without text: skipped)
    doc.new_page().insert_text((72, 100), "Laviniaque venit", fontsize=12)
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "a.pdf")
    yield w
    w.close()
    w.deleteLater()


def key(canvas, k, mods=Qt.KeyboardModifier.NoModifier, text=""):
    canvas.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, k, mods, text))


def word(canvas):
    n, i = canvas.caret
    return canvas.word_texts(n)[i][4]


def test_moves(window):
    c = window.canvas
    window.a_caret.setChecked(True)
    assert c.caret == (0, 0) and word(c) == "Arma" and c.mode == "selecttext"
    key(c, Qt.Key.Key_Right)
    assert word(c) == "virumque"
    key(c, Qt.Key.Key_Down)
    assert word(c) == "qui"  # (the word below, nearest)
    key(c, Qt.Key.Key_End)
    assert word(c) == "primus"
    key(c, Qt.Key.Key_Home)
    assert word(c) == "Troiae"
    key(c, Qt.Key.Key_Down, Qt.KeyboardModifier.ControlModifier)
    assert word(c) == "Italiam"  # (the next paragraph)
    key(c, Qt.Key.Key_PageDown, Qt.KeyboardModifier.ControlModifier)
    assert c.caret[0] == 2 and word(c) == "Laviniaque"  # (the page without text skipped)
    key(c, Qt.Key.Key_Left)
    assert c.caret[0] == 0 and word(c) == "profugus"
    key(c, Qt.Key.Key_Home, Qt.KeyboardModifier.ControlModifier)
    assert word(c) == "Arma"
    key(c, Qt.Key.Key_L, text="l")  # (as in vim)
    assert word(c) == "virumque"
    window.a_caret.setChecked(False)
    assert c.caret is None


def test_selecting_and_copying(window):
    c = window.canvas
    window.a_caret.setChecked(True)
    key(c, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    key(c, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert c.selected_text() == "Arma virumque cano"
    key(c, Qt.Key.Key_Right)  # (without Shift: the selection goes)
    assert not c.text_sel
    key(c, Qt.Key.Key_V, text="v")
    key(c, Qt.Key.Key_Down, text="")
    assert c.selected_text() == "Troiae qui primus\nItaliam"  # (from the word to the one below it)
    key(c, Qt.Key.Key_Y, text="y")
    assert QApplication.clipboard().text().startswith("Troiae") and not c.text_sel
    assert not c.caret_visual


def test_the_shortcuts_are_the_carets(window):
    from PySide6.QtCore import QEvent

    c = window.canvas
    window.a_caret.setChecked(True)
    event = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_H, Qt.KeyboardModifier.NoModifier, "h")
    event.ignore()
    assert c.event(event) and event.isAccepted()
    window.a_caret.setChecked(False)
    event = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_H, Qt.KeyboardModifier.NoModifier, "h")
    event.ignore()
    c.event(event)
    assert not event.isAccepted()
