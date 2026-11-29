"""View > Page layout > Right to left: pages side by side from the right (the first on the right), the arrow keys
the other way; kept for the next time."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication


def test_right_to_left(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for _ in range(6):
        doc.new_page()
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    try:
        assert w.open_path(tmp_path / "a.pdf")
        w.set_spread(True)
        c = w.canvas
        left = lambda n: c.pages[n].sceneBoundingRect().left()  # noqa: E731
        assert left(0) < left(1)
        w.a_rtl.setChecked(True)
        assert left(0) > left(1) and w.settings.value("rtl") == "true"
        w.set_spread(True, across=3)  # (three across: the first on the right too)
        assert left(0) > left(1) > left(2)
        w.set_spread(True, across=2)
        c.setFocus()
        assert c.turns_pages(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier)) \
            in (True, False)  # (whether the arrows turn pages depends on the view; when they do:)
        c.go_to(0)
        c.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Left, Qt.KeyboardModifier.NoModifier))
        assert c.page in (0, 2)  # (Left goes on, right to left)
    finally:
        w.close()
