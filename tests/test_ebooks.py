"""Libros electrónicos abiertos como PDF (core/ebooks.py): un EPUB compuesto en páginas de libro con sus
marcadores y su título, un CBZ de imágenes, un DjVu sin ddjvu, y la ventana que pregunta dónde guardar el PDF."""

from __future__ import annotations

import zipfile

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import ebooks


def epub(path):
    z = zipfile.ZipFile(path, "w")
    z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
    z.writestr("META-INF/container.xml", '<?xml version="1.0"?><container version="1.0" '
               'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="c.opf" '
               'media-type="application/oebps-package+xml"/></rootfiles></container>')
    z.writestr("c.opf", '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0" '
               'unique-identifier="i"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Gallia'
               '</dc:title><dc:identifier id="i">x</dc:identifier></metadata><manifest><item id="a" '
               'href="a.xhtml" media-type="application/xhtml+xml"/><item id="n" href="t.ncx" '
               'media-type="application/x-dtbncx+xml"/></manifest><spine toc="n"><itemref idref="a"/></spine>'
               '</package>')
    z.writestr("t.ncx", '<?xml version="1.0"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" '
               'version="2005-1"><head/><docTitle><text>G</text></docTitle><navMap><navPoint id="p" '
               'playOrder="1"><navLabel><text>Liber I</text></navLabel><content src="a.xhtml"/></navPoint>'
               '</navMap></ncx>')
    z.writestr("a.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><body><h1>Liber I</h1>'
               + "<p>Gallia est omnis divisa in partes tres.</p>" * 300 + "</body></html>")
    z.close()
    return path


def cbz(path):
    with zipfile.ZipFile(path, "w") as z:
        for i in range(3):
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 90), 0)
            pix.set_rect(pix.irect, (40 * i, 100, 200))
            z.writestr(f"{i:02}.png", pix.tobytes("png"))
    return path


def test_an_epub(tmp_path):
    count = ebooks.to_pdf(epub(tmp_path / "g.epub"), tmp_path / "g.pdf")
    d = pymupdf.open(tmp_path / "g.pdf")
    assert count == d.page_count > 1 and (round(d[0].rect.width), round(d[0].rect.height)) == (420, 595)
    assert d.get_toc() == [[1, "Liber I", 1]] and d.metadata["title"] == "Gallia"
    assert "Gallia est omnis" in d[0].get_text()


def test_a_cbz_and_a_djvu_without_ddjvu(tmp_path, monkeypatch):
    assert ebooks.to_pdf(cbz(tmp_path / "c.cbz"), tmp_path / "c.pdf") == 3
    (tmp_path / "d.djvu").write_bytes(b"AT&TFORM")
    monkeypatch.setattr("shutil.which", lambda name: None)  # (no ddjvu: core/programs looks in the PATH)
    with pytest.raises(ebooks.EbookError, match="ddjvu"):
        ebooks.to_pdf(tmp_path / "d.djvu", tmp_path / "d.pdf")
    with pytest.raises(ebooks.EbookError):
        ebooks.to_pdf(tmp_path / "x.txt", tmp_path / "x.pdf")
    assert ebooks.convertible(tmp_path / "A.EPUB") and not ebooks.convertible(tmp_path / "a.pdf")


def test_in_the_window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    source = epub(tmp_path / "g.epub")
    (tmp_path / "g.pdf").write_bytes(b"")  # (a PDF of that name is there already)
    w = MainWindow()
    w.ask_recover = lambda when: False
    asked = []

    def ask(src):
        asked.append(src)
        return tmp_path / "g (EPUB).pdf"

    w.ask_ebook_target = ask
    try:
        assert w.open_path(source)
        assert w.path == tmp_path / "g (EPUB).pdf" and w.count > 1 and asked == [source]
        # Con un documento abierto, el PDF del libro va a una pestaña nueva, y el de aquí queda
        from py_pdftools.gui.window import _WINDOWS

        w.ask_ebook_target = lambda src: tmp_path / "second.pdf"
        assert w.open_path(epub(tmp_path / "h.epub"))
        assert w.path == tmp_path / "g (EPUB).pdf"
        other = next(x for x in _WINDOWS if x.path == tmp_path / "second.pdf")
        other.annotations = other.saved = []
        other.close()
        w.ask_ebook_target = lambda src: None  # (cancelled: nothing opens)
        assert not w.open_path(cbz(tmp_path / "c.cbz"))
    finally:
        w.annotations = w.saved = []
        w.close()
