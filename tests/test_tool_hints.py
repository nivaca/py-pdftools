"""A tool chosen says, over the pages, what the mouse and the keys do with it: its first three times, and only
with the hints on (Settings > Appearance), as the tips of the modes."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from py_pdftools.core import config


def test_tool_hints(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    try:
        shown = []
        monkeypatch.setattr(w.hint, "show_text", lambda text: shown.append(text))
        w.set_tool("rect")
        assert shown == []  # (the hints are off at first)
        config.set("hints", True)
        for _ in range(4):
            w.set_tool("select")
            w.set_tool("rect")
        assert len(shown) == 3 and "Shift" in shown[0]
    finally:
        w.close()
