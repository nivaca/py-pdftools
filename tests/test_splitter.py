"""The splitter of the left panel (gui/splitter.py): the panel can be closed by dragging its border, and opened
again from the handle that stays at the edge (dragging it, or a double click), or with F7."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QWidget

from py_pdftools.gui.splitter import CLOSED_HANDLE, FOLDED, HANDLE, OPENED, GripSplitter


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


def click(handle, moved=0):
    pos = QPointF(handle.width() / 2, handle.height() / 2)
    for kind, at in ((QMouseEvent.Type.MouseButtonPress, pos), (QMouseEvent.Type.MouseButtonRelease,
                                                              pos + QPointF(moved, 0))):
        buttons = Qt.MouseButton.LeftButton if kind == QMouseEvent.Type.MouseButtonPress else Qt.MouseButton.NoButton
        QApplication.sendEvent(handle, QMouseEvent(kind, at, handle.mapToGlobal(at), Qt.MouseButton.LeftButton,
                                                   buttons, Qt.KeyboardModifier.NoModifier))


def test_closed_the_border_is_wider_and_a_click_opens_it():
    """Closed, the border lies at the window's edge, where the window manager takes the mouse to resize the
    window: it is wider there, and a click (without dragging) opens the panel."""
    s = splitter()
    before = s.sizes()[0]
    s.toggle(0)
    assert s.sizes()[0] == 0 and s.handleWidth() == CLOSED_HANDLE
    click(s.handle(1))
    assert s.sizes()[0] == before and s.handleWidth() == HANDLE
    click(s.handle(1))  # (open: a click does nothing)
    assert s.sizes()[0] == before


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
    # (un documento: sin él, la pantalla de inicio oculta el panel)
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    doc.save(tmp_path / "d.pdf")
    assert w.open_path(tmp_path / "d.pdf")
    app().processEvents()
    w.splitter.moveSplitter(0, 1)
    assert w.splitter.sizes()[0] == 0  # (closed, and it stays so: the window doesn't open it by itself)
    w.a_thumbs.setChecked(False)
    w.a_thumbs.setChecked(True)
    assert w.splitter.sizes()[0] >= FOLDED
    w.close()
