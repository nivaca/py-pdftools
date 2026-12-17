"""Salir con más de un documento abierto, o cerrar una ventana de pestañas que tiene varios, pregunta antes
(Settings > General > "Warn before closing several documents at once"); con uno solo, o con la casilla
apagada, no pregunta. "Warn me again next time" sin marcar apaga el aviso."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config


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
    from py_pdftools.gui import tabs
    from py_pdftools.gui.window import _WINDOWS

    monkeypatch.setattr(tabs, "_ask_close_many", lambda parent, count, quitting: (True, True))
    for w in list(_WINDOWS):
        w.annotations = w.saved = []
        if w.host is not None:
            w.host.close()
        w.close()
    _WINDOWS.clear()
    QApplication.processEvents()


def asking(monkeypatch, answer):
    """The question answered with ANSWER (close, warn again); what it was asked, in the list returned."""
    from py_pdftools.gui import tabs

    asked = []

    def ask(parent, count, quitting):
        asked.append((count, quitting))
        return answer

    monkeypatch.setattr(tabs, "_ask_close_many", ask)
    return asked


def test_a_window_of_tabs(pdfs, monkeypatch):
    from py_pdftools.gui.tabs import open_in_tab

    first = open_in_tab(pdfs[0])
    open_in_tab(pdfs[1], near=first)
    host = first.host
    QApplication.processEvents()
    asked = asking(monkeypatch, (False, True))
    assert not host.close()  # (the user keeps them)
    assert asked == [(2, False)] and host.isVisible() and len(host.windows()) == 2
    asked = asking(monkeypatch, (True, True))
    assert host.close()
    assert asked == [(2, False)] and config.get("warn_many") is True


def test_one_document_and_the_setting(pdfs, monkeypatch):
    from py_pdftools.gui.tabs import may_close_many, open_in_tab

    first = open_in_tab(pdfs[0])
    QApplication.processEvents()
    asked = asking(monkeypatch, (True, False))
    assert may_close_many(None, [first])  # (one only: nothing asked)
    second = open_in_tab(pdfs[1], near=first)
    assert may_close_many(None, [first, second], quitting=True)
    assert asked == [(2, True)] and config.get("warn_many") is False  # ("Warn me again" left unticked)
    assert may_close_many(None, [first, second]) and len(asked) == 1  # (the warning is off now)


def test_quit(pdfs, monkeypatch):
    from py_pdftools import gui
    from py_pdftools.gui.tabs import open_in_tab

    first = open_in_tab(pdfs[0])
    open_in_tab(pdfs[1], near=first)
    QApplication.processEvents()
    asked = asking(monkeypatch, (False, True))
    assert not gui.quit_all()
    assert asked == [(2, True)] and first.is_open()
    quits = []
    monkeypatch.setattr(QApplication.instance(), "quit", lambda: quits.append(1))
    asking(monkeypatch, (True, True))
    assert gui.quit_all() and quits == [1] and not first.is_open()


def test_the_setting_in_the_dialog(pdfs):
    from py_pdftools.gui.prefs import SettingsDialog
    from py_pdftools.gui.tabs import open_in_tab

    win = open_in_tab(pdfs[0])
    dialog = SettingsDialog(win.prefs, win)
    assert dialog.warn_many.isChecked()
    dialog.warn_many.setChecked(False)
    dialog.accept()
    assert config.get("warn_many") is False


def test_tabs_show_what_is_not_saved(pdfs, monkeypatch):
    """A tab whose document has changes not saved says so (an asterisk, and in its tooltip and the window's
    title); a middle click closes a tab; Close the other tabs leaves only one."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.tabs import open_in_tab

    first = open_in_tab(pdfs[0])
    second = open_in_tab(pdfs[1], near=first)
    host = first.host
    asking(monkeypatch, (True, True))
    tabs = host.side_of(first)
    first.add(Annotation("rect", 0, (100, 100, 200, 200), "#ff0000"))
    QApplication.processEvents()
    assert tabs.tabText(tabs.indexOf(first)) == "one.pdf *" and tabs.tabText(tabs.indexOf(second)) == "two.pdf"
    host.show_window(first)
    assert host.isWindowModified()
    first.annotations = first.saved = []
    first.refresh()
    assert tabs.tabText(tabs.indexOf(first)) == "one.pdf" and not host.isWindowModified()
    bar = tabs.tabBar()
    count = tabs.count()
    pos = QPointF(bar.tabRect(tabs.indexOf(second)).center())
    release = QMouseEvent(QEvent.Type.MouseButtonRelease, pos, pos, Qt.MouseButton.MiddleButton,
                          Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(bar, release)
    QApplication.processEvents()
    assert tabs.count() == count - 1
    open_in_tab(pdfs[1], near=first)
    QApplication.processEvents()
    assert host.close_others(first) >= 1 and host.windows() == [first]


def test_the_tab_menu_renames_its_file(pdfs, monkeypatch):
    """Rename… in the menu of a tab: the same as File > This file > Rename (the name asked for)."""
    from PySide6.QtWidgets import QInputDialog

    from py_pdftools.gui.tabs import open_in_tab

    first = open_in_tab(pdfs[0])
    host = first.host
    menu = host.tab_menu(host.side_of(first), first)
    rename = next(a for a in menu.actions() if a.text() == "Rename…")
    assert rename.isEnabled()
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("First chapter", True)))
    rename.trigger()
    assert first.path.name == "First chapter.pdf" and not pdfs[0].exists()


def test_the_tabs_menu(pdfs):
    """File > Tabs: Next tab, Previous tab (going round), Close the other tabs, Move to the other side, and the
    open documents listed at its end, the one shown ticked."""
    from PySide6.QtWidgets import QMenu

    from py_pdftools.gui.tabs import open_in_tab

    first = open_in_tab(pdfs[0])
    second = open_in_tab(pdfs[1], near=first)
    host = first.host
    QApplication.processEvents()
    menu = next(o for o in first.a_open_tab.associatedObjects() if isinstance(o, QMenu) and o is not first.m_file)
    first._tabs_menu(menu)
    listed = [a for a in first._tab_list if not a.isSeparator()]
    assert [a.text() for a in listed] == [pdfs[0].name, pdfs[1].name]
    assert listed[0].isChecked() and not listed[1].isChecked() and first.a_next_tab.isEnabled()
    listed[1].trigger()
    assert host.sides[0].currentWidget() is second
    second.a_next_tab.trigger()  # (from the last, round to the first)
    assert host.sides[0].currentWidget() is first
    first.a_prev_tab.trigger()
    assert host.sides[0].currentWidget() is second
    second.a_tab_other_side.trigger()
    assert host.side_of(second) is host.sides[1]
    first._tabs_menu(menu)  # (opened again: the list made anew, not added to)
    assert len([a for a in first._tab_list if not a.isSeparator()]) == 2
    first.a_close_other_tabs.trigger()
    assert host.windows() == [first]
    first._tabs_menu(menu)
    assert not first.a_next_tab.isEnabled() and not first.a_close_other_tabs.isEnabled()


def test_the_two_sides_scrolled_together(pdfs, tmp_path):
    """Scroll the two sides together: the other side follows page by page, the pages between them kept as
    they were when it was turned on, at the same share of the page; with one side only, it is off."""
    from PySide6.QtTest import QTest

    from py_pdftools.gui.tabs import open_in_tab

    paths = []
    for name, count in (("left", 8), ("right", 10)):
        doc = pymupdf.open()
        for _ in range(count):
            doc.new_page()
        doc.save(tmp_path / f"{name}.pdf")
        paths.append(tmp_path / f"{name}.pdf")
    left = open_in_tab(paths[0])
    right = open_in_tab(paths[1], near=left)
    host = left.host
    host.resize(1200, 800)
    host.show()
    assert not left.a_scroll_together.isEnabled()
    left.a_scroll_together.setChecked(True)  # (one side only: refused)
    assert not host.together and not left.a_scroll_together.isChecked()
    right.a_tab_other_side.trigger()
    QApplication.processEvents()
    assert left.a_scroll_together.isEnabled() and right.a_scroll_together.isEnabled()
    right.go_place(2, 0.0, remember=False)
    left.a_scroll_together.setChecked(True)
    assert host.together and host.offset == 2 and right.a_scroll_together.isChecked()
    left.go_place(4, 200.0, remember=False)
    QTest.qWait(50)
    assert right.page == 6 and abs(right._resume_top() - 200.0) < 3
    right.go_place(3, 0.0, remember=False)  # (the other way too)
    QTest.qWait(50)
    assert left.page == 1
    right.a_scroll_together.setChecked(False)
    assert not host.together and not left.a_scroll_together.isChecked()
    left.go_place(5, 0.0, remember=False)
    assert right.page == 3
    # De nuevo juntos, y la vista deja de estar dividida: se apaga
    left.a_scroll_together.setChecked(True)
    right.a_tab_other_side.trigger()
    QApplication.processEvents()
    assert not host.together and not left.a_scroll_together.isEnabled()


def test_a_second_view_of_the_same_document(pdfs, tmp_path):
    """Open a second view: the same document on the other side; what is annotated in either is in both (the
    first keeps it, and its history); the pages are changed only in the first, and the second follows; it
    never asks on closing, isn't in the session, and goes with the first."""
    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.tabs import open_in_tab
    from py_pdftools.gui.window import _WINDOWS

    path = tmp_path / "long.pdf"
    doc = pymupdf.open()
    for _ in range(6):
        doc.new_page()
    doc.save(path)
    first = open_in_tab(path)
    host = first.host
    first.show_page(4)
    twin = first.a_second_view.trigger() or first.twins[0]
    assert twin.twin_of is first and twin.path == path and twin.page == 4
    assert host.side_of(twin) is host.sides[1] and twin.work is not None and twin.work != first.work
    note = Annotation(kind="note", page=1, rect=(10, 10, 30, 30))
    twin.change([note])  # (annotated in the second: kept by the first)
    assert first.annotations == [note] and twin.annotations == [note] and first.is_modified()
    assert not twin.is_modified()
    twin.undo()
    assert first.annotations == [] and twin.annotations == []
    first.redo()
    assert twin.annotations == [note]
    # Las páginas: no desde la segunda; desde la primera, la segunda las sigue
    from py_pdftools.pages import arrange

    assert not twin.arrange_pages(arrange.Delete((1,)), ask=False) and first.count == 6
    assert first.arrange_pages(arrange.Delete((6,)), ask=False)
    assert first.count == 5 and twin.count == 5
    twin_work = twin.work
    # Al cerrar la primera, la segunda se va (sin preguntar), y su copia también
    first.annotations = first.saved = []
    first.drop_work()
    first.close()
    QApplication.processEvents()
    assert not twin.is_open() and not first.twins and not twin_work.exists()  # (the window of tabs, gone too)
    assert all(w.twin_of is None for w in _WINDOWS if w.is_open())
