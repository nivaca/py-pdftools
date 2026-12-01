"""Una copia en colores de lectura, en el archivo mismo (pages/reading_copy.py): el papel y el texto en los colores
elegidos, el texto todavía texto, las imágenes como estaban si se pide, la protección conservada."""

from __future__ import annotations

import pikepdf
import pymupdf
import pytest

from py_pdftools.pages import reading_copy as R


@pytest.fixture
def source(tmp_path):
    d = pymupdf.open()
    p = d.new_page(width=300, height=200)
    p.insert_text((20, 50), "HELLO", fontsize=40)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10), False)
    pix.clear_with(255)
    p.insert_image(pymupdf.Rect(20, 100, 120, 180), pixmap=pix)  # (a white picture)
    turned = d.new_page(width=300, height=200)
    turned.insert_text((20, 50), "TURNED", fontsize=30)
    turned.set_rotation(90)
    d.save(tmp_path / "s.pdf")
    return tmp_path / "s.pdf"


def ink_spot(path, n=0):
    """A pixel inside a letter (the darkest of the page as it was)."""
    pix = pymupdf.open(path)[n].get_pixmap()
    return min(((x, y) for x in range(0, pix.width, 2) for y in range(0, pix.height // 3, 2)),
               key=lambda q: sum(pix.pixel(*q)))


def test_yellow_on_black_pictures_kept(source, tmp_path):
    out = tmp_path / "out.pdf"
    assert R.write(source, out, 0xFFFF00, 0x000000, spare_pictures=True) == 2
    page = pymupdf.open(out)[0]
    pix = page.get_pixmap()
    assert pix.pixel(280, 20) == (0, 0, 0)  # (the paper, black)
    assert pix.pixel(*ink_spot(source)) == (255, 255, 0)  # (the letters, yellow)
    assert pix.pixel(60, 140) == (255, 255, 255)  # (the picture, as it was)
    assert page.get_text().strip() == "HELLO"  # (the text, still text)
    # A page turned: the whole of it, as shown
    turned = pymupdf.open(out)[1].get_pixmap()
    assert turned.pixel(5, 5) == (0, 0, 0) and turned.pixel(turned.width - 5, turned.height - 5) == (0, 0, 0)


def test_light_on_dark_grey_pictures_too(source, tmp_path):
    out = tmp_path / "out.pdf"
    R.write(source, out, 0xDDDDDD, 0x2B2B2B)
    pix = pymupdf.open(out)[0].get_pixmap()
    paper, letter, picture = pix.pixel(280, 20), pix.pixel(*ink_spot(source)), pix.pixel(60, 140)
    assert all(abs(v - 0x2B) <= 2 for v in paper) and all(v >= 0xDD for v in letter)
    assert picture == paper  # (the picture changed with the page)


def test_protection_kept_and_errors(source, tmp_path):
    locked = tmp_path / "locked.pdf"
    with pikepdf.open(source) as pdf:
        pdf.save(locked, encryption=pikepdf.Encryption(user="u", owner="o"))
    with pytest.raises(R.ReadingCopyError):
        R.write(locked, tmp_path / "x.pdf", 0xFFFFFF, 0)
    out = tmp_path / "out.pdf"
    R.write(locked, out, 0xFFFFFF, 0, password="u")
    assert pymupdf.open(out).needs_pass
    with pytest.raises(R.ReadingCopyError):
        R.write(tmp_path / "missing.pdf", out, 0xFFFFFF, 0)


def test_from_the_window(source, tmp_path, monkeypatch):
    """File > Save a copy > In reading colours: the colours asked for, the copy made, the document unchanged."""
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(source)
        out = tmp_path / "copy.pdf"
        w.ask_reading_copy = lambda: (0xFFFFFF, 0x000000, False)
        w.ask_new_pdf = lambda title, name: out
        assert w.save_reading_copy_dialog()
        assert pymupdf.open(out)[0].get_pixmap().pixel(280, 20) == (0, 0, 0)
        assert pymupdf.open(source)[0].get_pixmap().pixel(280, 20) == (255, 255, 255)
        w.ask_reading_copy = lambda: None  # (cancelled: nothing made)
        assert not w.save_reading_copy_dialog()
    finally:
        w.close()
