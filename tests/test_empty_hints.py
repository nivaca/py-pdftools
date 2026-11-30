"""Los paneles vacíos dicen cómo llenarlos (gui/emptyhint.py): Marcadores sin marcadores, Anotaciones sin
anotaciones; el aviso se va cuando tienen algo."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_empty_panels_say_how_to_fill_them(tmp_path, monkeypatch):
    from py_pdftools.annotate.annots import Annotation
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        w.outline_empty.check()
        assert not w.outline_empty.label.isHidden() and "Ctrl+B" in w.outline_empty.label.text()
        assert not w.annots_empty.label.isHidden() and "H highlights" in w.annots_empty.label.text()
        w.add(Annotation("rect", 0, (100, 100, 200, 200), "#ff0000"))
        assert w.annots_empty.label.isHidden()
        w.doc.set_toc([[1, "One", 1]])
        w._outline_fill()
        assert w.outline_empty.label.isHidden()
        w.annotations = w.saved = []
    finally:
        w.close()
