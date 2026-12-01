"""Campos de formulario nuevos (pages/formfields.py; Campos del formulario > Añadir un campo): cada tipo, dibujado
sobre la página, con su nombre y sus opciones; un paso del historial, que Deshacer quita."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from py_pdftools.pages import formfields as F


def test_each_kind(tmp_path):
    doc = pymupdf.open()
    doc.new_page()
    turned = doc.new_page()
    turned.set_rotation(90)
    for i, kind in enumerate(F.KINDS):
        F.add_field(doc, 0, (72, 60 + 50 * i, 300, 90 + 50 * i), kind,
                    choices=["one", "two"] if kind in ("list", "combo", "radio") else None)
    F.add_field(doc, 0, (320, 160, 340, 180), "radio", "Choice1", ["two"])  # (a second button of the group)
    F.add_field(doc, 1, (72, 72, 300, 100), "text")
    doc.save(tmp_path / "f.pdf")
    got = [(w.field_name, w.field_type_string) for p in pymupdf.open(tmp_path / "f.pdf") for w in p.widgets()]
    assert ("Choice1", "RadioButton") in got and got.count(("Choice1", "RadioButton")) == 2
    assert {t for _n, t in got} == {"Text", "CheckBox", "RadioButton", "ListBox", "ComboBox", "Signature"}
    saved = pymupdf.open(tmp_path / "f.pdf")
    date = next(w for w in saved[0].widgets() if w.field_name == "Date1")
    kind, parent = saved.xref_get_key(date.xref, "Parent")
    # (the scripts are the field's: its parent, or the widget itself where PyMuPDF makes them one, as 1.28 does)
    field = int(parent.split()[0]) if kind == "xref" else date.xref
    def script(key):
        action = int(saved.xref_get_key(field, f"AA/{key}")[1].split()[0])
        kind, js = saved.xref_get_key(action, "JS")  # (a string, or a stream)
        return saved.xref_stream(int(js.split()[0])).decode() if kind == "xref" else js

    scripts = [script("F"), script("K")]
    assert "AFDate_FormatEx" in scripts[0] and "AFDate_KeystrokeEx" in scripts[1]
    with pytest.raises(F.FieldError):
        F.add_field(doc, 0, (10, 10, 100, 40), "text", "Text1")  # (a name taken)
    with pytest.raises(F.FieldError):
        F.add_field(doc, 0, (10, 10, 100, 40), "list")  # (a list without choices)
    with pytest.raises(F.FieldError):
        F.add_field(doc, 0, (10, 10, 11, 11), "text")  # (too small)


def test_drawn_in_the_window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    from py_pdftools.gui.window import MainWindow

    d = pymupdf.open()
    d.new_page()
    d.save(tmp_path / "d.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda *a, **k: True
    w.resize(900, 900)
    w.show()
    try:
        assert w.open_path(tmp_path / "d.pdf")
        QApplication.processEvents()
        w.ask_field = lambda kind: ("Surname", [], "Your surname")
        assert w.start_new_field("text") and w.canvas.mode == "fieldarea"
        canvas = w.canvas

        def mouse(kind, p):
            pos = QPointF(canvas.mapFromScene(canvas.pages[0].mapToScene(p)))
            buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
            event = QMouseEvent(kind, pos, pos, Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier)
            {QEvent.Type.MouseButtonPress: canvas.mousePressEvent, QEvent.Type.MouseMove: canvas.mouseMoveEvent,
             QEvent.Type.MouseButtonRelease: canvas.mouseReleaseEvent}[kind](event)

        mouse(QEvent.Type.MouseButtonPress, QPointF(100, 100))
        mouse(QEvent.Type.MouseMove, QPointF(300, 130))
        mouse(QEvent.Type.MouseButtonRelease, QPointF(300, 130))
        QApplication.processEvents()
        assert [x.field_name for x in w.doc[0].widgets()] == ["Surname"] and w.canvas.mode != "fieldarea"
        w.undo()
        assert not list(w.doc[0].widgets() or [])
        assert w.start_new_field("check")
        canvas.keyPressEvent(__import__("PySide6.QtGui", fromlist=["QKeyEvent"]).QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
        assert w._field_pending is None and w.canvas.mode != "fieldarea"  # (Escape: none added)
    finally:
        w.close()
