"""Elegir las páginas por lo que tienen (como la selección de Stirling-PDF): las que están en blanco, las que tienen
imágenes, las que no tienen texto, las que contienen una palabra, las apaisadas. Se eligen en las miniaturas, y luego
se borran (Supr), se extraen o se leen con el OCR como las demás."""

from __future__ import annotations

from collections.abc import Callable

import pymupdf

from . import ocr

KINDS = ("blank", "pictures", "no_text", "landscape", "word")


def test_for(kind: str, word: str = "") -> Callable[[pymupdf.Page], bool]:
    """The test of a page of KIND (with WORD for 'word', found as search does, ignoring case)."""
    if kind == "blank":
        # (sin texto y casi sin tinta: también el dorso de un escaneo; una línea sola no basta para que lo sea, como
        # en la prueba del OCR, que solo quiere saltar lo que no vale la pena leer)
        return lambda page: not page.get_text("text").strip() and ocr.blank(page)
    if kind == "pictures":
        return lambda page: bool(page.get_images())
    if kind == "no_text":
        return lambda page: not page.get_text("text").strip()
    if kind == "landscape":
        return lambda page: page.rect.width > page.rect.height
    if kind == "word":
        return lambda page: bool(word.strip()) and bool(page.search_for(word.strip()))
    raise ValueError(kind)


def pick(doc: pymupdf.Document, kind: str, word: str = "", progress=None) -> list[int]:
    """The pages of DOC (0-based) that are of KIND; PROGRESS(done, of), if given, stops it by returning False."""
    test = test_for(kind, word)
    found = []
    for n in range(doc.page_count):
        if progress is not None and progress(n, doc.page_count) is False:
            break
        if test(doc[n]):
            found.append(n)
    return found
