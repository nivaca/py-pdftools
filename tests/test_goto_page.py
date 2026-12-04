"""Go to page from the keyboard (View > Go to > Go to page, Ctrl+Alt+P): the box of the page takes +N and -N,
a percentage and a word of a bookmark; its text is chosen when it gets the focus; the wheel over it turns
pages."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "b.pdf"
    doc = pymupdf.open()
    for _ in range(20):
        doc.new_page()
    doc.set_toc([[1, "Introduction", 2], [1, "Chapter on Rhetoric", 11]])
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1900, 800)  # (wide enough for the box of the page on its toolbar, with icons of 22 points)
    w.show()
    assert w.open_path(path)
    yield w
    w.close()


def test_what_the_box_takes(window):
    w = window
    w.go_place(4)
    assert w.go_to_typed("+3") and w.page == 7
    assert w.go_to_typed("-5") and w.page == 2
    assert w.go_to_typed("50 %") and w.page == 10
    assert w.go_to_typed("rhetoric") and w.page == 10  # (a word of a bookmark's title)
    assert w.go_to_typed("Introduction") and w.page == 1
    assert w.go_to_typed("+100") and w.page == 19  # (no further than the last)
    assert not w.go_to_typed("nothing like it")


def test_the_box_and_the_command(window):
    w = window
    from PySide6.QtTest import QTest

    w.activateWindow()  # (an active window, as on a desktop: else no widget takes the focus)
    QTest.qWaitForWindowActive(w)
    box = next(b for b in w.a_page_number.boxes() if b.isVisible())
    w.a_goto_page.trigger()
    QApplication.processEvents()
    assert box.hasFocus() and box.selectedText() == box.text()
    assert "Introduction" in box.titles.stringList()
    w.go_place(5)
    before = w.page
    QApplication.sendEvent(box, QWheelEvent(QPointF(5, 5), QPointF(box.mapToGlobal(QPoint(5, 5))), QPoint(0, 0),
                                            QPoint(0, -120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                            Qt.ScrollPhase.NoScrollPhase, False))
    QApplication.processEvents()
    assert w.page == before + 1  # (down: the next page)


def test_without_the_box_a_dialog_asks(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    w = window
    w.resize(600, 700)  # (the toolbar too narrow: the box goes into its overflow menu)
    QApplication.processEvents()
    if any(b.isVisible() for b in w.a_page_number.boxes()):
        pytest.skip("the box still fits")
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("+2", True))
    w.go_place(3)
    w.a_goto_page.trigger()
    assert w.page == 5
