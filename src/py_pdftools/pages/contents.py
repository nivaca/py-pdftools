"""Una página de índice hecha con los marcadores (como el índice de cpdf y el de PDFsam al unir archivos): los
marcadores, con sangría por nivel, puntos guía y la etiqueta de la página de cada uno, y cada línea un enlace a su
lugar; la página se pone al principio, y un marcador la señala.

La página se compone con PyMuPDF en una fuente del sistema que tenga griego y cirílico (la Helvetica del PDF solo
tiene Latin-1), y solo con las letras que usa; se inserta con arrange.Insert, que conserva etiquetas, marcadores
y enlaces, y los enlaces y el marcador se añaden con pikepdf, en el mismo paso."""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

import pikepdf
import pymupdf

MARGIN = 72.0  # points
TITLE_SIZE, SIZE, LEADING = 18.0, 11.0, 17.0
INDENT = 18.0  # points for each level
GAP = 6.0  # points between a title and its dots, and between them and the page


@dataclass(frozen=True)
class Line:
    """A line of the contents: on page SHEET (0-based) of them, at RECT (top-left origin, in points), going to page
    TARGET (0-based) of the document, at TOP (its y, as the PDF writes it; None: its top)."""

    sheet: int
    rect: tuple[float, float, float, float]
    target: int
    top: float | None


@functools.cache
def font_file() -> str | None:
    """A font of the system with Greek and Cyrillic besides Latin (fontconfig's sans-serif, Arial...); None: the
    PDF's Helvetica."""
    found = []
    if shutil.which("fc-match"):
        try:
            out = subprocess.run(["fc-match", "--format=%{file}", "sans-serif:lang=el"], capture_output=True,
                                 text=True, timeout=10).stdout.strip()
            found.append(out)
        except (OSError, subprocess.SubprocessError):
            pass
    if sys.platform == "win32":
        found.append(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"))
    if sys.platform == "darwin":
        found += ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"]
    for path in found:
        if path and path.lower().endswith((".ttf", ".otf")) and os.path.isfile(path):
            return path
    return None


def _fit(font: pymupdf.Font, text: str, size: float, width: float) -> str:
    """TEXT, cut with … if it is wider than WIDTH."""
    if font.text_length(text, size) <= width:
        return text
    while text and font.text_length(text + "…", size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def layout(toc: list, labels: list[str], size: tuple[float, float], title: str) -> tuple[bytes, list[Line]]:
    """The pages of the contents of TOC (get_toc(simple=False)), of page SIZE, headed TITLE, with LABELS the
    labels of the document's pages (or their numbers): the PDF, and its lines (see Line)."""
    path = font_file()
    font = pymupdf.Font(fontfile=path) if path else pymupdf.Font("helv")
    name = "F0" if path else "helv"
    doc = pymupdf.open()
    width, height = size
    lines: list[Line] = []
    page, y = None, 0.0

    def new_page():
        nonlocal page, y
        page = doc.new_page(width=width, height=height)
        if path:
            page.insert_font(fontname=name, fontfile=path)
        y = MARGIN

    new_page()
    page.insert_text((MARGIN, y + TITLE_SIZE), title, fontname=name, fontsize=TITLE_SIZE)
    y += TITLE_SIZE * 2.2
    dot = font.text_length(".", SIZE) or 3
    for entry in toc:
        level, text, number = entry[0], " ".join(str(entry[1]).split()), entry[2]
        if not 1 <= number <= len(labels):
            continue
        dest = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
        if y + LEADING > height - MARGIN:
            new_page()
        label = labels[number - 1] or str(number)
        right = width - MARGIN
        label_x = right - font.text_length(label, SIZE)
        x = MARGIN + INDENT * (level - 1)
        text = _fit(font, text, SIZE, max(label_x - GAP * 3 - x, 40))
        end = x + font.text_length(text, SIZE)
        base = y + SIZE
        page.insert_text((x, base), text, fontname=name, fontsize=SIZE)
        # Los puntos guía, alineados de una línea a otra (en múltiplos del ancho de un punto)
        first = (int((end + GAP) / (dot * 2)) + 1) * dot * 2
        dots = int((label_x - GAP - first) / (dot * 2))
        if dots > 0:
            page.insert_text((first, base), " ".join(["."] * dots), fontname=name, fontsize=SIZE)
        page.insert_text((label_x, base), label, fontname=name, fontsize=SIZE)
        to = dest.get("to")
        # (el lugar en la página: también el de un destino con nombre, que PyMuPDF ya resolvió)
        lines.append(Line(page.number, (x, y, right, y + LEADING), number - 1,
                          float(to.y) if to is not None and dest.get("kind") in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED)
                          else None))
        y += LEADING
    if path:
        doc.subset_fonts()
    return doc.tobytes(garbage=3, deflate=True), lines


def make(toc: list, labels: list[str] | None, count: int, size: tuple[float, float],
         title: str) -> tuple[bytes, list[Line], int]:
    """The contents of TOC for a document of COUNT pages with LABELS (None: it has none, and its pages are
    numbered as they come, so that they are one page or more further on once the contents are before them):
    the PDF, its lines, and how many pages it has."""
    if labels is not None:
        data, lines = layout(toc, labels, size, title)
        return data, lines, pymupdf.open("pdf", data).page_count
    shift = 1
    while True:  # (las páginas del índice corren los números; se compone otra vez si ocupa más de una)
        data, lines = layout(toc, [str(n + 1 + shift) for n in range(count)], size, title)
        pages = pymupdf.open("pdf", data).page_count
        if pages == shift:
            return data, lines, pages
        shift = pages


def add_links(pdf: pikepdf.Pdf, lines: list[Line], at: int, count: int, bookmark: str) -> None:
    """In PDF, whose pages AT.. AT+COUNT-1 are the contents (inserted before page AT of the document, so that its
    page N is now N+COUNT if N >= AT): the links of LINES, and a bookmark BOOKMARK to the first page of them, first
    of all."""
    for line in lines:
        page = pdf.pages[at + line.sheet]
        target = line.target + (count if line.target >= at else 0)
        height = float(page.mediabox[3]) - float(page.mediabox[1])
        x0, y0, x1, y1 = line.rect
        top = line.top if line.top is not None else None
        dest = pikepdf.Array([pdf.pages[target].obj, pikepdf.Name.XYZ, None,
                              top if top is not None else None, None])
        link = pdf.make_indirect(pikepdf.Dictionary(
            Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Link,
            Rect=[x0, height - y1, x1, height - y0], Border=[0, 0, 0], Dest=dest))
        if "/Annots" not in page.obj:
            page.obj.Annots = pdf.make_indirect(pikepdf.Array())
        page.obj.Annots.append(link)
    with pdf.open_outline() as outline:
        outline.root.insert(0, pikepdf.OutlineItem(bookmark, at))


def insert(pdf: pikepdf.Pdf, source: str, lines: list[Line], count: int, ranges: list, bookmark: str) -> list:
    """The contents (the COUNT pages of the PDF at SOURCE, with LINES) put first in PDF, keeping its labels,
    bookmarks and links (arrange.Insert); the labels RANGES of before become those returned, which the caller
    writes, with the contents' pages unlabelled (else they would take the label of the first range); then their
    links and their bookmark (add_links)."""
    from . import arrange
    from .labels import Range

    op = arrange.Insert(source, (), 1, labels=arrange.FOLLOW)
    after = arrange.ranges_after(op, list(ranges), len(pdf.pages)) if ranges else []
    op.apply(pdf)
    if after:
        # (las páginas insertadas traerían números propios, 1, 2...: sin número ni prefijo, una etiqueta vacía)
        after = [Range(1, style=""), *[r for r in after if r.page > count]]
    add_links(pdf, lines, 0, count, bookmark)
    return after
