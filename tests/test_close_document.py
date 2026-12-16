"""Archivo > Cerrar el documento (Ctrl+W): solo el documento, su pestaña o su ventana; el último deja una ventana
(o pestaña) vacía y el programa sigue abierto; si el usuario conserva el documento (sus cambios), la vacía se
va. Salir (Ctrl+Q, y también Alt+F4) cierra todo."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication


@pytest.fixture
def pdfs(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    paths = []
    for name in ("one", "two"):
        path = tmp_path / f"{name}.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), name)
        doc.save(path)
        paths.append(path)
    yield paths
    from py_pdftools.gui.window import _WINDOWS

    for w in list(_WINDOWS):
        w.annotations = w.saved = []
        if w.host is not None:
            w.host.close()
        w.close()
    _WINDOWS.clear()
    QApplication.processEvents()


def open_ones():
    from py_pdftools.gui.window import _WINDOWS

    return [w for w in _WINDOWS if w.is_open()]


def test_the_keys():
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    w = MainWindow()
    try:
        # (named, not only the platform's: Windows and Linux without a desktop have no key for Quit)
        assert QKeySequence("Ctrl+W") in w.a_close.shortcuts()
        assert w.a_close.text() == "Close document"
        assert {QKeySequence("Ctrl+Q"), QKeySequence("Alt+F4")} <= set(w.a_quit.shortcuts())
        assert len(set(w.a_quit.shortcuts())) == len(w.a_quit.shortcuts())  # (each once)
    finally:
        w.close()


def test_tabs(pdfs):
    from py_pdftools.gui.tabs import open_in_tab

    first = open_in_tab(pdfs[0])
    second = open_in_tab(pdfs[1], near=first)
    host = first.host
    QApplication.processEvents()
    assert second.close_document()  # (one of two: only its tab goes)
    assert host.windows() == [first] and host.isVisible()
    assert first.close_document()  # (the last: an empty tab takes its place)
    QApplication.processEvents()
    left = open_ones()
    assert host.isVisible() and len(left) == 1 and left[0] is not first and left[0].path is None
    assert left[0].host is host
    assert not left[0].close_document()  # (nothing to close: it stays)
    assert open_ones() == left


def test_a_window_by_itself(pdfs):
    from py_pdftools.gui import open_window

    win = open_window(pdfs[0])
    win.ask_recover = lambda when: False
    QApplication.processEvents()
    win.maybe_discard = lambda: False  # (the user keeps its unsaved changes)
    assert not win.close_document()
    assert open_ones() == [win] and win.path == pdfs[0]
    del win.maybe_discard
    assert win.close_document()
    QApplication.processEvents()
    left = open_ones()
    assert len(left) == 1 and left[0] is not win and left[0].path is None and left[0].isVisible()


@pytest.mark.parametrize("in_tab", [False, True])
def test_it_asks_before_the_empty_one_comes(pdfs, in_tab):
    """The last document with unsaved changes: Close document asks about them while it is still in front, before
    the empty window (or tab) that takes its place is opened; and only once (Discard leaves it modified)."""
    from PySide6.QtWidgets import QMessageBox

    from py_pdftools.gui import open_window
    from py_pdftools.gui.tabs import open_in_tab

    win = open_in_tab(pdfs[0]) if in_tab else open_window(pdfs[0])
    win.ask_recover = lambda when: False
    QApplication.processEvents()
    win.is_modified = lambda: True
    asked = []

    def ask():
        asked.append([w for w in open_ones() if w is not win])  # (the others open when it asks)
        return QMessageBox.StandardButton.Discard

    win.ask_unsaved = ask
    assert win.close_document()
    QApplication.processEvents()
    assert asked == [[]]
    left = open_ones()
    assert len(left) == 1 and left[0] is not win and left[0].path is None


def test_ctrl_q_in_an_empty_tab(pdfs, monkeypatch):
    """An empty window as a tab (no document: the page hidden, the start screen in its place) keeps the focus
    inside the tab, so that Ctrl+Q reaches Quit; it was left on the window of tabs, where the key did nothing."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from py_pdftools.gui.tabs import open_in_tab

    win = open_in_tab(None)
    host = win.host
    host.activateWindow()
    # (con la máquina ocupada, como cuando todas las pruebas corren a la vez, la ventana tarda en activarse y el
    # foco en llegar: un solo processEvents no bastaba)
    QTest.qWaitForWindowActive(host, 5000)
    for _ in range(500):
        QApplication.processEvents()
        if QApplication.focusWidget() is not None:
            break
        QTest.qWait(10)
    focused = QApplication.focusWidget()
    assert focused is not None and win.isAncestorOf(focused) or focused is win
    asked = []
    monkeypatch.setattr(win, "quit_program", lambda: asked.append(1) or True)
    win.a_quit.triggered.disconnect()
    win.a_quit.triggered.connect(lambda _=False: win.quit_program())
    QTest.keyClick(focused, Qt.Key.Key_Q, Qt.KeyboardModifier.ControlModifier)
    assert asked == [1]
