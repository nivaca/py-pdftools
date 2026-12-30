"""Small helpers on PDF documents (PyMuPDF) that annotate and redact both use: opening a PDF, rectangles,
colours, and the words of a page under the mouse.

(py-annotate and py-redact each had a copy of these; annotate/annots.py and redact/redact.py give them
under their old names, with their own errors.)
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pymupdf

from . import lazyoutline  # noqa: F401 (the outline read when asked for)
from .interface import tr

Rect = tuple[float, float, float, float]


def normalized(rect: Rect) -> Rect:
    """RECT with x0 <= x1 and y0 <= y1 (as drawn from any corner)."""
    x0, y0, x1, y1 = rect
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def annot_rect(annot: pymupdf.Annot) -> pymupdf.Rect:
    """The /Rect of an annotation as the file gives it, on its page (unturned, from the top left): the
    annot.rect of PyMuPDF up to 2.2. Since 2.3 (MuPDF 1.28.7) annot.rect leaves out the margins of /RD."""
    page = annot.parent
    doc = page.parent
    kind, value = doc.xref_get_key(annot.xref, "Rect")
    try:
        numbers = [float(v) for v in value.strip("[]").split()] if kind == "array" else []
    except ValueError:
        numbers = []
    if len(numbers) != 4:
        # (sin /Rect legible: lo que diga PyMuPDF)
        return pymupdf.Rect(annot.rect)
    # De las coordenadas del PDF (desde abajo) a las de la página, como hacía PyMuPDF.
    return (pymupdf.Rect(numbers) * page.transformation_matrix).normalize()


def rgb(color: str) -> tuple[float, float, float]:
    """'#rrggbb' as PyMuPDF's (r, g, b), each from 0 to 1."""
    c = color.lstrip("#")
    # Seis cifras sin '#'; los colores cortos (#abc) no se aceptan aquí.
    if len(c) != 6:
        raise ValueError(color)
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


def open_pdf(path: Path, password: str, error: type[Exception], password_error: type[Exception]
             ) -> pymupdf.Document:
    """The PDF at PATH, opened with PASSWORD if it needs one; else ERROR, or PASSWORD_ERROR if the
    password is missing or wrong (the errors of the module that asks)."""
    # PyMuPDF also opens images and other formats; is_pdf, below, turns them away.
    try:
        doc = pymupdf.open(path)
    except (pymupdf.FileNotFoundError, pymupdf.FileDataError, RuntimeError) as e:
        raise error(tr("{path} cannot be read as a PDF: {error}", path=path, error=e)) from None
    if not doc.is_pdf:
        doc.close()
        raise error(tr("{path} is not a PDF", path=path))
    # needs_pass is false for a file with only an owner password: such files open without asking.
    # authenticate() devuelve 0 si la contraseña no sirve.
    if doc.needs_pass and not doc.authenticate(password):
        doc.close()
        raise password_error(tr("{path} is protected by a password", path=path))
    return doc


def kept_encryption(doc: pymupdf.Document) -> int:
    """How DOC is to be saved: protected as it is (with its passwords and permissions), if it is; else not.
    (needs_pass alone misses a file with only a permissions password, which opens without asking.) It is
    called just before DOC is saved whole, and readies it: an Info dictionary MuPDF can't read is mended (see
    mend_info); and, kept encrypted, its empty streams are filled (see fill_empty_streams)."""
    mend_info(doc)
    encrypted = doc.needs_pass or bool((doc.metadata or {}).get("encryption"))
    if encrypted:
        fill_empty_streams(doc)
    return pymupdf.PDF_ENCRYPT_KEEP if encrypted else pymupdf.PDF_ENCRYPT_NONE


def mend_info(doc: pymupdf.Document) -> bool:
    """The Info dictionary of DOC as qpdf reads it, if MuPDF can't read it (a name with a space in it, as some
    publishers' tools write: /Spr-embedder version): saved whole, MuPDF left it out, and with it the title,
    the dates, GTS_PDFXVersion and Trapped. qpdf mends it and keeps every value. Returns whether it did."""
    try:
        kind, value = doc.xref_get_key(-1, "Info")
        if kind != "xref":
            return False
        xref = int(value.split()[0])
        doc.xref_object(xref)
        return False  # (MuPDF lo lee: nada que hacer)
    except (RuntimeError, ValueError, IndexError, pymupdf.mupdf.FzErrorBase):
        pass
    if not doc.name:
        return False
    import pikepdf

    # El archivo de DOC, abierto por qpdf; uno con contraseña de apertura se deja como está (no se conoce aquí)
    try:
        with pikepdf.open(doc.name) as pdf:
            info = pdf.trailer.get("/Info")
            if not isinstance(info, pikepdf.Dictionary):
                return False
            # (los bytes de más de 127, en octal: MuPDF pasaría el texto a UTF-8. qpdf escribe con # los de los
            # nombres, así que solo quedan dentro de las cadenas, donde \ooo vale)
            text = "".join(chr(c) if c < 128 else f"\\{c:03o}" for c in info.unparse(resolved=True))
        doc.update_object(xref, text)
    except (pikepdf.PdfError, OSError, RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        return False
    return True


def fill_empty_streams(doc: pymupdf.Document) -> int:
    """A space in each empty stream of DOC (the content of a page or of a form; not an attached file, which
    the space would change), before DOC is saved encrypted: MuPDF writes an empty stream of an encrypted file
    with the length its encrypted data would have, and no data, and readers must repair the file (qpdf:
    "expected endstream"). A space in a content changes nothing. Returns how many were filled."""
    filled = 0
    try:
        count = doc.xref_length()
    except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        return 0
    for xref in range(1, count):
        try:
            if not doc.xref_is_stream(xref):
                continue
            # (solo los cortos: vacío, cifrado y comprimido, mide 32 bytes; así no se descomprime cada flujo)
            kind, length = doc.xref_get_key(xref, "Length")
            if kind != "int" or int(length) > 64:
                continue
            if doc.xref_get_key(xref, "Type")[1] == "/EmbeddedFile":
                continue
            if doc.xref_stream(xref) == b"":
                doc.update_stream(xref, b" ")
                filled += 1
        except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
            continue
    return filled


# A word of a page: its rectangle, its block and its line first (then, maybe, its text)
Word = Sequence


def nearest_word(found: list[Word], x: float, y: float) -> int | None:
    """The index of the word at (X, Y), or else of the nearest one; None if there are none."""
    if not found:
        return None

    # Squared distance to the word's rectangle (0 inside it): the root is not needed to compare.
    def distance(i):
        x0, y0, x1, y1 = found[i][0]
        dx = max(x0 - x, 0, x - x1)
        dy = max(y0 - y, 0, y - y1)
        return dx * dx + 4 * dy * dy  # (the line it is on matters more)

    return min(range(len(found)), key=distance)


def text_rects(found: list[Word], first: int, last: int, pad: float = 0.0,
               parts: dict[int, Rect] | None = None) -> list[Rect]:
    """The rectangles that cover the words FIRST to LAST (in either order) of FOUND: one for each line,
    PAD points larger than its words on every side (rounded to hundredths of a point). PARTS: of a word cut
    (the first or the last, marked from a letter of its own), the rectangle of the part taken, or None if
    nothing of it is."""
    if first > last:
        first, last = last, first
    parts = parts or {}
    # Un rectángulo por línea (bloque, línea): las palabras de una misma línea se unen.
    lines: dict[tuple[int, int], list[float]] = {}
    for i in range(first, last + 1):
        word = found[i]
        if i in parts and parts[i] is None:  # (none of its letters: from after the last, or to before the first)
            continue
        (x0, y0, x1, y1), block, line = parts.get(i, word[0]), word[1], word[2]
        r = lines.setdefault((block, line), [x0, y0, x1, y1])
        r[0], r[1], r[2], r[3] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
    return [(round(x0 - pad, 2), round(y0 - pad, 2), round(x1 + pad, 2), round(y1 + pad, 2))
            for x0, y0, x1, y1 in lines.values()]


def words_rects(found: list[Word], indices: list[int]) -> list[Rect]:
    """The rectangles that cover the words INDICES of FOUND (not one after the other: a column): one for each
    line, of the words of it taken."""
    lines: dict[tuple[int, int], list[float]] = {}
    for i in indices:
        (x0, y0, x1, y1), block, line = found[i][0], found[i][1], found[i][2]
        r = lines.setdefault((block, line), [x0, y0, x1, y1])
        r[0], r[1], r[2], r[3] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
    return [tuple(round(v, 2) for v in r) for r in lines.values()]


# --------------------------------------------------------------------- letters

def word_key(x0: float, y0: float, x1: float, y1: float) -> Rect:
    """The key of a word in word_letters: its rectangle as get_text('words') gives it, in hundredths."""
    return round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)


def word_letters(page: pymupdf.Page) -> dict[Rect, tuple[str, list[Rect], float]]:
    """The letters of the words of PAGE: {the key of a word (word_key): (its text, the rectangles of its
    letters, in order, as the file has them, and the height of its baseline, that of its first letter)}. The words are cut as get_text('words') cuts them (at the
    spaces of a line, with the same flags), and a word's rectangle is the union of its letters'; so each
    word of get_text('words') finds its own here (where one doesn't, or its text differs, it is marked
    whole)."""
    out: dict[Rect, tuple[str, list[Rect]]] = {}
    raw = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_WORDS)

    def keep(chars):
        r = pymupdf.Rect(chars[0]["bbox"])
        for c in chars[1:]:
            r |= c["bbox"]
        out[word_key(*r)] = ("".join(c["c"] for c in chars), [tuple(c["bbox"]) for c in chars],
                             chars[0]["origin"][1])

    for block in raw.get("blocks", []):
        for line in block.get("lines", []):
            word = []
            # Las letras de la línea, de un tramo a otro; un espacio termina la palabra
            for span in line.get("spans", []):
                for c in span.get("chars", []):
                    if c["c"].isspace():
                        if word:
                            keep(word)
                        word = []
                    else:
                        word.append(c)
            if word:
                keep(word)
    return out


def _axis(letters: list[Rect]) -> tuple[float, float]:
    """The direction of the writing of LETTERS (a unit vector): from the middle of the first to that of the
    last; across, from left to right, for a single letter."""
    (a0, b0, a1, b1), (c0, d0, c1, d1) = letters[0], letters[-1]
    dx, dy = (c0 + c1 - a0 - a1) / 2, (d0 + d1 - b0 - b1) / 2
    length = (dx * dx + dy * dy) ** 0.5
    return (1.0, 0.0) if length < 1e-6 else (dx / length, dy / length)


def letter_edges(letters: list[Rect]) -> list[float]:
    """The places of the edges between LETTERS (the ends included: one more than the letters), along the
    direction of the writing, as distances from the origin."""
    ux, uy = _axis(letters)
    middles, halves = [], []
    for x0, y0, x1, y1 in letters:
        middles.append((x0 + x1) / 2 * ux + (y0 + y1) / 2 * uy)
        halves.append((abs(ux) * (x1 - x0) + abs(uy) * (y1 - y0)) / 2)
    # Entre dos letras, el punto medio entre el final de una y el comienzo de la siguiente
    edges = [middles[0] - halves[0]]
    for k in range(1, len(letters)):
        edges.append((middles[k - 1] + halves[k - 1] + middles[k] - halves[k]) / 2)
    edges.append(middles[-1] + halves[-1])
    return edges


def nearest_edge(letters: list[Rect], x: float, y: float) -> int:
    """Which edge between LETTERS (0: before the first; len: after the last) is nearest to (X, Y)."""
    ux, uy = _axis(letters)
    place = x * ux + y * uy
    edges = letter_edges(letters)
    return min(range(len(edges)), key=lambda k: abs(edges[k] - place))


def letters_rect(letters: list[Rect], start: int, end: int) -> Rect | None:
    """The rectangle of LETTERS from START to END (edges: see nearest_edge); None if it has none."""
    chosen = letters[max(start, 0):max(end, 0)]
    if not chosen:
        return None
    return (min(r[0] for r in chosen), min(r[1] for r in chosen), max(r[2] for r in chosen),
            max(r[3] for r in chosen))
