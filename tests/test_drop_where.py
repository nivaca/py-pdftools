"""Lo que se suelta en la ventana, donde se suelta: una imagen sobre una página, un sello allí; un PDF con un
documento abierto, la pregunta de qué hacer (abrirlo en una pestaña, insertar sus páginas tras la página bajo el
puntero, combinarlo con este)."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDropEvent, QImage
from PySide6.QtWidgets import QApplication


@pytest.fixture
def win(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for k in range(3):
        doc.new_page(width=400, height=600).insert_text((72, 72), f"Page {k + 1}")
    doc.save(tmp_path / "doc.pdf")
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda *a, **k: True
    w.set_labels_rule("position") if hasattr(w, "set_labels_rule") else None
    w.resize(900, 900)
    w.show()
    assert w.open_path(tmp_path / "doc.pdf")
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.close()
    QApplication.processEvents()


def drop(w, paths, at: QPointF):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    event = QDropEvent(at, Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    w.dropEvent(event)
    QApplication.processEvents()
    return data  # (kept alive until the drop is handled)


def test_a_picture_dropped_on_a_page_is_a_stamp_there(win, tmp_path):
    picture = tmp_path / "logo.png"
    image = QImage(80, 40, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    image.save(str(picture))
    canvas = win.canvas
    item = canvas.pages[0]
    spot = canvas.mapFromScene(item.mapToScene(QPointF(200, 300)))
    at = QPointF(canvas.viewport().mapTo(win, spot))
    drop(win, [picture], at)
    stamps = [a for a in win.annotations if a.kind == "stamp"]
    assert len(stamps) == 1 and stamps[0].page == 0 and stamps[0].image
    x0, y0, x1, y1 = stamps[0].rect
    assert abs((x0 + x1) / 2 - 200) < 3 and abs((y0 + y1) / 2 - 300) < 3  # (centred where it was dropped)


def test_a_pdf_dropped_asks_what_to_do(win, tmp_path, monkeypatch):
    from py_pdftools.gui import window as W

    other = tmp_path / "other.pdf"
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "OTHER")
    d.save(other)
    asked = []
    monkeypatch.setattr(W, "ask_dropped", lambda parent, pdfs, number: (asked.append((pdfs, number)), "insert")[1])
    canvas = win.canvas
    win.show_page(1)  # (page 2 in view, under the pointer)
    QApplication.processEvents()
    spot = canvas.mapFromScene(canvas.pages[1].mapToScene(QPointF(200, 300)))
    keep = drop(win, [other], QPointF(canvas.viewport().mapTo(win, spot)))
    QApplication.processEvents()
    assert asked == [([other], 1)] and win.count == 4 and "OTHER" in win.doc[2].get_text()
    assert win.path == tmp_path / "doc.pdf"  # (the document stays: nothing opened in its place)
    combined = []
    monkeypatch.setattr(W, "ask_dropped", lambda parent, pdfs, number: "combine")
    monkeypatch.setattr(win, "ask_combine", lambda more=None: (combined.append(more), None)[1])
    keep = drop(win, [other], QPointF(5, 5))
    QApplication.processEvents()
    assert combined == [[other]]
    del keep
