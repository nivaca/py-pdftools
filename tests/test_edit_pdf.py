"""El modo Editar PDF (gui/editing.py, pages/contentedit.py): el texto de un bloque cambiado en el contenido mismo
(con su fuente si la tiene, su tamaño, su color), un texto nuevo, una imagen nueva, una imagen girada; cada cambio,
un paso del historial."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.pages import contentedit as E


@pytest.fixture
def source(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 100), "Hello old world", fontsize=14, color=(0.8, 0, 0))
    p.insert_textbox(pymupdf.Rect(72, 200, 400, 300), "A paragraph of several lines that runs along and wraps "
                     "about this box, so that it is read as a paragraph and flows again.", fontsize=11,
                     fontname="tiro")
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.clear_with(90)
    p.insert_image(pymupdf.Rect(72, 400, 192, 460), pixmap=pix)
    d.save(tmp_path / "s.pdf")
    return tmp_path / "s.pdf"


def test_blocks_and_their_look(source):
    page = pymupdf.open(source)[0]
    blocks = E.blocks(page)
    hello = next(b for b in blocks if "Hello" in b.text)
    assert abs(hello.size - 14) < 0.5 and hello.colour == 0xCC0000 and hello.family == "sans-serif"
    para = next(b for b in blocks if "paragraph" in b.text)
    assert para.flowing and "\n" not in para.text and para.family == "serif"
    assert E.block_at(page, 80, 95) == hello and E.block_at(page, 500, 700) is None


def test_text_replaced_in_the_content(source):
    doc = pymupdf.open(source)
    hello = next(b for b in E.blocks(doc[0]) if "Hello" in b.text)
    E.replace_block(doc, 0, hello, "Hello new world")
    text = doc[0].get_text()
    assert "new world" in text and "old" not in text
    again = next(b for b in E.blocks(doc[0]) if "Hello" in b.text)
    assert abs(again.size - 14) < 0.5 and again.colour == 0xCC0000  # (its size and colour kept)
    assert len(doc[0].get_images()) == 1  # (the picture untouched)
    gone = next(b for b in E.blocks(doc[0]) if "paragraph" in b.text)
    E.replace_block(doc, 0, gone, "")  # (empty: the block taken away)
    assert "paragraph" not in doc[0].get_text()


def test_new_text_and_picture(source, tmp_path):
    doc = pymupdf.open(source)
    E.add_text(doc, 0, (300, 500, 500, 560), "Added here", 12, 0x0000FF, "serif")
    assert "Added here" in doc[0].get_text()
    with pytest.raises(E.EditError):
        E.add_text(doc, 0, (300, 500, 500, 560), "  ")
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 64, 32), False)
    pix.clear_with(30)
    box = E.add_picture(doc, 0, 400, 600, pix.tobytes("png"))
    assert len(doc[0].get_images()) == 2 and box[0] == 400 and abs((box[2] - box[0]) - 48) < 1
    with pytest.raises(E.EditError):
        E.add_picture(doc, 0, 0, 0, b"not a picture")


def test_from_the_window(source, tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda *a, **k: True
    w.show()
    try:
        assert w.open_path(source)
        w.set_mode("editpdf")
        assert w.canvas.mode == "edittext" and w.tool_actions["objects"].isEnabled()
        # En su sitio: un campo sobre el bloque, con su texto; lo escrito entra en la página al terminar
        assert w.edit_text_at(0, 80, 95) and w._inline is not None
        field = w._inline["editor"]
        assert field.toPlainText() == "Hello old world"
        field.setPlainText("Hello edited world")
        assert w.finish_inline() and w._inline is None
        assert "edited world" in w.doc[0].get_text()
        assert not w.edit_text_at(0, 500, 750)  # (no text there)
        # Lo que no cabe no se escribe: el campo sigue abierto con lo escrito; dejarlo no cambia nada
        assert w.edit_text_at(0, 80, 95)
        w._inline["editor"].setPlainText("Hello " * 2000)
        assert not w.finish_inline() and w._inline is not None
        w.cancel_inline()
        assert w._inline is None and "edited world" in w.doc[0].get_text()
        # El diálogo, para el tamaño, el color y la fuente
        w.ask_text = lambda **look: {**{k: look.get(k) for k in ("size", "colour", "align", "bold", "italic")},
                                     "text": "Hello edited world", "family": ""}
        block = w._block_at(0, 80, 95)
        assert w.edit_text_dialog(0, block) and "edited world" in w.doc[0].get_text()
        w.undo()
        w.ask_text = lambda **look: {"text": "Brand new", "size": 12.0, "colour": 0, "family": "sans-serif",
                                     "align": "left", "bold": True, "italic": False}
        assert w.add_text_in(0, (300, 600, 500, 650)) and "Brand new" in w.doc[0].get_text()
        pic = tmp_path / "p.png"
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 30, 30), False)
        pix.clear_with(10)
        pix.save(str(pic))
        w.ask_picture = lambda: pic
        assert w.add_picture_at(0, 300, 700) and len(w.doc[0].get_images()) == 2
        w.undo()
        w.undo()
        w.undo()
        assert "Hello old world" in w.doc[0].get_text() and len(w.doc[0].get_images()) == 1
        # A picture turned a quarter: its box, upright, becomes lying down
        image = next(o for o in w.objects_for(0) if o.kind == "image")
        x0, y0, x1, y1 = image.rect
        assert w.object_turned(0, image, "right")
        turned = next(o for o in w.objects_for(0) if o.kind == "image")
        assert abs((turned.rect[2] - turned.rect[0]) - (y1 - y0)) < 1
        assert abs((turned.rect[3] - turned.rect[1]) - (x1 - x0)) < 1
    finally:
        w.close()
