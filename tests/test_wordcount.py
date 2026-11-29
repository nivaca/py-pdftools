"""Tools > Count the words (gui/wordcount.py): the words and characters of the selection, the page and the
document."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication


def test_counts():
    from py_pdftools.gui.wordcount import counts

    assert counts("Arma virumque  cano,\nTroiae") == (4, 27, 23)
    assert counts("") == (0, 0, 0)


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Arma virumque cano", fontsize=12)
    doc.new_page().insert_text((72, 100), "Troiae qui primus ab oris", fontsize=12)
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "a.pdf")
    yield w
    w.close()


def test_the_dialog(window, monkeypatch):
    from py_pdftools.gui import wordcount

    shown = []
    monkeypatch.setattr(wordcount.WordCount, "exec", lambda self: shown.append(self.values))
    assert window.a_word_count.isEnabled()
    window.canvas.set_text_selection({"anchor": (1, 0), "head": (1, 1)})  # (Troiae qui)
    assert window.word_count()
    values = shown[0]
    assert list(values.values())[0][0] == 2  # (the selection)
    assert values["Page 1"][0] == 3 and values["The document (2 pages)"][0] == 8
