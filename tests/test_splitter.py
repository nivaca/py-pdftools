"""The splitter of the left panel (gui/splitter.py): it can't be folded away by a drag, and a state kept folded
(by an older version) is opened again, when the window starts and with F7."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QSplitter, QWidget

from py_pdftools.gui.splitter import OPENED, GripSplitter


def app():
    return QApplication.instance() or QApplication([])


def folded_state() -> bytes:
    """The state an older window kept after its left panel was dragged to nothing."""
    old = QSplitter()
    old.addWidget(QWidget())
    old.addWidget(QWidget())
    old.resize(1000, 600)
    old.show()
    old.setSizes([0, 1000])
    app().processEvents()
    return old.saveState()


def test_a_folded_state_is_opened_again_and_cant_be_folded():
    app()
    s = GripSplitter()
    panel = QWidget()
    panel.setMinimumWidth(80)  # (as the real panel, whose lists have a width of their own)
    s.addWidget(panel)
    s.addWidget(QWidget())
    s.resize(1000, 600)
    s.show()
    s.restoreState(folded_state())
    assert not s.childrenCollapsible()  # (the state kept said otherwise)
    assert s.sizes()[0] >= 80  # (no longer folded: at least the panel's own minimum)
    s.moveSplitter(0, 1)  # (the handle dragged to the left edge: the panel keeps its minimum)
    assert s.sizes()[0] >= 80
    # A pane without a width of its own, folded: unfold opens it to OPENED, once
    bare = GripSplitter()
    bare.addWidget(QWidget())
    bare.addWidget(QWidget())
    bare.resize(1000, 600)
    bare.show()
    bare.setSizes([0, 1000])
    assert bare.unfold() and bare.sizes()[0] == OPENED
    assert not bare.unfold()


def test_the_window_opens_a_folded_panel(tmp_path, monkeypatch):
    """A panel folded away (a state kept by an older version) is opened again by F7 (Page thumbnails)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    w.resize(1200, 800)
    w.show()
    app().processEvents()
    w.splitter.restoreState(folded_state())
    w.splitter.setChildrenCollapsible(True)  # (as an older version let a drag do)
    w.splitter.setSizes([0, 1200])
    assert w.splitter.sizes()[0] == 0
    w.a_thumbs.setChecked(False)
    w.a_thumbs.setChecked(True)
    assert w.splitter.sizes()[0] >= 40
    w.close()
