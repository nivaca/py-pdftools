"""The invisible text of OCR in any script (core/hiddentext.py): written with the glyphless font, it is read back
as it was, on pages turned every way; the font goes once into a document; nothing is drawn."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.core import hiddentext
from py_pdftools.core.ocr import PageResult, Word, clear_area, write_words

# (Greek with breathings and accents, Cyrillic, pointed Hebrew, Arabic, Syriac, Coptic, Devanagari, Chinese, Latin)
TEXTS = ["λόγος", "ἀρετή", "мир", "שָׁלוֹם", "عربى", "ܫܠܡܐ", "ⲛⲟⲩⲧⲉ", "देवनागरी", "中文", "café", "ſtraße", "Æneas"]


def written(rotation: int = 0, texts=TEXTS) -> pymupdf.Document:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    page = doc[0]
    page.set_rotation(rotation)
    page = doc[0]
    words = tuple(Word(t, (72, 100 + 30 * i, 72 + 20 * len(t), 120 + 30 * i), 95, (1, 1, i))
                  for i, t in enumerate(texts))
    assert write_words(page, PageResult(0, 0, words)) == len(texts)
    return pymupdf.open("pdf", doc.tobytes(garbage=3, deflate=True))


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_every_script_is_read_back_as_it_was(rotation):
    """With the PDF's Helvetica the Greek, the Cyrillic or the Hebrew came back as dots."""
    doc = written(rotation)
    assert {w[4] for w in doc[0].get_text("words")} == set(TEXTS)


def test_a_word_as_wide_as_its_box_on_a_turned_page():
    """On a page turned a quarter, the word is as long as its box (before, it was stretched across)."""
    doc = written(90, ["Troiae"])
    page = doc[0]
    (x0, y0, x1, y1, text, *_), = page.get_text("words")
    shown = pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix
    assert text == "Troiae" and abs(shown.width - 120) < 1 and abs(shown.x0 - 72) < 1


def test_one_font_for_the_document_and_nothing_drawn():
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    for page in doc:
        write_words(page, PageResult(page.number, 0, (Word("λόγος", (72, 100, 160, 120), 95, (1, 1, 0)),)))
    doc = pymupdf.open("pdf", doc.tobytes(garbage=3, deflate=True))
    fonts = [x for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "Subtype")[1] == "/Type0"]
    assert len(fonts) == 1 and hiddentext.font_xref(doc) == fonts[0]  # (found again by the catalog)
    assert min(doc[1].get_pixmap().samples) == 255  # (white: the text is invisible)
    clear_area(doc[0], (60, 90, 200, 130))  # (read again: the old text taken out first)
    assert doc[0].get_text().strip() == ""


def test_the_font_is_read_from_its_file():
    """The glyphs and widths come from the font itself: most letters 500, CJK 1000, combining marks 0."""
    assert hiddentext.width("a") == 0.5 and hiddentext.width("中") == 1.0 and hiddentext.width("́") == 0
    assert hiddentext.codes("a中\U0001F600") == "0061" + "4E2D"  # (outside the BMP: left out)
