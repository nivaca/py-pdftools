"""Form fields locked (read-only) or unlocked, and the digital signatures taken out (forms/data.py; py-pdftools form
lock, unlock, unsign; File > Save a copy)."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.forms import data


def form(path):
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("name", "date")):
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.field_value = name, pymupdf.PDF_WIDGET_TYPE_TEXT, "x"
        w.rect = pymupdf.Rect(100, 100 + 40 * i, 300, 120 + 40 * i)
        page.add_widget(w)
    sig = pymupdf.Widget()
    sig.field_name, sig.field_type = "signature", pymupdf.PDF_WIDGET_TYPE_SIGNATURE
    sig.rect = pymupdf.Rect(100, 300, 300, 350)
    page.add_widget(sig)
    doc.save(path)
    return path


def flags(path):
    return {w.field_name: w.field_flags & 1 for w in pymupdf.open(path)[0].widgets()
            if w.field_type != pymupdf.PDF_WIDGET_TYPE_SIGNATURE}


def test_lock_and_unlock(tmp_path):
    from py_pdftools.cli import main

    source, locked, back = form(tmp_path / "f.pdf"), tmp_path / "l.pdf", tmp_path / "u.pdf"
    assert main(["form", "lock", str(source), "-o", str(locked)]) == 0
    assert flags(locked) == {"name": 1, "date": 1}
    assert main(["form", "unlock", str(locked), "-o", str(back), "--fields", "date"]) == 0
    assert flags(back) == {"name": 1, "date": 0}
    assert {w.field_name: w.field_value for w in pymupdf.open(back)[0].widgets()}["name"] == "x"  # (kept)


def test_signatures_taken_out(tmp_path):
    source = form(tmp_path / "f.pdf")
    doc = pymupdf.open(source)
    sig = next(w for w in doc[0].widgets() if w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE)
    value = doc.get_new_xref()
    doc.update_object(value, "<</Type/Sig/Filter/Sample/Contents<00>>>")
    doc.xref_set_key(sig.xref, "V", f"{value} 0 R")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm/SigFlags", "3")
    doc.save(tmp_path / "signed.pdf")
    assert data.unsign_file(tmp_path / "signed.pdf", tmp_path / "out.pdf") == 1
    out = pymupdf.open(tmp_path / "out.pdf")
    sig = next(w for w in out[0].widgets() if w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE)
    assert out.xref_get_key(sig.xref, "V")[0] == "null"  # (the field stays, empty: it can be signed again)
