"""El índice de un documento, leído cuando se pide (core/lazyoutline.py): abrir no lo lee, y get_toc da lo
mismo que antes, también después de cambiarlo."""

from __future__ import annotations

import pymupdf

from py_pdftools.core import lazyoutline


def make(path, toc):
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.set_toc(toc)
    doc.save(path)
    doc.close()


def test_read_when_asked_for(tmp_path, monkeypatch):
    assert lazyoutline.install()
    path = tmp_path / "book.pdf"
    toc = [[1, "One", 1], [2, "One, a", 2], [1, "Two", 3]]
    make(path, toc)
    read = []
    real = lazyoutline.pymupdf.mupdf.fz_load_outline
    monkeypatch.setattr(lazyoutline.pymupdf.mupdf, "fz_load_outline", lambda d: read.append(1) or real(d))
    doc = pymupdf.open(path)
    assert read == []  # (opened: nothing read)
    assert doc.get_toc() == toc and read == [1]
    # (get_toc opens it anew, init_doc, each time: one reading each, not two as before)
    assert doc.get_toc() == toc and read == [1, 1]
    # Changed, the outline is the new one
    doc.set_toc([[1, "Only", 4]])
    assert doc.get_toc() == [[1, "Only", 4]]
    doc.close()
    assert doc.outline is None


def test_a_document_without_outline(tmp_path):
    path = tmp_path / "plain.pdf"
    make(path, [])
    doc = pymupdf.open(path)
    assert doc.get_toc() == []  # (an Outline with nothing in it, as PyMuPDF gives it)
    doc.close()
