"""Una copia para una pantalla pequeña (pages/reflow.py): el texto compuesto de nuevo al ancho de la pantalla, en
el orden de sus columnas, sin encabezados ni números de página repetidos, los párrafos partidos por una página
unidos; un escaneo sin texto pide OCR o k2pdfopt."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.pages import reflow as R


@pytest.fixture
def book(tmp_path):
    d = pymupdf.open()
    for n in range(4):
        p = d.new_page(width=595, height=842)
        p.insert_text((250, 40), "A RUNNING HEAD", fontsize=9)
        p.insert_text((290, 820), str(n + 1), fontsize=9)
        if n == 0:
            p.insert_text((72, 120), "The Title", fontsize=22)
        p.insert_textbox(pymupdf.Rect(72, 150, 290, 780),
                         " ".join(f"left{n} word{i}" for i in range(120)) + (" and goes" if n == 1 else "."),
                         fontsize=10)
        p.insert_textbox(pymupdf.Rect(310, 150, 525, 780), " ".join(f"right{n} word{i}" for i in range(120)),
                         fontsize=10)
    d.new_page()  # (a page with nothing)
    d.save(tmp_path / "book.pdf")
    return tmp_path / "book.pdf"


def test_reflowed(book, tmp_path):
    out = tmp_path / "out.pdf"
    count = R.reflow(book, out, "phone", 10)
    doc = pymupdf.open(out)
    assert count == doc.page_count > 4
    w, h = (v * R.MM for v in R.SIZES["phone"][1])
    assert abs(doc[0].rect.width - w) < 1 and abs(doc[0].rect.height - h) < 1
    text = " ".join(" ".join(p.get_text().split()) for p in doc)
    assert "A RUNNING HEAD" not in text  # (the running head, gone)
    assert "The Title" in text
    # Columns in order: all the left column of a page before its right column
    assert text.index("left0 word119") < text.index("right0 word0") < text.index("left1 word0")


def test_a_scan_without_text(tmp_path, monkeypatch):
    d = pymupdf.open()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False)
    pix.clear_with(200)
    for _ in range(2):
        d.new_page().insert_image(pymupdf.Rect(50, 50, 500, 700), pixmap=pix)
    d.save(tmp_path / "scan.pdf")
    from py_pdftools.core import programs

    monkeypatch.setattr(programs, "find", lambda name: None)
    with pytest.raises(R.ReflowError, match="OCR"):
        R.reflow(tmp_path / "scan.pdf", tmp_path / "x.pdf")
    with pytest.raises(R.ReflowError):
        R.reflow(tmp_path / "scan.pdf", tmp_path / "x.pdf", "watch")
