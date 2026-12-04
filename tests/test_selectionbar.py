"""La barra junto al texto seleccionado (gui/selectionbar.py): aparece al soltar el ratón bajo la última línea,
marca o copia a un clic, se va al quitar la selección o al desplazarse, y se apaga en la configuración."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "t.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page().insert_text((72, 100), "Arma virumque cano, Troiae qui primus ab oris", fontsize=14)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 700)
    w.show()
    assert w.open_path(path)
    w.set_mode("annotate")
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.close()


def select_line(w):
    w.canvas.select_all_text(0)
    bar = w.selection_bar
    bar.timer.stop()
    bar.place()  # (as if the mouse had been let go WAIT_MS ago)
    return bar


def test_the_bar(window):
    bar = select_line(window)
    assert bar.isVisible() and all(bar.buttons[k].isVisible() for k in ("highlight", "underline", "copy"))
    # Bajo la línea elegida, dentro de la vista
    item = window.canvas.pages[0]
    line = window.canvas.mapFromScene(item.mapToScene(0, 100)).y()
    assert bar.y() > line - 20 and window.canvas.viewport().rect().contains(bar.geometry())
    bar.buttons["copy"].click()
    assert "virumque" in QApplication.clipboard().text()
    bar.buttons["highlight"].click()
    assert [a.kind for a in window.annotations] == ["highlight"] and not bar.isVisible()
    assert not window.canvas.text_sel  # (marked: the selection is gone, and the bar too)


def test_it_goes_away(window):
    bar = select_line(window)
    window.canvas.verticalScrollBar().setValue(window.canvas.verticalScrollBar().value() + 50)
    assert not bar.isVisible()
    bar = select_line(window)
    window.canvas.clear_text_selection()
    assert not bar.isVisible()
    config.set("selection_bar", False)
    window.canvas.select_all_text(0)
    bar.place()
    assert not bar.isVisible()


def test_in_a_document_that_cannot_change(window, monkeypatch):
    monkeypatch.setattr(window.canvas, "editable", False)  # (as a document whose protection forbids it)
    bar = select_line(window)
    assert bar.isVisible() and bar.buttons["copy"].isVisible() and not bar.buttons["highlight"].isVisible()


def test_marking_what_is_selected(window):
    """A markup tool's key over a selection marks it, the tool staying as it was (as Skim); 1-9 and the colours
    of the bar highlight it in that colour of the palette (as calibre)."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    w = window
    w.set_tool("select")
    w.canvas.select_all_text(0)
    w.set_tool("underline")
    assert [a.kind for a in w.annotations] == ["underline"] and w.canvas.mode == "select"
    assert not w.canvas.text_sel
    w.canvas.select_all_text(1)
    QApplication.sendEvent(w.canvas, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_2, Qt.KeyboardModifier.NoModifier,
                                               "2"))
    assert w.annotations[-1].kind == "highlight" and w.annotations[-1].color == w.prefs.palette[1][0]
    bar = select_line(w)
    assert len(bar.swatches) == len(w.prefs.palette) and "(3)" in bar.swatches[2].toolTip()
    bar.swatches[2].click()
    assert w.annotations[-1].color == w.prefs.palette[2][0] and len(w.annotations) == 3


def test_note_replace_and_insert(window, monkeypatch):
    """From the text selected: a highlight with its comment to write, a replacement, an insert-text mark at its
    end, and a squiggly underline; the three of one page only, hidden for a selection across pages."""
    w = window
    focused = []
    monkeypatch.setattr(w.comment, "setFocus", lambda *a: focused.append(True))
    bar = select_line(w)
    assert all(bar.buttons[k].isVisible() for k in ("squiggly", "note", "replace", "insert"))
    bar.buttons["note"].click()
    assert w.annotations[-1].kind == "highlight" and w.selected == [len(w.annotations) - 1] and focused
    assert w.panel.isVisible()
    w.canvas.select_all_text(0)
    line = w.canvas.selection_rects()[0][-1]
    assert w.replace_selected_text()
    # (the strikeout waits for the text written on the page, as with the tool)
    assert w._replacing.kind == "strikeout" and w.canvas._editor["annotation"].intent == "Replace"
    w.canvas.commit_text()
    w.canvas.select_all_text(0)
    assert w.insert_after_selected_text()
    caret = w.canvas._editor["annotation"] if w.canvas._editor else w.annotations[-1]
    # (centred on the end of the last line, on its bottom edge)
    assert caret.kind == "caret" and abs((caret.rect[0] + caret.rect[2]) / 2 - line[2]) < 0.5
    w.canvas.commit_text()
    w.canvas.set_text_selection({"anchor": (0, 0), "head": (1, 2)})
    bar.place()
    assert not bar.buttons["note"].isVisible() and bar.buttons["squiggly"].isVisible()
    assert not w.note_on_selected_text()
