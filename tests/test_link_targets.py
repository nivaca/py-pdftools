"""Los enlaces de un documento leídos con las funciones de MuPDF (annots._Targets.link): el mismo rectángulo y el
mismo destino que por xref_get_key, el camino de antes, que sigue para lo que esas funciones no lean."""

from __future__ import annotations

import dataclasses

import pymupdf

from py_pdftools.annotate import annots


def linked(path):
    """Three pages: links to a page, to a web address, and to a named destination (as LaTeX's hyperref makes)."""
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    page = doc[0]
    page.insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(10, 10, 60, 30), "page": 2,
                      "to": pymupdf.Point(0, 0)})
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(10, 40, 60, 60), "uri": "https://example.org/a"})
    doc.save(path)
    doc.close()
    # Un destino con nombre, a mano: /Names /Dests y un enlace con /Dest (sección.1)
    doc = pymupdf.open(path)
    target = doc.page_xref(1)
    names = doc.get_new_xref()
    doc.update_object(names, f"<< /Names [(section.1) [{target} 0 R /XYZ 0 792 0]] >>")
    catalog = doc.pdf_catalog()
    doc.xref_set_key(catalog, "Names", f"<< /Dests {names} 0 R >>")
    link = doc.get_new_xref()
    doc.update_object(link, "<< /Type /Annot /Subtype /Link /Rect [10 70 60 90] /Border [0 0 0] /Dest (section.1) >>")
    page = doc[0]
    annots_key = doc.xref_get_key(page.xref, "Annots")
    items = annots_key[1].strip("[]") if annots_key[0] == "array" else ""
    doc.xref_set_key(page.xref, "Annots", f"[{items} {link} 0 R]")
    doc.saveIncr()
    return path


def test_the_same_as_before(tmp_path):
    doc = pymupdf.open(linked(tmp_path / "links.pdf"))
    targets = annots._Targets(doc)
    found = []
    for xref, kind, _ in doc[0].annot_xrefs():
        if kind != pymupdf.PDF_ANNOT_LINK:
            continue
        rect, goes = targets.link(xref)
        before = tuple(float(v) for v in doc.xref_get_key(xref, "Rect")[1].strip("[]").split())
        assert all(abs(a - b) < 1e-3 for a, b in zip(rect, before))
        assert goes == targets.of(xref)
        found.append(goes)
    assert sorted(found) == sorted(["Page 3", "https://example.org/a", "Page 2"])


def test_the_slower_way_when_mupdf_cannot(tmp_path, monkeypatch):
    """If MuPDF's calls fail (another PyMuPDF), the links are read as before, with the same result."""
    path = linked(tmp_path / "links.pdf")
    fast = [dataclasses.astuple(a) for a in annots.read(pymupdf.open(path))]

    def fails(self, xref):
        raise AttributeError("no such function")

    monkeypatch.setattr(annots._Targets, "link", fails)
    assert [dataclasses.astuple(a) for a in annots.read(pymupdf.open(path))] == fast
    assert len(fast) == 3
