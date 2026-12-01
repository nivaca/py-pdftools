"""La herramienta Seleccionar objetos (core/pageobjects.py, gui/objecttool.py, gui/objects.py): los objetos de la
página hallados con sus cajas, también en una página girada; borrados, movidos, escalados, de otro color, al frente
o al fondo, cada cambio un paso del historial; y su menú."""

import io

import pikepdf
import pymupdf
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QApplication, QMenu

from py_pdftools.core import pageobjects as po


def sample(path, rotation=0):
    d = pymupdf.open()
    p = d.new_page(width=400, height=300)
    p.insert_text((50, 60), "Hello", fontsize=20)
    p.draw_rect((100, 100, 200, 150), color=(1, 0, 0), fill=(0, 0, 1))
    p.insert_image(pymupdf.Rect(250, 50, 350, 120), pixmap=pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 10, 10), 0))
    p.insert_text((50, 250), "World", fontsize=12)
    p.set_rotation(rotation)
    d.save(path)
    return path


def found(data_or_path):
    src = io.BytesIO(data_or_path) if isinstance(data_or_path, bytes) else data_or_path
    pdf = pikepdf.open(src)
    doc = pymupdf.open("pdf", data_or_path) if isinstance(data_or_path, bytes) else pymupdf.open(data_or_path)
    ops, objs = po.page_objects(pdf, 0, doc[0])
    return pdf, doc, ops, objs


def edited(pdf, ops, change) -> bytes:
    ed = po.Editor(ops)
    change(ed)
    po.set_contents(pdf, 0, ed.write())
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()


def near(a, b, by=1.5):
    return all(abs(x - y) <= by for x, y in zip(a, b))


def test_found(tmp_path):
    _, doc, _, objs = found(sample(tmp_path / "a.pdf"))
    assert [o.kind for o in objs] == ["text", "path", "image", "text"]
    # (where MuPDF says the picture is: PyMuPDF 2 keeps its proportions, Fedora's 1.28.2 doesn't)
    picture = doc[0].get_image_info()[0]["bbox"]
    assert objs[0].text == "Hello" and near(objs[1].rect, (100, 100, 200, 150)) and near(objs[2].rect, picture)
    assert po.at(objs, 150, 120) is objs[1] and po.at(objs, 10, 10) is None
    assert po.inside(objs, (0, 0, 220, 200)) == objs[:2]
    # Girada: las cajas, como se muestra la página
    _, doc, _, turned = found(sample(tmp_path / "b.pdf", 90))
    shown = (pymupdf.Rect(100, 100, 200, 150) * doc[0].rotation_matrix)
    assert near(turned[1].rect, tuple(shown))


@pytest.mark.parametrize("rotation", [0, 90])
def test_moved_deleted_scaled(tmp_path, rotation):
    pdf, doc, ops, objs = found(sample(tmp_path / "a.pdf", rotation))
    user = po.user_change(doc[0], po.translation(10, 20))
    data = edited(pdf, ops, lambda ed: [ed.transform(o, user) for o in objs])
    _, _, ops2, after = found(data)
    for a, b in zip(objs, after):
        assert near(b.rect, (a.rect[0] + 10, a.rect[1] + 20, a.rect[2] + 10, a.rect[3] + 20))
    # Escalada al doble la imagen, desde su esquina; el texto también se escala
    pdf2 = pikepdf.open(io.BytesIO(data))
    img = after[2]
    x0, y0, x1, y1 = img.rect
    shown = (2, 0, 0, 2, x0 - 2 * x0, y0 - 2 * y0)
    data2 = edited(pdf2, ops2, lambda ed: ed.transform(img, po.user_change(pymupdf.open("pdf", data)[0], shown)))
    assert near(found(data2)[3][2].rect, (x0, y0, x0 + 2 * (x1 - x0), y0 + 2 * (y1 - y0)))
    t0 = after[0].rect
    twice = (2, 0, 0, 2, t0[0] - 2 * t0[0], t0[1] - 2 * t0[1])
    data_t = edited(pikepdf.open(io.BytesIO(data)), ops2,
                    lambda ed: ed.transform(after[0], po.user_change(pymupdf.open("pdf", data)[0], twice)))
    big = found(data_t)[3][0]
    assert big.text == "Hello" and big.rect[2] - big.rect[0] > 1.8 * (t0[2] - t0[0])
    # Borrados: el primer texto y la imagen; lo demás sigue
    data3 = edited(pikepdf.open(io.BytesIO(data)), ops2, lambda ed: (ed.delete(after[0]), ed.delete(after[2])))
    left = found(data3)[3]
    assert [o.kind for o in left] == ["path", "text"] and left[1].text == "World"
    assert "Hello" not in pymupdf.open("pdf", data3)[0].get_text()


def test_colours_and_stacking(tmp_path):
    pdf, doc, ops, objs = found(sample(tmp_path / "a.pdf"))

    def change(ed):
        ed.colour(objs[1], fill=(0, 1, 0), stroke=(0, 0, 0), width=3)
        ed.text_colour(objs[0], (1, 0, 0), po.fill_colours(ops)[objs[0].end])
        ed.to_front(objs[2], front=False)

    data = edited(pdf, ops, change)
    page = pymupdf.open("pdf", data)[0]
    drawing = page.get_drawings()[0]
    assert drawing["fill"] == (0.0, 1.0, 0.0) and drawing["color"] == (0.0, 0.0, 0.0) and drawing["width"] == 3
    colours = {"".join(chr(c[0]) for c in s["chars"]): s["color"] for s in page.get_texttrace()}
    assert colours == {"Hello": (1.0, 0.0, 0.0), "World": (0.0, 0.0, 0.0)}  # (the next text as it was)
    kinds = [o.kind for o in found(data)[3]]
    assert kinds[0] == "image" and near(found(data)[3][0].rect, objs[2].rect)  # (drawn first, in its place)
    # (el texto también va al frente, con su fuente y su color)
    data_f = edited(pikepdf.open(sample(tmp_path / "f.pdf")), ops, lambda ed: ed.to_front(objs[0]))
    last = found(data_f)[3][-1]
    assert last.text == "Hello" and near(last.rect, objs[0].rect)
    assert "Hello" in pymupdf.open("pdf", data_f)[0].get_text()
    rows = dict(po.describe(objs[2]))
    assert rows["Pixels"] == "10 × 10" and "dpi" in rows["Resolution"]


def written(content: bytes, rect=(0, 0, 400, 300), image=True, gs=False) -> bytes:
    """A page whose content stream is CONTENT, with an image /Im (red, 10 × 10) and a font /F1 (Helvetica)."""
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=rect[2:])
    res = pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=pikepdf.Dictionary(
        Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1, BaseFont=pikepdf.Name.Helvetica)))
    if image:
        res.XObject = pikepdf.Dictionary(Im=pdf.make_stream(b"\xff\x00\x00" * 100, Type=pikepdf.Name.XObject,
                                                            Subtype=pikepdf.Name.Image, Width=10, Height=10,
                                                            ColorSpace=pikepdf.Name.DeviceRGB, BitsPerComponent=8))
    if gs:
        res.ExtGState = pikepdf.Dictionary(G1=pikepdf.Dictionary(Type=pikepdf.Name.ExtGState, ca=0.5))
    page.obj.Resources = res
    page.obj.Contents = pdf.make_stream(content)
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()


def ink(data: bytes, rect) -> int:
    """How many dark or coloured pixels the page of DATA has in RECT (at 72 dpi)."""
    pix = pymupdf.open("pdf", data)[0].get_pixmap(clip=pymupdf.Rect(rect), alpha=False)
    s = pix.samples
    return sum(1 for i in range(0, len(s), 3) if s[i] + s[i + 1] + s[i + 2] < 600)


def moved(data: bytes, index: int, dx: float, dy: float) -> bytes:
    """Object INDEX of DATA moved as the window moves it (free of the clips it shares, if it leaves them)."""
    pdf, doc, ops, objs = found(data)
    o = objs[index]
    user = po.user_change(doc[0], po.translation(dx, dy))
    target = (o.rect[0] + dx, o.rect[1] + dy, o.rect[2] + dx, o.rect[3] + dy)
    return edited(pdf, ops, lambda ed: ed.to_front(o, True, user) if po.outside(o, target)
                  else ed.transform(o, user))


def test_a_picture_moves_with_its_own_clip():
    """A picture clipped to its frame (as Google Docs, Chrome and macOS write them) takes its clip with it: it
    used to stay behind, and the picture vanished."""
    data = written(b"q 100 100 50 50 re W n q 50 0 0 50 100 100 cm /Im Do Q Q")
    objs = found(data)[3]
    assert objs[0].kind == "image" and objs[0].scope is not None and objs[0].clip_box is None
    after = moved(data, 0, 120, 40)
    assert ink(after, (222, 192, 268, 238)) > 1500 and ink(after, (100, 150, 150, 200)) == 0
    # (moverla otra vez cambia el mismo cm: no anida más q … Q)
    again = moved(after, 0, 10, 0)
    assert len(found(again)[2]) == len(found(after)[2])
    assert ink(again, (232, 192, 278, 238)) > 1500


def test_out_of_a_shared_clip():
    """A clip shared with other things (a column, the margins) stays; an object taken out of it is drawn again at
    the front, free of it, and so still seen."""
    data = written(b"q 50 50 200 200 re W n /F1 20 Tf BT 60 200 Td (Inside) Tj ET 0 0 1 rg 60 60 40 40 re f Q")
    objs = found(data)[3]
    square = objs[1]
    assert square.kind == "path" and square.clip_box is not None
    assert not po.outside(square, square.rect) and po.outside(square, (300, 60, 340, 100))
    after = moved(data, 1, 250, 0)  # (a la derecha, fuera del recorte)
    assert ink(after, (312, 202, 348, 238)) > 1200  # (fully seen at its new place, out of the clip)
    assert ink(after, (60, 200, 100, 240)) == 0
    assert [o.kind for o in found(after)[3]] == ["text", "path"]


def test_the_state_a_text_block_leaves():
    """Text moved inside q … Q: what its block set (the font, the colour) is set again after it, for the text that
    follows and relies on it."""
    data = written(b"BT /F1 20 Tf 1 0 0 rg 50 200 Td (First) Tj ET BT 50 100 Td (Second) Tj ET", image=False)
    after = moved(data, 0, 30, 0)
    spans = {"".join(chr(c[0]) for c in s["chars"]): s for s in pymupdf.open("pdf", after)[0].get_texttrace()}
    assert spans["Second"]["size"] == 20 and spans["Second"]["color"] == (1.0, 0.0, 0.0)
    first = found(after)[3][0]
    assert first.text == "First" and near(first.rect[:1], (found(data)[3][0].rect[0] + 30,))


def test_to_the_front_with_its_clip_and_transparency():
    """Brought to the front, a picture keeps its clip and its transparency (it was drawn again without them)."""
    data = written(b"q /G1 gs q 100 100 20 50 re W n q 50 0 0 50 100 100 cm /Im Do Q Q Q 0 g 0 0 400 300 re f",
                   gs=True)
    pdf, _, ops, objs = found(data)
    picture = objs[0]
    after = edited(pdf, ops, lambda ed: ed.to_front(picture))
    pix = pymupdf.open("pdf", after)[0].get_pixmap(clip=pymupdf.Rect(105, 160, 115, 170), alpha=False)
    r, g, b = pix.pixel(5, 5)
    assert 100 < r < 160 and g < 30  # (red at half over black: its transparency)
    assert ink(after, (125, 150, 150, 200)) > 300  # (and beside it, the black page: its clip kept)
    pix2 = pymupdf.open("pdf", after)[0].get_pixmap(clip=pymupdf.Rect(130, 160, 140, 170), alpha=False)
    assert pix2.pixel(5, 5) == (0, 0, 0)


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    yield w
    w.maybe_discard = lambda: True
    w.drop_work()
    w.close()
    w.deleteLater()


class Press:
    def __init__(self, mods=Qt.KeyboardModifier.NoModifier):
        self._mods = mods

    def modifiers(self):
        return self._mods


def test_in_the_window(window, tmp_path, monkeypatch):
    assert window.open_path(sample(tmp_path / "a.pdf"))
    window.set_mode("annotate")
    window.set_tool("objects")
    assert window.canvas.mode == "objects"
    tool = window.canvas.objects_tool
    page = window.canvas.pages[0]
    # Un clic elige el dibujo; arrastrarlo lo mueve (un paso del historial), y sigue elegido
    tool.press(Press(), page, QPointF(150, 120))
    assert [o.kind for o in tool.chosen] == ["path"]
    tool.move(QPointF(160, 140))
    tool.release(QPointF(160, 140), True)
    assert near(tool.chosen[0].rect, (110, 120, 210, 170))
    window.undo()
    assert near(window.objects_for(0)[1].rect, (100, 100, 200, 150))
    # Un marco elige los que quedan dentro; Ctrl+clic añade
    page = window.canvas.pages[0]
    tool.press(Press(), page, QPointF(30, 30))
    tool.release(QPointF(220, 200), True)
    assert [o.kind for o in tool.chosen] == ["text", "path"]
    tool.press(Press(Qt.KeyboardModifier.ControlModifier), page, QPointF(300, 80))
    assert [o.kind for o in tool.chosen] == ["text", "path", "image"]
    # Escalar la imagen por su esquina
    tool.choose(0, [window.objects_for(0)[2]])
    x0, y0, x1, y1 = tool.chosen[0].rect
    tool.press(Press(), page, QPointF(x1, y1))
    tool.release(QPointF(x0 + 2 * (x1 - x0), y0 + 2 * (y1 - y0)), True)
    assert near(tool.chosen[0].rect, (x0, y0, x0 + 2 * (x1 - x0), y0 + 2 * (y1 - y0)))
    # El menú: todo lo que ofrece, y algunas acciones
    menus = []
    monkeypatch.setattr(window, "show_menu", lambda menu, where: menus.append([a.text() for a in menu.actions()]))
    objs = window.objects_for(0)
    window.object_menu(0, [objs[2]], None, (300, 80))
    assert {"Copy the picture", "Copy as a picture", "Save the picture as it is kept…", "Replace the picture…",
            "Delete", "Move by…", "Resize…", "Bring to front", "Send to back", "Mark for redaction",
            "Properties…", "Select all on this page"} <= set(menus[-1])
    window.object_menu(0, [objs[1]], None, (150, 120))
    assert {"Fill colour…", "Line colour…", "Line width…"} <= set(menus[-1])
    window.object_menu(0, [objs[0]], None, (60, 50))
    assert {"Copy the text", "Text colour…"} <= set(menus[-1]) and "Resize…" in menus[-1]
    assert window.move_objects_dialog(0, [objs[3]], (10, 0))
    moved = window.objects_for(0)[3]
    assert near(moved.rect, (objs[3].rect[0] + 10 * 72 / 25.4, objs[3].rect[1], objs[3].rect[2] + 10 * 72 / 25.4,
                             objs[3].rect[3]))
    assert window.colour_objects(0, [window.objects_for(0)[1]], "fill", (0, 1, 0))
    assert window.objects_deleted(0, [window.objects_for(0)[0]])
    assert "Hello" not in window.doc[0].get_text()
    dialog = window.object_properties(window.objects_for(0)[0])
    dialog.close()
    # Supr y las flechas
    tool.choose(0, [window.objects_for(0)[-1]])
    from PySide6.QtGui import QKeyEvent

    before = tool.chosen[0].rect
    assert tool.key(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier))
    assert near(tool.chosen[0].rect, (before[0] + 10, before[1], before[2] + 10, before[3]))
    count = len(window.objects_for(0))
    assert tool.key(QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier))
    assert len(window.objects_for(0)) == count - 1
    window.set_tool("select")
    assert tool.chosen == []
