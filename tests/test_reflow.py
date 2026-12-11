"""La copia para pantallas pequeñas (pages/reflow.py): su orden de lectura y lo que deja fuera, en las páginas que
deja un OCR (el escaneo debajo del texto, espacios de cuerpo enorme) y en las giradas (/Rotate)."""

from __future__ import annotations

import pymupdf

from py_pdftools.pages.reflow import to_html

BODY = ["the scribe who copies a page", "decides, line by line, what", "the page says, and where a",
        "word ends; those decisions are", "not always visible in the copy."]


def ocr_page(doc: pymupdf.Document, number: int):
    """A page as an OCR program leaves it: the scan, a picture over all of it, and the text over the picture,
    each word a span of its own and the spaces between them in a much bigger size (as ABBYY writes them)."""
    page = doc.new_page(width=400, height=600)
    scan = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 40, 60), False)
    scan.clear_with(230)
    page.insert_image(page.rect, pixmap=scan)
    page.insert_text((40, 40), str(number), fontsize=10)
    page.insert_text((80, 40), "Essays", fontsize=10)
    page.insert_text((150, 40), "A RUNNING HEAD", fontsize=10)
    for i, line in enumerate(BODY):
        x, y = 40.0, 100 + 20 * i
        for word in line.split():
            page.insert_text((x, y), word, fontsize=10)
            x += pymupdf.get_text_length(word, fontsize=10)
            page.insert_text((x, y), " ", fontsize=16)  # (a space, taller than the text)
            x += pymupdf.get_text_length(" ", fontsize=16)
    return page


def test_a_page_of_ocr():
    """The scan under the text is left out (the text is the copy), and the tall spaces make no line a heading
    nor change the order of what is side by side (the page number alone at the top is left out)."""
    doc = pymupdf.open()
    ocr_page(doc, 7)
    html = to_html(doc, pymupdf.Archive())
    assert "<img" not in html and "<h2>" not in html
    assert ">7<" not in html and html.index("Essays") < html.index("A RUNNING HEAD") < html.index("the scribe")
    assert " ".join(BODY) in html  # (one paragraph, its lines in order)
    # (a picture that isn't the whole page stays)
    page = doc[0]
    pic = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 30, 30), False)
    pic.clear_with(50)
    page.insert_image(pymupdf.Rect(40, 300, 240, 500), pixmap=pic)
    assert to_html(doc, pymupdf.Archive()).count("<img") == 1


def test_a_turned_document():
    """Pages stored on their side and shown upright (/Rotate 90): the same copy as the pages upright, its
    running heads and page numbers (at the top of the page as shown) left out on every page."""
    upright = pymupdf.open()
    for n in range(1, 5):
        ocr_page(upright, n)
    side = pymupdf.open()
    for n in range(upright.page_count):
        page = side.new_page(width=600, height=400)
        page.show_pdf_page(page.rect, upright, n, rotate=90)
        page.set_rotation(90)
    html = to_html(upright, pymupdf.Archive())
    assert "RUNNING HEAD" not in html and "Essays" not in html and html.count("the scribe") == 4
    assert to_html(side, pymupdf.Archive()) == html
