"""The user's own comments (Settings > Annotations, My comments): the right click on a page puts one as a note
there (Add a comment here); without any, the submenu says where to write them."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMenu


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "a.pdf")
    yield w
    w.maybe_discard = lambda: True
    w.close()


def comments_menu(window, monkeypatch) -> QMenu:
    shown = []
    monkeypatch.setattr(window, "show_menu", lambda menu, where: shown.append(menu))
    window.annotation_menu(-1, None, 0, QPointF(100, 120))
    return next(a.menu() for a in shown[0].actions() if a.menu() and "comment" in a.text())


def test_a_comment_put_as_a_note(window, monkeypatch):
    from py_pdftools.core import config

    config.set("snippets", ["Source?", "Cite the edition & page"])
    menu = comments_menu(window, monkeypatch)
    assert [a.text() for a in menu.actions()] == ["Source?", "Cite the edition && page"]
    menu.actions()[1].trigger()
    note = window.annotations[-1]
    assert note.kind == "note" and note.contents == "Cite the edition & page" and note.page == 0
    assert abs(note.rect[0] - 100) < 1 and abs(note.rect[1] - 120) < 1
    window.undo()  # (an annotation like the others)
    assert not window.annotations


def test_without_comments_it_says_where(window, monkeypatch):
    menu = comments_menu(window, monkeypatch)
    assert len(menu.actions()) == 1 and "Settings" in menu.actions()[0].text()


def test_written_in_the_settings(window):
    from py_pdftools.core import config
    from py_pdftools.gui.prefs import SettingsDialog, snippets

    dialog = SettingsDialog(window.prefs, window)
    dialog.snippets.setPlainText("Good point\n\n  Unclear  \n")
    dialog.accept()
    assert snippets() == ["Good point", "Unclear"] and config.get("snippets") == ["Good point", "Unclear"]
