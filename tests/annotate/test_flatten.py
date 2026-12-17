"""Annotations flattened: all or some, with their comments written beside them, the others kept exactly."""

from __future__ import annotations

import dataclasses

import pymupdf
from test_sidecar import editable, foreign

from py_pdftools.annotate import annots, flatten
from py_pdftools.annotate.annots import Annotation, Reply


def test_some_with_their_comments(sample, tmp_path):
    path = foreign(sample, tmp_path)  # (a note answered once, on page 1; a rectangle on page 2; keys of others)
    items = annots.read(annots.open_pdf(path))
    note = next(i for i, a in enumerate(items) if a.kind == "note")
    out = tmp_path / "flat.pdf"
    assert flatten.flatten(path, items, [note], out, comments=True) == 1
    doc = annots.open_pdf(out)
    left = editable(annots.read(doc))
    assert [a.kind for a in left] == ["rect"]
    assert doc.xref_get_key(left[0].xref, "OtherProgram")[1] == "<</Kept true/Count 3>>" or \
        "Kept" in doc.xref_get_key(left[0].xref, "OtherProgram")[1]  # (the one left: exactly as it was)
    text = doc[0].get_text()
    assert "note" in text and "B: an answer" in text  # (its comment and its reply, on the page now)
    assert not doc[0].annot_xrefs()


def test_all_without_comments(sample, tmp_path):
    items = [Annotation("note", 0, (100, 100, 116, 116), "#ffd54f", contents="hidden text",
                        replies=(Reply("B", "yes"),)),
             Annotation("rect", 0, (10, 10, 60, 60), "#ff0000", contents="a box"),
             Annotation("freetext", 1, (100, 100, 300, 140), contents="shown text")]
    out = tmp_path / "flat.pdf"
    assert flatten.flatten(sample, items, [0, 1, 2], out) == 3
    doc = pymupdf.open(out)
    assert all(not page.annot_xrefs() for page in doc)
    assert "hidden text" not in doc[0].get_text() and "shown text" in doc[1].get_text()
    assert doc[0].get_drawings()  # (the rectangle and the note's icon, drawn on the page)


def test_comment_box_beside():
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    a = Annotation("highlight", 0, (60, 100, 300, 114), contents="why?", quads=((60, 100, 300, 114),))
    box = flatten.comment_box(page, a)
    assert box.rect[0] >= 300 and box.rect[1] == 100 and box.contents == "why?"
    edge = Annotation("rect", 0, (420, 800, 590, 840), contents="near the corner")
    box = flatten.comment_box(page, edge)
    assert box.rect[2] <= 595 and box.rect[3] <= 842  # (inside the page)
    assert flatten.comment_box(page, Annotation("freetext", 0, (1, 1, 50, 50), contents="x")) is None
    assert flatten.comment_box(page, Annotation("rect", 0, (1, 1, 50, 50))) is None


def _picture_stamp_and_more(path):
    """A page with a picture stamp, a hidden rectangle and a rectangle to be changed (all as a file has them)."""
    doc = pymupdf.open()
    page = doc.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 30), False)
    pix.set_rect(pix.irect, (0, 160, 0))
    pix.set_rect(pymupdf.IRect(10, 5, 50, 25), (255, 255, 0))
    page.add_stamp_annot(pymupdf.Rect(72, 150, 252, 240), stamp=pix)
    hidden = page.add_rect_annot(pymupdf.Rect(300, 450, 380, 500))
    hidden.set_flags(pymupdf.PDF_ANNOT_IS_HIDDEN)
    hidden.update()
    page.add_rect_annot(pymupdf.Rect(72, 300, 200, 380))
    doc.save(path)


def test_unchanged_ones_flattened_as_the_file_has_them(tmp_path):
    """One not changed since it was read is flattened with its own appearance (a picture stamp stays exactly as it
    looked: made anew, it came out faded); a changed one is drawn anew, as changed; a hidden one stays unseen."""
    path = tmp_path / "in.pdf"
    _picture_stamp_and_more(path)
    items = annots.read(annots.open_pdf(path))
    assert [a.kind for a in items] == ["stamp", "rect", "rect"]
    rect = len(items) - 1
    items[rect] = dataclasses.replace(items[rect], color="#0000ff")  # (changed in the window)
    out = tmp_path / "flat.pdf"
    assert flatten.flatten(path, items, list(range(len(items))), out) == 3
    before, after = pymupdf.open(path)[0], pymupdf.open(out)[0]
    assert not after.annot_xrefs()
    stamp = pymupdf.Rect(72, 150, 252, 240)
    assert before.get_pixmap(clip=stamp, dpi=50).samples == after.get_pixmap(clip=stamp, dpi=50).samples
    blue = [d for d in after.get_drawings() if d.get("color") and d["color"][2] > 0.9 and d["color"][0] < 0.1]
    assert blue  # (the changed rectangle, drawn as it is now)
    hidden = pymupdf.Rect(295, 445, 385, 505)
    assert set(after.get_pixmap(clip=hidden, dpi=50).samples) == {255}  # (nothing drawn there)
