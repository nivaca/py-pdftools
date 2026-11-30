"""The style bar of Annotate: the palette's colours and three widths; a click changes the annotations chosen, or
else the style of the tool in use."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_style_bar(tmp_path, monkeypatch):
    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda: True
    try:
        assert w.open_path(path)
        bar = next(b for b in w.tool_bars if b.objectName() == "style")
        assert len(bar.actions()) == len(w.prefs.palette) + 3
        w.add(Annotation("rect", 0, (100, 100, 200, 200), "#ff0000"))
        w.selected = [0]
        green = w.prefs.palette[1][0]
        w.style_actions[1].trigger()
        assert w.annotations[0].color == green
        w.style_actions[-1].trigger()  # (the widest)
        assert w.annotations[0].width == 4.0
        w.selected = []
        w.set_tool("ellipse")
        w.style_actions[2].trigger()
        assert w.prefs.style("ellipse").color == w.prefs.palette[2][0]
        w.set_tool("select")
        assert not w.apply_style("color", "#000000") and "Choose a tool" in w.statusBar().currentMessage()
    finally:
        w.close()
