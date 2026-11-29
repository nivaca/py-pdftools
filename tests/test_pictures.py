"""Las páginas como imágenes (gui/pictures.py): la herramienta Imagen de una zona (copiar, guardar, su texto),
con las anotaciones de ahora; y, en el menú de la página, la imagen bajo el puntero y la dirección de un
enlace."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtWidgets import QApplication

from gui_helpers import drag


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "p.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "In principio erat verbum", fontsize=14)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 30), 0)
    pix.set_rect(pix.irect, (0, 128, 255))
    page.insert_image((300, 300, 400, 375), pixmap=pix)
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 400, 200, 420),
                      "uri": "https://example.org/"})
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(900, 800)
    w.show()
    assert w.open_path(path)
    QApplication.processEvents()
    yield w
    w.annotations = w.saved = []
    w.close()


def test_the_picture_of_an_area(window, tmp_path, monkeypatch):
    framed, menus = [], []
    window.canvas.area_framed.connect(lambda page, rect, where: framed.append((page, rect)))
    monkeypatch.setattr(window, "show_menu", lambda menu, where: menus.append([a.text() for a in menu.actions()]))
    window.set_tool("snapshot")
    drag(window, (60, 60), (150, 70), (290, 95))
    assert framed and framed[0][0] == 0
    assert menus == [["Copy as a picture", "Save as a picture…", "Copy the text in it", "Copy the table in it",
                      "Keep it in sight (snapshot)", "Print this area…", "Read it again (OCR)…", "",
                      "Crop the pages to this area…"]]
    page, rect = framed[0]
    assert abs(rect[0] - 60) < 2 and abs(rect[3] - 95) < 2
    image = window.area_image(page, rect)
    # (at 300 dpi; MuPDF 1.28.2, Fedora's, rounds the clip a few pixels narrower than 1.28.6)
    assert image is not None and abs(image.width() - round(230 * 300 / 72)) <= 10
    assert "principio" in window.area_text(page, rect)
    assert window.copy_area(page, rect) and not QApplication.clipboard().image().isNull()
    window.ask_picture_file = lambda title, name: tmp_path / name
    assert window.save_area(page, rect).exists()


def test_with_the_annotations_of_now(window):
    # Un rectángulo rojo sin guardar sale en la imagen
    a = window.new_annotation("rect", 0, (100, 500, 200, 600))
    window.add_drawn(a)
    image = window.area_image(0, (90, 490, 210, 610), dpi=72)
    reds = [image.pixelColor(x, 10).red() > 150 and image.pixelColor(x, 10).green() < 120
            for x in range(image.width())]
    assert any(reds)
    assert window.doc[0].first_annot is None  # (the window's document as it was)


def test_the_picture_and_the_link_under_the_pointer(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMenu

    menu = QMenu()
    window.add_picture_actions(menu, 0, QPointF(350, 330))
    assert [a.text() for a in menu.actions()] == ["Copy the picture", "Save the picture…"]
    xref = window.image_under(0, QPointF(350, 330))[0]
    assert window.copy_picture(xref) and QApplication.clipboard().image().width() == 40
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "pic.png"), ""))
    assert window.save_picture(xref).read_bytes()[:4] == b"\x89PNG"
    menu = QMenu()
    window.add_picture_actions(menu, 0, QPointF(100, 410))
    assert [a.text() for a in menu.actions()] == ["Copy the address of the link"]
    menu.actions()[0].trigger()
    assert QApplication.clipboard().text() == "https://example.org/"
    menu = QMenu()
    window.add_picture_actions(menu, 0, QPointF(500, 700))
    assert menu.actions() == []
