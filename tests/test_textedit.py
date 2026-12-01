"""Editar el texto en el flujo de contenido mismo (core/textedit.py, core/pdffont.py), como PDFCraft: el texto
nuevo con la fuente, el tamaño y el color del viejo, en sus líneas; las líneas que no cambian, tal cual; lo que la
fuente no tiene, en una estándar parecida."""

from __future__ import annotations

import io

import pikepdf
import pymupdf
import pytest

from py_pdftools.core import pageobjects as po
from py_pdftools.core import pdffont
from py_pdftools.core import textedit as te
from py_pdftools.pages import contentedit as ce

PARAGRAPH = ("A paragraph of several lines that runs along and wraps about this box, so that it is read as a "
             "paragraph and flows again when one of its words changes.")


@pytest.fixture
def sample(tmp_path):
    """A page with a title and a paragraph in an embedded font, made a subset (only the letters it uses)."""
    d = pymupdf.open()
    p = d.new_page()
    font = pymupdf.Font("tiro")  # (MuPDF's own Times, embedded)
    p.insert_font(fontname="F0", fontbuffer=font.buffer)
    p.insert_text((72, 100), "Hello old world", fontsize=18, fontname="F0", color=(0.8, 0, 0))
    p.insert_textbox(pymupdf.Rect(72, 200, 400, 320), PARAGRAPH, fontsize=11, fontname="F0")
    d.subset_fonts()
    path = tmp_path / "s.pdf"
    d.save(path)
    return path


def block(path, word):
    doc = pymupdf.open(path)
    return doc, next(b for b in ce.blocks(doc[0]) if word in b.text)


def edited(path, word, change, overrides=None):
    """The block with WORD, its text changed by CHANGE (a function); the new file's bytes and the result."""
    doc, b = block(path, word)
    pdf = pikepdf.open(path)
    ops = list(pikepdf.parse_content_stream(pdf.pages[0]))
    para = te.paragraph(pdf.pages[0], ops, po.shown_matrix(doc[0]), b.rect, b.flowing, b.align)
    done = te.rewrite(ops, pdf.pages[0], para, change(para.text), overrides)
    po.set_contents(pdf, 0, done.data)
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue(), done, para


def spans(data):
    return {"".join(chr(c[0]) for c in s["chars"]): s for s in pymupdf.open("pdf", data)[0].get_texttrace()}


def pixels(data_or_path):
    doc = pymupdf.open("pdf", data_or_path) if isinstance(data_or_path, bytes) else pymupdf.open(data_or_path)
    return doc[0].get_pixmap(dpi=72, alpha=False).samples


def test_its_own_text_leaves_the_page_as_it_was(sample):
    """Written again with its own text, a block leaves the page as it was, to the pixel."""
    for word in ("Hello", "paragraph"):
        data, done, _ = edited(sample, word, lambda text: text)
        assert pixels(data) == pixels(sample) and not done.substituted


def test_a_word_changed_keeps_the_font_size_and_colour(sample):
    """A word changed with letters the subset has: the same font, size and colour (it used to become another
    font, of another size)."""
    data, done, _ = edited(sample, "Hello", lambda text: text.replace("old", "low"))
    new = next(s for t, s in spans(data).items() if "low" in t)
    old = next(s for t, s in spans(pymupdf.open(sample).tobytes()).items() if "old" in t)
    assert new["font"] == old["font"] and abs(new["size"] - old["size"]) < 0.01 and new["color"] == old["color"]
    assert not done.substituted and "Hello low world" in pymupdf.open("pdf", data)[0].get_text()


def test_a_letter_the_subset_lacks(sample):
    """A letter the subset hasn't got: that word, and only it, in the standard font of its family."""
    data, done, _ = edited(sample, "Hello", lambda text: text.replace("world", "world Zygmunt"))
    assert done.substituted
    fonts = {t.strip(): s["font"] for t, s in spans(data).items() if t.strip()}
    own = next(f for t, f in fonts.items() if "Hello" in t)
    assert any("Zygmunt" in t and f != own and "Times" in f for t, f in fonts.items())


def test_only_the_changed_line_is_written_again(sample):
    """In a paragraph, the lines whose words stay keep their own operators; the one changed is written again in
    its place, and the paragraph wraps again only if it must."""
    data, done, _ = edited(sample, "paragraph", lambda text: text.replace("flows again", "flows anew"))
    assert done.more_lines == 0
    page = pymupdf.open("pdf", data)[0]
    assert "flows anew" in page.get_text() and "flows again" not in page.get_text()
    # (las primeras líneas, sin cambiar: los mismos píxeles)
    top = pymupdf.Rect(60, 190, 420, 205)
    assert page.get_pixmap(clip=top, alpha=False).samples == \
        pymupdf.open(sample)[0].get_pixmap(clip=top, alpha=False).samples
    # Más largo: sigue en una línea más, con la misma fuente
    data2, done2, _ = edited(sample, "paragraph", lambda text: text + " " + " ".join(["runs along again"] * 6))
    assert done2.more_lines >= 1 and not done2.substituted


def test_the_look_asked_for(sample):
    """Size and colour from the dialog: the whole block takes them."""
    data, _done, _ = edited(sample, "Hello", lambda text: text, {"size": 24.0, "colour": (0, 0, 1)})
    shown = [s for s in pymupdf.open("pdf", data)[0].get_texttrace() if s["bbox"][1] < 150]
    assert shown and all(abs(s["size"] - 24) < 0.05 and s["color"] == (0.0, 0.0, 1.0) for s in shown)


def test_to_unicode_and_ligatures():
    """A ToUnicode CMap read (bfchar, both kinds of bfrange) and a ligature read as its letters."""
    cmap = (b"begincodespacerange <0000> <FFFF> endcodespacerange "
            b"2 beginbfchar <0003> <0020> <0010> <FB01> endbfchar "
            b"2 beginbfrange <0024> <0026> <0041> <0030> <0031> [<0078> <0079>] endbfrange")
    spaces, uni, _ = pdffont.parse_cmap(cmap)
    assert spaces == [(2, 0, 0xFFFF)] and uni[0x24] == "A" and uni[0x26] == "C" and uni[0x31] == "y"
    pdf = pikepdf.new()
    font = pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type0, BaseFont=pikepdf.Name("/ABCDEF+X"),
                              Encoding=pikepdf.Name("/Identity-H"),
                              DescendantFonts=[pikepdf.Dictionary(W=[3, [250], 16, [550], 36, [600, 610, 620]])],
                              ToUnicode=pdf.make_stream(cmap))
    f = pdffont.PdfFont(font)
    assert f.text_of(0x10) == "fi" and f.encode("CAB") == b"\x00\x26\x00\x24\x00\x25"
    assert f.encode("fi") == b"\x00\x10"  # (no f nor i alone: the ligature writes them)
    assert f.encode("D") is None and abs(f.width(0x24) - 0.6) < 1e-9


def test_the_room_of_a_block():
    """A paragraph keeps its own width; a line on its own may grow up to the next column, or the right edge of
    the page's text; and down to the lowest text of the page."""
    blocks = [(72, 90, 200, 105), (300, 88, 500, 104), (72, 200, 540, 320), (72, 700, 300, 712)]
    assert te.text_room(blocks, blocks[0], True) == (296, 712)  # (the column beside it stops it)
    assert te.text_room(blocks, blocks[3], True) == (540, 712)  # (nothing beside: the edge of the text)
    assert te.text_room(blocks, blocks[2], False) == (540, 712)


def test_text_never_spills_past_its_room(sample):
    """A longer text wraps inside the room it may take, a word too long for it is broken, and a text that would
    run below the lowest text of the page is refused (nothing changes)."""
    doc, b = block(sample, "Hello")
    room = (b.rect[2] + 60, 330.0)  # (60 points more to the right; down to the paragraph's foot)
    pdf = pikepdf.open(sample)
    ops = list(pikepdf.parse_content_stream(pdf.pages[0]))
    para = te.paragraph(pdf.pages[0], ops, po.shown_matrix(doc[0]), b.rect, b.flowing, b.align, room)
    done = te.rewrite(ops, pdf.pages[0], para, "Hello old world " * 3 + "Hellohellohellohellohellohello")
    po.set_contents(pdf, 0, done.data)
    out = io.BytesIO()
    pdf.save(out)
    page = pymupdf.open("pdf", out.getvalue())[0]
    shown = [s for s in page.get_texttrace() if s["bbox"][1] < 190]
    assert done.more_lines >= 2 and all(s["bbox"][2] <= room[0] + 1 for s in shown)
    with pytest.raises(te.TextEditError):
        te.rewrite(ops, pikepdf.open(sample).pages[0], para, "Hello old world " * 60)
