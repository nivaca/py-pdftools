"""Boxes to redact, and their redaction.

A box is a rectangle on a page, in points, measured from the top left corner
of the page as it is shown (that is, with the page's rotation applied). It
belongs to the page where it was drawn, and may be repeated on other pages:
``repeat`` is then a list of pages (see pagesel.py: ``all``, ``odd``,
``2-10, 15``...). A repeated box keeps its position, cut to the size of each
page.

Redacting a box removes, for good, everything under it: text, the parts of
images under it, and the drawings it covers; annotations and form fields that
touch it are removed too. The box is then filled with its colour.
"""

from __future__ import annotations

import dataclasses
import os
import tempfile
from pathlib import Path
from typing import NamedTuple

import pymupdf

from ..core import pdfdoc
from ..core import progress as steps  # (cuánto lleva: ver core/progress.py)
from ..core.replacing import replace  # (con los permisos del archivo que reemplaza)
from ..core.interface import tr
from ..core.pdfdoc import annot_rect, nearest_word, normalized, rgb  # noqa: F401  (also redact.rgb ... for the others)
from ..core.pagesel import parse_pages

Rect = tuple[float, float, float, float]  # x0, y0, x1, y1


@dataclasses.dataclass(frozen=True)
class Box:
    page: int  # 0-based: the page where it was drawn
    rect: Rect
    color: str = "#000000"  # of the fill; '' for none (what is under it is removed, and nothing is painted)
    repeat: str = ""  # '' for its own page only; else the pages it goes on
    text: str = ""  # written over the box once it is redacted ("REDACTED", "[name]"...)
    text_color: str = "#ffffff"
    font_size: float = 0  # 0: as large as fits, up to 12 points
    align: str = "center"  # of the text: 'left', 'center' or 'right'
    repeat_text: bool = False  # the text again and again, all along the box
    note: str = ""  # shown when the mouse is over the box; never written in the PDF
    locked: bool = False  # can't be moved, resized or deleted

    def pages(self, count: int) -> list[int]:
        """The pages (0-based) it covers, in a document of COUNT pages."""
        if not self.repeat.strip():
            return [self.page] if self.page < count else []
        # Las páginas que no existen se dejan fuera sin error: “1-200” sirve en un documento de 50.
        return parse_pages(self.repeat, count, allow_out_of_range=True)

    def on(self, page: int, count: int) -> bool:
        return page in self.pages(count)


class RedactError(Exception):
    """A document that cannot be redacted or written."""


class PasswordError(RedactError):
    """A document whose password is missing or wrong."""


ALIGN = {"left": pymupdf.TEXT_ALIGN_LEFT, "center": pymupdf.TEXT_ALIGN_CENTER, "right": pymupdf.TEXT_ALIGN_RIGHT}
FONT = "helv"
MAX_FONT = 12.0


def overlay(box: Box, area: pymupdf.Rect) -> tuple[str, float]:
    """The text to write over AREA, and its size: as large as fits on one line
    (or the box's own size), and, with repeat_text, repeated to fill the line."""
    text = " ".join(box.text.split())
    if not text or area.width < 2 or area.height < 2:
        return "", 0
    # Without a size of its own, the text is 3/4 of the box height (at most 12 pt), then shrunk
    # to fit the width, never below 3 pt.
    size = box.font_size or min(MAX_FONT, area.height * 0.75)
    width = pymupdf.get_text_length(text, fontname=FONT, fontsize=size)
    # Un punto de margen a cada lado.
    room = area.width - 2
    if not box.font_size and width > room:
        size = max(size * room / width, 3)
    if box.repeat_text:
        unit = text + " "
        # Tantas copias como caben enteras en el ancho; al menos una, aunque no quepa.
        n = max(int(room // pymupdf.get_text_length(unit, fontname=FONT, fontsize=size)), 1)
        text = (unit * n).strip()
    return text, round(size, 2)


def boxes_on(boxes: list[Box], page: int, count: int) -> list[Box]:
    return [b for b in boxes if b.on(page, count)]


def boxes_by_page(boxes: list[Box], count: int) -> dict[int, list[Box]]:
    """BOXES by the pages they are on, in a document of COUNT pages (in their
    order on each page): each repeated box's pages are read once, not once a page."""
    out: dict[int, list[Box]] = {}
    for box in boxes:
        for number in box.pages(count):
            out.setdefault(number, []).append(box)
    return out


def page_rect(page: pymupdf.Page, rect: Rect) -> pymupdf.Rect | None:
    """RECT (as the page is shown) in the page's own coordinates, cut to the
    page; None if nothing of it is on the page."""
    shown = pymupdf.Rect(normalized(rect)) & page.rect
    if shown.is_empty:
        return None
    # Boxes are kept as the page is shown; PyMuPDF wants the coordinates of the unrotated page.
    return (shown * page.derotation_matrix).normalize()


# De los valores de settings.py a las constantes de PyMuPDF.
IMAGES = {"pixels": pymupdf.PDF_REDACT_IMAGE_PIXELS, "whole": pymupdf.PDF_REDACT_IMAGE_REMOVE,
          "none": pymupdf.PDF_REDACT_IMAGE_NONE}
DRAWINGS = {"covered": pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
            "touched": pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED, "none": pymupdf.PDF_REDACT_LINE_ART_NONE}


def redact_page(page: pymupdf.Page, boxes: list[Box], images: str = "pixels", drawings: str = "covered") -> int:
    """Redact BOXES (those on this page) on PAGE. IMAGES: what to do with the
    images under a box ('pixels': blank the part under it; 'whole': remove the
    image; 'none': leave it); DRAWINGS: which drawings go ('covered': those
    wholly under a box; 'touched': those it touches; 'none'). Returns how many
    boxes were applied."""
    areas = []
    for box in boxes:
        area = page_rect(page, box.rect)
        if area is None:
            continue
        areas.append(area)
        text, size = overlay(box, area)
        # fill=False: sin color, lo de debajo se borra y no se pinta nada. Si no hay texto, el tamaño
        # 11 es un relleno sin efecto.
        page.add_redact_annot(area, text=text or None, fontname=FONT, fontsize=size or 11, align=ALIGN[box.align],
                              fill=rgb(box.color) if box.color else False,
                              text_color=rgb(box.text_color), cross_out=False)
    if not areas:
        return 0
    # (annotations and form fields over the boxes would keep what they say)
    for annot in list(page.annots() or []):
        if annot.type[0] != pymupdf.PDF_ANNOT_REDACT and any(annot_rect(annot).intersects(a) for a in areas):
            page.delete_annot(annot)
    for widget in list(page.widgets() or []):
        if any(widget.rect.intersects(a) for a in areas):
            page.delete_widget(widget)
    # Text under a box is always removed; only images and drawings depend on the settings.
    page.apply_redactions(images=IMAGES[images], graphics=DRAWINGS[drawings],
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    return len(areas)


def box_of(a) -> Box:
    """The box of A, a redaction box of the window (an annotations.Annotation of kind 'redact')."""
    # Ojo con los nombres: en la anotación, 'fill' es el relleno, 'color' el del texto y 'overlay'
    # el texto; aquí van por posición, en el orden de los campos de Box.
    return Box(a.page, a.rect, a.fill, a.repeat, a.overlay, a.color, a.font_size, a.align, a.overlay_repeat,
               a.contents, a.locked)


def drop_marks(doc: pymupdf.Document) -> None:
    """Take out of DOC its redaction marks (the PDF's /Redact annotations), not applied: the window reads
    them as boxes, and gives them to redact() with the others (applied as they are, they would be applied
    twice, or in a look of their own)."""
    for page in doc:
        for annot in list(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]) or []):
            page.delete_annot(annot)


def redact(doc: pymupdf.Document, boxes: list[Box], clean: bool = False, images: str = "pixels",
           drawings: str = "covered") -> int:
    """Redact BOXES in DOC (in memory), after taking out its own redaction marks (see drop_marks).
    With CLEAN, also remove the metadata, hidden text, attached files, scripts and links of the
    document. Returns how many boxes were applied, counting each page a box is repeated on."""
    drop_marks(doc)
    done = 0
    # Page by page, in order; a repeated box is applied once on each page it covers.
    pages = sorted(boxes_by_page(boxes, doc.page_count).items())
    for k, (number, here) in enumerate(pages):
        steps.report(k, len(pages), tr("page {number}", number=number + 1))
        done += redact_page(doc[number], here, images, drawings)
    if clean:
        steps.step(measured=False)  # (scrub no dice cuánto lleva)
        # scrub() sin argumentos lo quita todo (metadatos, JavaScript, adjuntos, texto oculto...);
        # set_metadata({}) vacía además el diccionario Info.
        # TODO: CLEAN usa scrub() con todo activado, mientras sanitize elige por clases (hidden.remove);
        # unificarlos para que las dos opciones quiten lo mismo.
        doc.scrub()
        doc.set_metadata({})
        from .hidden import remove_hidden_layers

        remove_hidden_layers(doc)  # (which scrub() leaves: the layers switched off, and what they hold)
    return done


def open_pdf(path: Path, password: str = "") -> pymupdf.Document:
    """The PDF at PATH, opened with PASSWORD if it needs one (raises RedactError)."""
    return pdfdoc.open_pdf(path, password, RedactError, PasswordError)


# Cuánto tarda cada cosa, en segundos (medido con el manual y con un libro escaneado, un recuadro en cada página):
# el peso de cada paso
PAGE_BOX = 0.012  # (a box applied, on a page of text)
PICTURE_PIXEL = 1.7e-9  # (a pixel of a picture under a box, made blank: images "pixels")
SCRUB_OBJECT = 3e-4  # (an object of the file gone through by scrub)
LEAST = 0.002  # seconds: the least a step is given, so that each shows


def _cleaning_and_writing(doc: pymupdf.Document) -> tuple[float, float]:
    """The seconds scrub and the writing of DOC should take (see progress.writing)."""
    return LEAST + doc.xref_length() * SCRUB_OBJECT, steps.writing(doc)


def _estimate(doc: pymupdf.Document, boxes: list[Box], clean: bool, images: str) -> dict[str, float]:
    """The seconds each step of write_redacted should take: the boxes, and the pixels of the pictures they
    cover (blanked one by one), for the pages; the objects of the file, for cleaning and writing it."""
    pages = 0.0
    for number, here in boxes_by_page(boxes, doc.page_count).items():
        pages += PAGE_BOX * len(here)
        if images != "pixels":
            continue
        page = doc[number]
        areas = [a for a in (page_rect(page, box.rect) for box in here) if a is not None]
        try:
            infos = page.get_image_info()  # (sin xrefs: no decodifica las imágenes)
        except (RuntimeError, ValueError):
            continue
        for info in infos:
            # (solo las imágenes que algún recuadro toca: las demás no se tocan)
            if any(pymupdf.Rect(info["bbox"]).intersects(a) for a in areas):
                pages += info["width"] * info["height"] * PICTURE_PIXEL
    cleaning, writing = _cleaning_and_writing(doc)
    return {"pages": LEAST + pages, "clean": cleaning, "write": writing}


def write_redacted(source: Path, boxes: list[Box], target: Path, password: str = "",
                   clean: bool = False, images: str = "pixels", drawings: str = "covered", meta=None,
                   part: Path | None = None) -> int:
    """SOURCE with BOXES redacted, saved as TARGET (safely: TARGET may be
    SOURCE). META (a metadata.Metadata), if given, becomes the metadata of
    TARGET, after any cleaning. PART, if given, is the file written first and
    then renamed TARGET (else a new temporary file next to it), so that the
    caller can remove it if the writing is stopped halfway. Returns how many
    boxes were applied (see redact)."""
    from ..core import thumbcache

    # Las miniaturas guardadas en el disco mostrarían lo que la censura tapa: se borran todas, antes de nada.
    thumbcache.clear()
    doc = open_pdf(source, password)
    if part is None:
        # En la carpeta de TARGET, para que os.replace sea un simple cambio de nombre y no una copia
        # entre sistemas de archivos.
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
        os.close(fd)
    else:
        tmp = str(part)
    try:
        # Los pasos, cada uno con lo que se calcula que tardará (ver _estimate): la barra cuenta el trabajo entero
        guess = _estimate(doc, boxes, clean, images)
        steps.plan((tr("Redacting the pages"), guess["pages"]), *([(tr("Cleaning up"), guess["clean"])] if clean else []),
                   (tr("Writing the file"), guess["write"]))
        steps.step()
        done = redact(doc, boxes, clean, images, drawings)
        steps.step(measured=False)  # (MuPDF guarda sin decir cuánto lleva)
        if meta is not None:
            from . import metadata

            metadata.write(doc, meta)
        # (garbage=4 drops the objects nothing uses any more: the fonts and images
        # that only the redacted parts used, which would otherwise stay in the file)
        # Sin clean: clean pasa el contenido de todas las páginas por el filtro de MuPDF, también las que no tienen
        # nada censurado, y ese filtro ha cambiado colores (un relleno blanco vuelto negro: véase reduce.py); las
        # páginas censuradas ya las reescribe apply_redactions, y las demás quedan como estaban
        doc.save(tmp, garbage=4, deflate=True, encryption=pdfdoc.kept_encryption(doc))
        doc.close()
        replace(tmp, target)
    except BaseException as e:
        if not doc.is_closed:  # (it may fail after closing: the renaming, on Windows)
            doc.close()
        Path(tmp).unlink(missing_ok=True)
        # Other exceptions (KeyboardInterrupt, a bug) go up as they are; the temporary file is gone anyway.
        if isinstance(e, (OSError, RuntimeError)):
            raise RedactError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
        raise
    return done


def preview_page(doc: pymupdf.Document, number: int, boxes: list[Box], images: str = "pixels",
                 drawings: str = "covered") -> pymupdf.Document:
    """A new one-page document: page NUMBER of DOC with BOXES (those on it) redacted."""
    one = pymupdf.open()
    # Se trabaja sobre una copia de la página: el documento abierto no se toca.
    one.insert_pdf(doc, from_page=number, to_page=number)
    drop_marks(one)
    here = boxes_on(boxes, number, doc.page_count)
    redact_page(one[0], here, images, drawings)
    return one


def _shown(page: pymupdf.Page, rect) -> pymupdf.Rect:
    return (pymupdf.Rect(rect) * page.rotation_matrix).normalize()


def _turner(page: pymupdf.Page):
    """A function that gives a rectangle of PAGE as the page is shown, in
    plain numbers (as _shown, but quick enough for every character of a book)."""
    m = page.rotation_matrix
    a, b, c, d, e, f = m.a, m.b, m.c, m.d, m.e, m.f
    # An unrotated page (the usual case): only the corners need ordering.
    if (a, b, c, d, e, f) == (1, 0, 0, 1, 0, 0):
        return lambda r: (min(r[0], r[2]), min(r[1], r[3]), max(r[0], r[2]), max(r[1], r[3]))

    def turn(r):  # (pages turn by quarters: two opposite corners stay opposite)
        x0, y0, x1, y1 = r
        u0, u1 = a * x0 + c * y0 + e, a * x1 + c * y1 + e
        v0, v1 = b * x0 + d * y0 + f, b * x1 + d * y1 + f
        return min(u0, u1), min(v0, v1), max(u0, u1), max(v0, v1)

    return turn


class Word(NamedTuple):
    rect: Rect  # as the page is shown
    block: int
    line: int
    text: str


def words(page: pymupdf.Page) -> list[Word]:
    """The words of PAGE in reading order, with their rectangles as the page
    is shown: the one reading of a page's words, for selecting text and for
    telling what is under a box (see under)."""
    turn = _turner(page)
    # sort=False: el orden del flujo de contenido, que suele ser el de lectura y evita reordenar
    # por posición.
    return [Word(turn((x0, y0, x1, y1)), block, line, w)
            for x0, y0, x1, y1, w, block, line, _n in page.get_text("words", sort=False)]


def text_rects(found: list[Word], first: int, last: int, pad: float = 1.0) -> list[Rect]:
    """The rectangles that cover the words FIRST to LAST (in either order) of
    FOUND: one for each line, a little larger than the words (PAD points)."""
    return pdfdoc.text_rects(found, first, last, pad)


@dataclasses.dataclass(frozen=True)
class Match:
    page: int  # 0-based
    rects: tuple[Rect, ...]  # one for each line of the text found (as the page is shown)
    text: str  # what was found
    context: str  # with some words around it


def page_chars(page: pymupdf.Page) -> tuple[str, list]:
    """The text of PAGE as find_text reads it, and for each of its characters
    (block, line, rectangle as the page is shown), or None for a space put
    between two lines. Runs of spaces are one space."""
    text, where = [], []
    turn = _turner(page)
    # rawdict gives each character with its bbox; images are left out, since only text is searched.
    raw = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_SEARCH & ~pymupdf.TEXT_PRESERVE_IMAGES)
    for b, block in enumerate(raw.get("blocks", [])):
        for n, line in enumerate(block.get("lines", [])):
            # Entre dos líneas va un espacio sin lugar en la página (None), para hallar frases partidas.
            if text and text[-1] != " ":
                text.append(" ")
                where.append(None)
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    c = ch["c"]
                    if c.isspace():
                        if text and text[-1] == " ":
                            continue
                        c = " "
                    text.append(c)
                    where.append((b, n, turn(ch["bbox"])))
    return "".join(text), where


def _compile(query: str, case: bool, whole_words: bool, regex: bool):
    import re

    from ..annotate.search import literal

    # Sin REGEX, las palabras se escapan y se unen con \s+: así una frase se halla aunque tenga
    # otros espacios o un salto de línea en medio; sus comillas hallan también las tipográficas (literal).
    pattern = query if regex else r"\s+".join(literal(w) for w in query.split())
    if whole_words:
        # Lookarounds instead of \b, which fails when the query starts or ends with a non-word character.
        pattern = rf"(?<!\w)(?:{pattern})(?!\w)"
    return re.compile(pattern, 0 if case else re.IGNORECASE)


def _matches_on(number: int, text: str, where: list, found_re, keep_start: int, keep_end: int) -> list[Match]:
    """The places of PAGE_CHARS' TEXT (of page NUMBER) where FOUND_RE is."""
    out = []
    for m in found_re.finditer(text):
        start, end = m.span()
        if end <= start:
            continue
        # Solo los caracteres que están en la página: KEEP_START y KEEP_END se cuentan sobre estos,
        # no sobre los espacios añadidos.
        real = [i for i in range(start, end) if where[i] is not None and not text[i].isspace()]
        chosen = real[keep_start:len(real) - keep_end if keep_end else None]
        if not chosen:
            continue
        lines: dict[tuple[int, int], tuple] = {}  # (an empty rectangle, as of a space, adds nothing)
        for i in range(chosen[0], chosen[-1] + 1):
            if where[i] is None:
                continue
            b, n, r = where[i]
            old = lines.get((b, n))
            if old is None or not (old[2] > old[0] and old[3] > old[1]):
                lines[(b, n)] = r
            elif r[2] > r[0] and r[3] > r[1]:
                lines[(b, n)] = (min(old[0], r[0]), min(old[1], r[1]), max(old[2], r[2]), max(old[3], r[3]))
        # Half a point to spare on each side.
        rects = tuple((round(x0 - 0.5, 2), round(y0 - 0.5, 2), round(x1 + 0.5, 2), round(y1 + 0.5, 2))
                      for x0, y0, x1, y1 in lines.values())
        # Unos 40 caracteres de contexto a cada lado, cortados en un límite de palabra.
        before = text[max(start - 40, 0):start].split(" ", 1)[-1] if start > 40 else text[:start]
        after = text[end:end + 40].rsplit(" ", 1)[0] if len(text) > end + 40 else text[end:]
        snippet = m.group(0).strip()
        context = " ".join(p for p in (before.strip(), f"[{snippet}]", after.strip()) if p)
        out.append(Match(number, rects, snippet, context))
    return out


def find_text(doc: pymupdf.Document, query: str, pages: list[int] | None = None, case: bool = False,
              whole_words: bool = False, regex: bool = False, keep_start: int = 0, keep_end: int = 0,
              texts: dict | None = None) -> list[Match]:
    """Where QUERY is on PAGES (0-based; all if None) of DOC. The text of a page
    is read with single spaces between its words and lines, so a phrase is found
    across line breaks and however it is spaced. With REGEX, QUERY is a regular
    expression (raises re.error if it is wrong). KEEP_START and KEEP_END leave
    that many characters of each place found out of its boxes (the last four
    digits of a card number stay visible, for instance). TEXTS: see find_all."""
    return find_all(doc, [(query, regex)], pages, case, whole_words, keep_start, keep_end, texts=texts)


def find_all(doc: pymupdf.Document, queries: list[tuple[str, bool]], pages: list[int] | None = None,
             case: bool = False, whole_words: bool = False, keep_start: int = 0, keep_end: int = 0,
             progress=None, texts: dict | None = None) -> list[Match]:
    """Where any of QUERIES ((text, whether it is a regular expression)) is (see
    find_text), in page order; a place found by two of them is given once. Each
    page is read once, whatever the number of QUERIES. PROGRESS, if given, is
    called after each page with (pages done, pages in all); if it returns False,
    the search stops there, with what it found so far. TEXTS, if given, keeps
    the text of each page read (by its number), for the next search in the
    same document: the caller empties it when the document changes."""
    # All queries are compiled before any page is read, so a bad regular expression fails at once.
    compiled = [_compile(q, case, whole_words, regex) for q, regex in queries if q.strip()]
    if not compiled:
        return []
    numbers = list(range(doc.page_count) if pages is None else pages)
    seen, out = set(), []
    for done, number in enumerate(numbers, 1):
        if texts is None:
            text, where = page_chars(doc[number])
        else:
            if number not in texts:
                texts[number] = page_chars(doc[number])
            text, where = texts[number]
        found = []
        for found_re in compiled:
            for m in _matches_on(number, text, where, found_re, keep_start, keep_end):
                # Two queries may find the same place (a word and a pattern): it is kept once.
                if (m.page, m.rects) not in seen:
                    seen.add((m.page, m.rects))
                    found.append(m)
        # En cada página, de arriba abajo y de izquierda a derecha, según el primer rectángulo.
        out += sorted(found, key=lambda m: (m.rects[0][1], m.rects[0][0]))
        if progress is not None and progress(done, len(numbers)) is False:
            break
    return out


def under(found: list[Word], rect: Rect) -> list[str]:
    """The words of FOUND (see words) wholly or mostly under RECT (as the page
    is shown), in reading order. (In plain numbers: thousands of boxes on
    hundreds of pages.)"""
    ax0, ay0, ax1, ay1 = normalized(rect)
    out = []
    for (x0, y0, x1, y1), _block, _line, w in found:
        if x1 <= ax0 or x0 >= ax1 or y1 <= ay0 or y0 >= ay1:
            continue
        # Cuenta si al menos la mitad del área de la palabra queda bajo el recuadro; una palabra de
        # área nula (sin ancho o sin alto) no cuenta.
        whole = (x1 - x0) * (y1 - y0)
        if x1 > x0 and y1 > y0 and (min(x1, ax1) - max(x0, ax0)) * (min(y1, ay1) - max(y0, ay0)) >= 0.5 * whole:
            out.append(w)
    return out


def text_under(page: pymupdf.Page, rect: Rect) -> str:
    """The words of PAGE wholly or mostly under RECT (as the page is shown), in reading order."""
    return " ".join(under(words(page), rect))


def check_redacted(source: Path, target: Path, boxes: list[Box], password: str = "") -> list[tuple[int, str]]:
    """What can still be read under the boxes in TARGET, the redacted copy of
    SOURCE: [(page, text)], empty if nothing. A word counts if it was under a
    box in SOURCE and is still under it in TARGET (the text written over a box
    doesn't count)."""
    leaks = []
    before, after = open_pdf(source, password), open_pdf(target, password)
    try:
        count = min(before.page_count, after.page_count)
        # (each page's words are read once, in both copies, for all its boxes)
        pages = sorted(boxes_by_page(boxes, before.page_count).items())
        for k, (number, here) in enumerate(pages):
            steps.report(k, len(pages), tr("page {number}", number=number + 1))
            if number >= count:
                continue
            page = before[number]
            old, new = words(page), words(after[number])
            for box in here:
                area = page_rect(page, box.rect)
                if area is None:
                    continue
                # Back to coordinates as shown, cut to the page: the form in which words() gives the words.
                shown = tuple((area * page.rotation_matrix).normalize())
                hidden = set(under(old, shown))
                # TODO: a hidden word that is also in the box's own text (a name repeated in the overlay)
                # is never reported; compare positions as well, not only words.
                written = set(overlay(box, area)[0].split())
                left = [w for w in under(new, shown) if w in hidden and w not in written]
                if left:
                    leaks.append((number, " ".join(left)))
    finally:
        before.close()
        after.close()
    return leaks


def image_at(page: pymupdf.Page, x: float, y: float) -> Rect | None:
    """The rectangle (as the page is shown) of the image at (X, Y), if there is one."""
    # In drawing order: where images overlap, the one found is the bottom one.
    for info in page.get_image_info():
        r = _shown(page, info["bbox"])
        if r.contains(pymupdf.Point(x, y)):
            return (round(r.x0, 2), round(r.y0, 2), round(r.x1, 2), round(r.y1, 2))
    return None


def sanitize(source: Path, target: Path, password: str = "", kinds: set[str] | None = None) -> None:
    """SOURCE without the KINDS of hidden information (see hidden.py; all if
    None), and nothing else changed, saved as TARGET."""
    from . import hidden

    kinds = {k for k, _, _ in hidden.KINDS} if kinds is None else kinds
    doc = open_pdf(source, password)
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
    os.close(fd)
    try:
        # Dos pasos que no se pueden medir (scrub y guardar no dicen cuánto llevan): la ventana dice en cuál va
        cleaning, writing = _cleaning_and_writing(doc)
        steps.plan((tr("Removing hidden information"), cleaning), (tr("Writing the file"), writing))
        steps.step(measured=False)
        hidden.remove(doc, kinds)
        steps.step(measured=False)
        # Sin “unused”, garbage=1 y sin clean: el resto del archivo cambia lo menos posible.
        doc.save(tmp, garbage=4 if "unused" in kinds else 1, deflate=True, clean="unused" in kinds,
                 encryption=pdfdoc.kept_encryption(doc))
        doc.close()
        replace(tmp, target)
    except BaseException as e:
        if not doc.is_closed:  # (it may fail after closing: the renaming, on Windows)
            doc.close()
        Path(tmp).unlink(missing_ok=True)
        if isinstance(e, (OSError, RuntimeError)):
            raise RedactError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
        raise


# Words too common to say anything about what was redacted (English and Spanish)
COMMON_WORDS = frozenset("""
a an and are as at be but by for from has have in is it its of on or that the this to was were will with
al con de del el en es la las lo los o para por que se sin su sus un una uno y
""".split())


def _plain_words(text: str) -> list[str]:
    import re

    # Words of three letters or more, case folded, without the common ones: those that may tell something.
    return [w for w in re.findall(r"\w+", text.casefold()) if len(w) >= 3 and w not in COMMON_WORDS]


def bookmark_leaks(source: Path, target: Path, boxes: list[Box], password: str = "") -> list[tuple[int, str, str]]:
    """The bookmarks of TARGET (the redacted copy of SOURCE) that may give
    away what was redacted: [(their index in the outline, their title, why)].
    A bookmark is named if it points to no page of the document, or if its
    title tells what was under the boxes in SOURCE: it has a word that was
    under a box and nowhere else in SOURCE, or more than half of its words
    were under boxes ("Creating watermarks", over a redacted heading)."""
    after = open_pdf(target, password)
    try:
        toc = after.get_toc(simple=False)
        pages = after.page_count
    finally:
        after.close()
    if not toc:  # (no bookmarks: no need to read the text)
        return []
    under_boxes: set[str] = set()
    elsewhere: set[str] = set()  # (the words of SOURCE outside the boxes)
    before = open_pdf(source, password)
    try:
        by_page = boxes_by_page(boxes, before.page_count)
        for number in range(before.page_count):
            page = before[number]
            found = words(page)  # (read once, for its boxes and for the whole page)
            hidden_counts: dict[str, int] = {}  # (the words under the boxes of the page, with how many times)
            for box in by_page.get(number, []):
                area = page_rect(page, box.rect)
                if area is not None:
                    shown = tuple((area * page.rotation_matrix).normalize())
                    for w in _plain_words(" ".join(under(found, shown))):
                        hidden_counts[w] = hidden_counts.get(w, 0) + 1
            under_boxes |= hidden_counts.keys()
            # (a word of the page is also elsewhere if it is there more times than under the boxes)
            counts: dict[str, int] = {}
            for w in _plain_words(" ".join(w.text for w in found)):
                counts[w] = counts.get(w, 0) + 1
            elsewhere |= {w for w, n in counts.items() if n > hidden_counts.get(w, 0)}
    finally:
        before.close()
    out = []
    for i, (_level, title, page, *_rest) in enumerate(toc):
        title = " ".join(title.split())
        all_words = list(dict.fromkeys(_plain_words(title)))
        hidden = [w for w in all_words if w in under_boxes]
        telling = any(w not in elsewhere for w in hidden) or (all_words and len(hidden) * 2 > len(all_words))
        if hidden and telling:
            out.append((i, title, tr("it has words that were under the boxes: {words}", words=", ".join(hidden))))
        # get_toc gives 1-based pages, and -1 (or 0) for a bookmark whose target is gone.
        elif not 1 <= page <= pages:
            out.append((i, title, tr("it points to no page of the document")))
    return out


def remove_bookmarks(path: Path, which: set[int] | None = None, password: str = "") -> None:
    """Take out of PATH the bookmarks WHICH (their indices in the outline;
    all if None), and the bookmarks under them, saving it again (safely)."""
    doc = open_pdf(path, password)
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=path.parent)
    os.close(fd)
    try:
        if which is None:
            doc.set_toc([])
        else:
            # cut_level: el nivel del último marcador quitado; los que lo siguen con nivel mayor son sus
            # hijos y se van con él.
            toc, keep, cut_level = doc.get_toc(simple=False), [], None
            for i, item in enumerate(toc):
                level = item[0]
                if cut_level is not None and level > cut_level:
                    continue  # (under a bookmark taken out)
                cut_level = level if i in which else None
                if i not in which:
                    keep.append(item)
            # (levels must go down one at a time: a bookmark whose parent went is raised)
            fixed, last = [], 0
            for item in keep:
                item = [min(item[0], last + 1)] + list(item[1:])
                fixed.append(item)
                last = item[0]
            doc.set_toc(fixed)
        doc.save(tmp, garbage=4, deflate=True,
                 encryption=pdfdoc.kept_encryption(doc))
        doc.close()
        replace(tmp, path)
    except BaseException as e:
        if not doc.is_closed:  # (it may fail after closing: the renaming, on Windows)
            doc.close()
        Path(tmp).unlink(missing_ok=True)
        if isinstance(e, (OSError, RuntimeError, ValueError)):
            raise RedactError(tr("{path} cannot be written: {error}", path=path, error=e)) from None
        raise
