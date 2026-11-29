"""Una copia en gris, RGB o CMYK (pages/recolor.py, Archivo > Guardar una copia > En gris o CMYK): las páginas,
sus imágenes y las anotaciones; un relleno blanco dado con sc sin cs sigue blanco."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.pages import recolor as R


@pytest.fixture
def doc(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.draw_rect((0, 0, 595, 842), fill=(0, 0, 0))
    p.draw_rect((50, 50, 200, 200), fill=(1, 0, 0))
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), 0)
    pix.set_rect(pix.irect, (0, 0, 255))
    p.insert_image((300, 300, 400, 400), pixmap=pix)
    # Blanco con sc sin cs antes: el espacio de partida, DeviceGray (lo que el filtro de MuPDF perdía)
    x = d.get_new_xref()
    d.update_object(x, "<<>>")
    d.update_stream(x, b"1 sc 100 500 100 100 re f")
    d.xref_set_key(p.xref, "Contents", "[" + " ".join(f"{c} 0 R" for c in [*p.get_contents(), x]) + "]")
    a = p.add_highlight_annot((72, 700, 200, 720))
    a.set_colors(stroke=(0, 1, 0))
    a.update()
    d.save(tmp_path / "c.pdf")
    return tmp_path / "c.pdf"


def grey(pixel) -> bool:
    return max(pixel) - min(pixel) <= 2


def test_grey(doc, tmp_path):
    out = tmp_path / "g.pdf"
    R.recolor(doc, out, 1)
    pm = pymupdf.open(out)[0].get_pixmap()
    for x, y in ((100, 100), (350, 500), (150, 290), (100, 132)):
        assert grey(pm.pixel(x, y)), (x, y, pm.pixel(x, y))
    assert pm.pixel(150, 290) == (255, 255, 255)  # (the white fill stays white)
    assert pm.pixel(100, 100) != (0, 0, 0)  # (the red, a grey)
    d = pymupdf.open(out)
    assert d.xref_get_key(d[0].annot_xrefs()[0][0], "C")[1].strip("[] ").count(" ") == 0  # (one number)


def test_cmyk_and_back(doc, tmp_path):
    R.recolor(doc, tmp_path / "k.pdf", 4)
    d = pymupdf.open(tmp_path / "k.pdf")
    assert b" k" in d[0].read_contents() or b" K" in d[0].read_contents()
    assert len(d.xref_get_key(d[0].annot_xrefs()[0][0], "C")[1].strip("[] ").split()) == 4
    assert R.convert([1, 0, 0], 4) == (0.0, 1.0, 1.0, 0.0) and R.convert([0, 0, 0], 4) == (0.0, 0.0, 0.0, 1.0)
    assert R.convert([0, 1, 1, 0], 3) == (1.0, 0.0, 0.0) and R.convert([0.5], 3) == (0.5, 0.5, 0.5)
    with pytest.raises(R.RecolorError):
        R.recolor(doc, tmp_path / "x.pdf", 2)
    with pytest.raises(R.RecolorError):
        R.recolor(tmp_path / "none.pdf", tmp_path / "x.pdf", 1)


def test_protected(doc, tmp_path):
    from py_pdftools.core import protection

    protection.protect(doc, tmp_path / "p.pdf", open_password="pw")
    R.recolor(tmp_path / "p.pdf", tmp_path / "pg.pdf", 1, "pw")
    assert protection.read(tmp_path / "pg.pdf", "pw").encrypted
    with pytest.raises(R.RecolorError):
        R.recolor(tmp_path / "p.pdf", tmp_path / "x.pdf", 1, "wrong")


def test_in_the_window(doc, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(doc)
        w.ask_colours = lambda: 1
        w.ask_new_pdf = lambda title, name: tmp_path / name
        assert w.a_recolor in w.m_save_copy.actions()
        assert w.save_recolored_dialog()
        assert (tmp_path / "c-grey.pdf").exists()
    finally:
        w.annotations = w.saved = []
        w.close()
