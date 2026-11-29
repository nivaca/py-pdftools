"""El texto hecho contornos (pages/outlines.py, Archivo > Guardar una copia > Con el texto como contornos): la
página se ve igual, sin fuentes ni texto; las imágenes y la protección se conservan."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.pages import outlines as O


@pytest.fixture
def doc(tmp_path):
    d = pymupdf.open()
    for _ in range(2):
        p = d.new_page()
        p.insert_text((72, 100), "Gallia est omnis divisa", fontsize=24)
        p.insert_image((300, 300, 400, 400), pixmap=pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10), 0))
    d.save(tmp_path / "t.pdf")
    return tmp_path / "t.pdf"


def ink(page) -> int:
    pm = page.get_pixmap(clip=pymupdf.Rect(60, 70, 400, 110))
    return sum(1 for i in range(0, len(pm.samples), 3) if pm.samples[i] < 128)


def test_outlines(doc, tmp_path):
    out = tmp_path / "o.pdf"
    before = ink(pymupdf.open(doc)[0])
    assert O.outline_text(doc, out) == 2
    # (cerrado antes de escribirlo otra vez: Windows no deja reemplazar un archivo abierto)
    with pymupdf.open(out) as d:
        assert d[0].get_text().strip() == "" and d[0].get_fonts() == [] and len(d[0].get_images()) == 1
        assert abs(ink(d[0]) - before) < before * 0.1  # (it looks the same)
    assert O.outline_text(doc, out, pages=[1]) == 1
    with pymupdf.open(out) as d:
        assert "Gallia" in d[0].get_text() and d[1].get_text().strip() == ""


def test_protected(doc, tmp_path):
    from py_pdftools.core import protection

    protection.protect(doc, tmp_path / "p.pdf", open_password="pw")
    O.outline_text(tmp_path / "p.pdf", tmp_path / "q.pdf", "pw")
    assert protection.read(tmp_path / "q.pdf", "pw").encrypted
    with pytest.raises(O.OutlinesError):
        O.outline_text(tmp_path / "p.pdf", tmp_path / "x.pdf", "wrong")


def test_in_the_window(doc, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(doc)
        w.ask_new_pdf = lambda title, name: tmp_path / name
        assert w.a_outlines in w.m_save_copy.actions()
        assert w.save_outlined_dialog()
        assert pymupdf.open(tmp_path / "t-outlines.pdf")[0].get_text().strip() == ""
    finally:
        w.annotations = w.saved = []
        w.close()
