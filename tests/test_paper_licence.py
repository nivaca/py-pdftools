"""Document properties: the paper's name (A4, US Letter, landscape) and, when the pages differ, each size with how
many pages have it; the licence the document declares in its XMP (core/docinfo.py)."""

from __future__ import annotations

import pymupdf

from py_pdftools.core import docinfo


def test_paper_names():
    assert docinfo.page_size(pymupdf.Rect(0, 0, 595.28, 841.89)) == "A4 (210 × 297 mm)"
    assert docinfo.page_size(pymupdf.Rect(0, 0, 842, 595)) == "A4, landscape (297 × 210 mm)"
    assert docinfo.page_size(pymupdf.Rect(0, 0, 612, 792)) == "US Letter (8.5 × 11 in)"
    assert docinfo.page_size(pymupdf.Rect(0, 0, 500, 700)) == "176 × 247 mm (6.94 × 9.72 in)"


def test_mixed_sizes_counted():
    doc = pymupdf.open()
    for _ in range(5):
        doc.new_page(width=595, height=842)
    doc.new_page(width=612, height=792)
    assert docinfo.page_sizes(doc) == "A4 (210 × 297 mm): 5 pages; US Letter (8.5 × 11 in): 1 page"


XMP = """<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xmpRights="http://ns.example/rights/"
 xmpRights:WebStatement="https://creativecommons.org/licenses/by/4.0/"><dc:rights><rdf:Alt>
 <rdf:li xml:lang="x-default">© 2024 The authors. CC BY 4.0</rdf:li></rdf:Alt></dc:rights></rdf:Description></rdf:RDF>"""


def test_the_licence(tmp_path):
    assert docinfo.licence(XMP) == "© 2024 The authors. CC BY 4.0 · https://creativecommons.org/licenses/by/4.0/"
    assert docinfo.licence("") == "" and docinfo.licence("<broken") == ""
    doc = pymupdf.open()
    doc.new_page()
    doc.set_xml_metadata(XMP)
    shown = {label: value for _, label, value in docinfo.properties(doc)}
    assert shown["Licence"].startswith("© 2024") and shown["Page size"] == "A4 (210 × 297 mm)"
