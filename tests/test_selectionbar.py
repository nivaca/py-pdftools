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
