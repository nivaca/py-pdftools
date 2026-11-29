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
    # Escalada al doble la imagen, desde su esquina; el texto no se escala
    pdf2 = pikepdf.open(io.BytesIO(data))
    img = after[2]
    x0, y0, x1, y1 = img.rect
    shown = (2, 0, 0, 2, x0 - 2 * x0, y0 - 2 * y0)
    data2 = edited(pdf2, ops2, lambda ed: ed.transform(img, po.user_change(pymupdf.open("pdf", data)[0], shown)))
    assert near(found(data2)[3][2].rect, (x0, y0, x0 + 2 * (x1 - x0), y0 + 2 * (y1 - y0)))
    with pytest.raises(po.ObjectError):
        po.Editor(ops2).transform(after[0], po.user_change(doc[0], (2, 0, 0, 2, 0, 0)))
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
    with pytest.raises(po.ObjectError):
        po.Editor(ops).to_front(objs[0])
    rows = dict(po.describe(objs[2]))
    assert rows["Pixels"] == "10 × 10" and "dpi" in rows["Resolution"]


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
