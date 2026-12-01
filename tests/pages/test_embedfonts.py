"""Una copia con todas sus fuentes incrustadas, por Ghostscript (pages/embedfonts.py): las que solo se nombraban,
incrustadas; el texto, las páginas, los marcadores, las etiquetas y los datos, como estaban; la contraseña, la
misma. Sin Ghostscript, se dice."""

from __future__ import annotations

import shutil

import pymupdf
import pytest

from py_pdftools.pages import embedfonts as E

needs_gs = pytest.mark.skipif(shutil.which("gs") is None, reason="Ghostscript is not installed")


@pytest.fixture
def named(tmp_path):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 72), "Helvetica, only named", fontname="helv", fontsize=14)
    p.insert_text((72, 100), "Times too", fontname="tiro", fontsize=14)
    p.add_text_annot((300, 300), "a note")
    d.new_page().insert_text((72, 72), "second page", fontname="helv")
    d.set_toc([[1, "Chapter", 1], [1, "Two", 2]])
    d.set_page_labels([{"startpage": 0, "prefix": "A-", "style": "D", "firstpagenum": 1}])
    d.set_metadata({"title": "Fonts", "author": "Someone"})
    d.save(tmp_path / "named.pdf")
    return tmp_path / "named.pdf"


def test_what_is_missing(named, tmp_path):
    assert E.missing(pymupdf.open(named)) == ["Helvetica", "Times-Roman"]


@needs_gs
def test_embedded_and_the_rest_kept(named, tmp_path):
    out = tmp_path / "out.pdf"
    done, still = E.embed(named, out)
    assert done == ["Helvetica", "Times-Roman"] and still == []
    o = pymupdf.open(out)
    assert E.missing(o) == [] and o.page_count == 2
    assert o.get_toc() == [[1, "Chapter", 1], [1, "Two", 2]] and o[0].get_label() == "A-1"
    assert o.metadata["title"] == "Fonts" and o.metadata["author"] == "Someone"
    assert "only named" in o[0].get_text() and len(list(o[0].annots())) == 1
    with pytest.raises(E.EmbedError):  # (nothing left to embed)
        E.embed(out, tmp_path / "again.pdf")


@needs_gs
def test_a_protected_one(named, tmp_path):
    locked = tmp_path / "locked.pdf"
    pymupdf.open(named).save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    with pytest.raises(E.EmbedError):
        E.embed(locked, tmp_path / "x.pdf")
    out = tmp_path / "out.pdf"
    E.embed(locked, out, "pw")
    o = pymupdf.open(out)
    assert o.needs_pass and o.authenticate("pw") and E.missing(o) == []


def test_without_ghostscript(named, tmp_path, monkeypatch):
    from py_pdftools.core import pdf2iso

    def none():
        raise pdf2iso.ConversionError("Ghostscript not found")

    monkeypatch.setattr(pdf2iso, "find_ghostscript", none)
    with pytest.raises(E.EmbedError, match="Ghostscript"):
        E.embed(named, tmp_path / "out.pdf")
