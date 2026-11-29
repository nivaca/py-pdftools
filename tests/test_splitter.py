"""The splitter of the left panel (gui/splitter.py): the panel can be closed by dragging its border, and opened
again from the handle that stays at the edge (dragging it, or a double click), or with F7."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from py_pdftools.gui.splitter import FOLDED, HANDLE, OPENED, GripSplitter


def app():
    return QApplication.instance() or QApplication([])


def splitter() -> GripSplitter:
    app()
    s = GripSplitter()
    panel = QWidget()
    panel.setMinimumWidth(80)  # (as the real panel, whose lists have a width of their own)
    s.addWidget(panel)
    s.addWidget(QWidget())
    s.resize(1000, 600)
    s.show()
    s.setSizes([250, 750])
    app().processEvents()
    return s


def double_click(handle):
    pos = QPointF(handle.width() / 2, handle.height() / 2)
    event = QMouseEvent(QMouseEvent.Type.MouseButtonDblClick, pos, handle.mapToGlobal(pos),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(handle, event)


def test_closed_by_dragging_and_opened_again():
    s = splitter()
    assert s.handleWidth() >= HANDLE  # (wide enough to be found at the edge)
    s.moveSplitter(0, 1)  # (the border dragged to the left edge: the panel closes, all of it)
    assert s.sizes()[0] == 0 and s.handle(1).isVisible()
    assert s.handle(1)._closed()  # (the handle shows an arrow)
    s.moveSplitter(220, 1)  # (dragged back from the edge)
    assert s.sizes()[0] >= FOLDED and not s.handle(1)._closed()


def test_a_double_click_closes_and_opens_at_the_width_it_had():
    s = splitter()
    before = s.sizes()[0]
    double_click(s.handle(1))
    assert s.sizes()[0] == 0
    double_click(s.handle(1))
    assert s.sizes()[0] == before  # (as it was)
    bare = GripSplitter()  # (closed before it was ever open: OPENED)
    bare.addWidget(QWidget())
    bare.addWidget(QWidget())
    bare.resize(1000, 600)
    bare.show()
    bare.setSizes([0, 1000])
    assert bare.unfold() and bare.sizes()[0] == OPENED
    assert not bare.unfold()


def test_f7_opens_a_closed_panel(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    app()
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    app().processEvents()
    w.splitter.moveSplitter(0, 1)
    assert w.splitter.sizes()[0] == 0  # (closed, and it stays so: the window doesn't open it by itself)
    w.a_thumbs.setChecked(False)
    w.a_thumbs.setChecked(True)
    assert w.splitter.sizes()[0] >= FOLDED
    w.close()
