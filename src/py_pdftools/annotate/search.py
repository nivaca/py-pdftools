"""Finding text on the pages, for Find and highlight: a word, a phrase, words
with wildcards (* and ?) or a regular expression, found across line breaks
however it is spaced, and across words hyphenated at the end of a line; if
asked, without minding accents (acción, accion), and with u and v, i and j
taken as one letter (as in Latin and medieval texts); or several words near one
another, in any order (within so many words: calibre's search "near"). Each place found is given
with a rectangle for each of its lines, as the page is shown (what a highlight
over it needs)."""

from __future__ import annotations

import dataclasses
import re
import unicodedata

import pymupdf

from .annots import Rect


@dataclasses.dataclass(frozen=True)
class Match:
    page: int  # 0-based
    rects: tuple[Rect, ...]  # one for each line of the text found
    text: str  # what was found
    context: str  # with some words around it, the text found in [brackets]


def _shown(page: pymupdf.Page, rect) -> pymupdf.Rect:
    return (pymupdf.Rect(rect) * page.rotation_matrix).normalize()


HYPHENS = "-\u00ad\u2010"  # (a hyphen, a soft hyphen, the hyphen of Unicode)


def page_chars(page: pymupdf.Page) -> tuple[str, list]:
    """The text of PAGE, and for each of its characters (block, line, rectangle as the page
    is shown), or None for a space put between two lines. Runs of spaces are one space. A word
    hyphenated at the end of a line is one word ("jus-" "tice": "justice"), its hyphen left out."""
    text, where = [], []
    # rawdict da cada carácter con su caja; las imágenes no hacen falta, así que se quitan de las banderas.
    raw = page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_SEARCH & ~pymupdf.TEXT_PRESERVE_IMAGES)
    for b, block in enumerate(raw.get("blocks", [])):
        for n, line in enumerate(block.get("lines", [])):
            # 'first' marca el primer carácter visible de la línea, donde se decide cómo unirla con la anterior.
            first = True
            for span in line.get("spans", []):
                for ch in span.get("chars", []):
                    c = ch["c"]
                    if first and not c.isspace():
                        first = False
                        # Al empezar una línea: nada si es el comienzo de la página; fuera el guion si la palabra
                        # sigue en minúscula; si no, un espacio entre las dos líneas.
                        if not text:
                            pass
                        elif (text[-1] in HYPHENS and len(text) > 1 and text[-2].isalpha() and c.isalpha()
                                and c.islower()):
                            text.pop()  # (the word goes on: no hyphen, no space)
                            where.pop()
                        elif text[-1] != " ":
                            text.append(" ")
                            where.append(None)
                    # Runs of whitespace become one space, and the spaces at the start of the page are dropped.
                    if c.isspace():
                        if not text or text[-1] == " ":
                            continue
                        c = " "
                    text.append(c)
                    where.append((b, n, _shown(page, ch["bbox"])))
    return "".join(text), where


LIGATURES = {"æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ß": "ss", "ſ": "s", "ø": "o", "Ø": "O", "đ": "d", "ł": "l",
             "Ł": "L"}
UV = str.maketrans({"v": "u", "V": "U", "j": "i", "J": "I"})


def fold(text: str, accents: bool = True, uv: bool = False) -> tuple[str, list[int]]:
    """TEXT without its accents (and ligatures, æ: ae; ſ: s), if ACCENTS; with v as u and j as i, if
    UV; and for each character of what is made, the place in TEXT of the one it comes from."""
    out, index = [], []
    # INDEX maps each folded character back to its original; folding can make the text longer (æ: ae).
    for i, c in enumerate(text):
        f = c
        if accents:
            # NFKD separa la letra de sus diacríticos, que se descartan; si no queda nada, se conserva el carácter.
            f = LIGATURES.get(c) or "".join(ch for ch in unicodedata.normalize("NFKD", c)
                                            if not unicodedata.combining(ch)) or c
        if uv:
            f = f.translate(UV)
        out.append(f)
        index.extend([i] * len(f))
    return "".join(out), index


# Las comillas: la recta del teclado halla también las tipográficas, y al revés ("x" halla “x”; don't, don’t)
DOUBLE_QUOTES = '"“”„‟«»″'
SINGLE_QUOTES = "'‘’‚‛‹›′"
# (las mismas, cada una vuelta la recta, una letra por otra: para buscar con str.find, en textindex.py)
QUOTES = str.maketrans({**{c: '"' for c in DOUBLE_QUOTES}, **{c: "'" for c in SINGLE_QUOTES}})


def literal(word: str) -> str:
    """WORD as a regular expression that finds it as written, but for its quotes and apostrophes: any of
    DOUBLE_QUOTES for one of them, any of SINGLE_QUOTES for one of those (as Calibre's viewer finds them)."""
    out = []
    for c in word:
        if c in DOUBLE_QUOTES:
            out.append("[" + re.escape(DOUBLE_QUOTES) + "]")
        elif c in SINGLE_QUOTES:
            out.append("[" + re.escape(SINGLE_QUOTES) + "]")
        else:
            out.append(re.escape(c))
    return "".join(out)


def compile_query(query: str, case: bool = False, whole_words: bool = False, regex: bool = False,
                  wildcards: bool = False) -> re.Pattern:
    """QUERY as a regular expression (raises re.error if REGEX and it is wrong). WILDCARDS: in a
    query that isn't a regular expression, * stands for any letters (none too), ? for one."""
    def word(w: str) -> str:
        escaped = literal(w)
        if wildcards:
            # re.escape has escaped * and ?, so the wildcards are replaced in their escaped form.
            escaped = escaped.replace(r"\*", r"\w*").replace(r"\?", r"\w")
        return escaped

    # Las palabras de la consulta se unen con \s+: se encuentran aunque el texto las separe con un salto de línea.
    pattern = query if regex else r"\s+".join(word(w) for w in query.split())
    if whole_words:
        # Lookarounds instead of \b, which would fail when the query begins or ends with a sign that isn't a letter.
        pattern = rf"(?<!\w)(?:{pattern})(?!\w)"
    return re.compile(pattern, 0 if case else re.IGNORECASE)


def near_spans(searched: str, patterns: list[re.Pattern], within: int) -> list[tuple[int, int]]:
    """The places of SEARCHED where every one of PATTERNS (a word each) is found, in any order, with at
    most WITHIN words between the first word of the place and the last: (start, end) of each, from the
    first word to the end of the last, the shortest such places, none over another."""
    import bisect

    # Dónde empieza cada palabra del texto: el número de una palabra es su lugar en esta lista
    starts = [m.start() for m in re.finditer(r"\S+", searched)]
    found = sorted((m.start(), m.end(), bisect.bisect_right(starts, m.start()) - 1, k)
                   for k, pattern in enumerate(patterns) for m in pattern.finditer(searched) if m.end() > m.start())
    out: list[tuple[int, int]] = []
    need, last_end = len(patterns), -1
    # Para cada lugar donde podría acabar, el más corto que lo cierra, mirando hacia atrás (pocas palabras)
    for r in range(len(found)):
        if found[r][0] < last_end:
            continue
        seen: dict[int, int] = {}
        for i in range(r, -1, -1):
            if found[r][2] - found[i][2] > within or found[i][0] < last_end:
                break
            seen.setdefault(found[i][3], i)
            if len(seen) == need:
                start = found[i][0]
                end = max(found[j][1] for j in range(i, r + 1))
                out.append((start, end))
                last_end = end
                break
    return out


def find_text(doc: pymupdf.Document, query: str, pages: list[int] | None = None, case: bool = False,
              whole_words: bool = False, regex: bool = False, progress=None, accents: bool = False,
              uv: bool = False, wildcards: bool = False, cache=None, on_page=None, near: int = 0) -> list[Match]:
    """Where QUERY is on PAGES (0-based; all if None) of DOC, in page order. ON_PAGE, if given, is told the
    places of each page as soon as that page is searched (number, matches), to show them while it goes on. ACCENTS: without
    minding accents; UV: u and v, i and j as one (see fold); WILDCARDS: see compile_query. PROGRESS,
    if given, is called after each page with (pages done, pages in all); if it returns False,
    the search stops there, with what it found so far. CACHE, if given, keeps the text of each page
    read for the next search in the same document: a TextIndex (the window's, shared by every search),
    or a dict by page number.

    The pages are read as annotate/textindex.py reads them: each character's box as plain numbers, not
    turned (the boxes of what is found are turned at the end), and the text kept also without accents;
    reading a book was some forty times slower when each character became a turned Rect.

    NEAR: the words of QUERY found near one another, in any order, with at most NEAR words from the first to
    the last (not with REGEX; with a single word, as usual)."""
    from .textindex import TextIndex, _Page

    if not query.strip():
        return []
    folding = accents or uv
    if folding and not regex:  # (the query is folded as the text is; a regular expression is left as written)
        query = fold(query, accents, uv)[0]
    found_re = compile_query(query, case, whole_words, regex, wildcards)
    # Cerca: un patrón por palabra, que se buscan por separado y se juntan después (near_spans)
    words = query.split()
    near_res = [compile_query(w, case, whole_words, False, wildcards) for w in words] \
        if near > 0 and not regex and len(words) > 1 else None
    numbers = list(range(doc.page_count) if pages is None else pages)
    out = []
    for done, number in enumerate(numbers, 1):
        # The cache is keyed by page number alone: whoever passes it must empty it when the document changes.
        if isinstance(cache, TextIndex):
            page = cache.page(number)
        elif cache is not None:
            page = cache.get(number)
            if not isinstance(page, _Page):
                page = cache[number] = _Page(doc[number])
        else:
            page = _Page(doc[number])
        text, where = page.text, page.where
        first = len(out)  # (where this page's places begin, for ON_PAGE)
        if accents and not uv:
            searched, index = page.folded, page.index  # (ya plegado al leer la página)
        elif folding:
            searched, index = fold(text, accents, uv)
        else:
            searched, index = text, None
        spans = near_spans(searched, near_res, near) if near_res is not None else \
            (m.span() for m in found_re.finditer(searched))
        for start, end in spans:
            # Las posiciones del texto plegado se traducen a las del original; una coincidencia vacía no sirve.
            if index is not None:
                if start == end:
                    continue
                start, end = index[start], index[end - 1] + 1
            # Un rectángulo por línea (bloque, línea): la unión de las cajas de sus caracteres, sin girar.
            lines: dict[tuple[int, int], list[float]] = {}
            for i in range(start, end):
                w = where[i]
                if w is None or text[i].isspace():
                    continue
                b, n, x0, y0, x1, y1 = w
                r = lines.get((b, n))
                if r is None:
                    lines[(b, n)] = [x0, y0, x1, y1]
                else:
                    r[0], r[1], r[2], r[3] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
            if not lines:
                continue
            rects = []
            for x0, y0, x1, y1 in lines.values():
                if page.matrix is not None:  # (girada después, como se muestra: solo lo encontrado)
                    turned = (pymupdf.Rect(x0, y0, x1, y1) * page.matrix).normalize()
                    x0, y0, x1, y1 = turned.x0, turned.y0, turned.x1, turned.y1
                rects.append((round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)))
            # El contexto: hasta 40 caracteres a cada lado, cortados donde empieza o acaba una palabra.
            before = text[max(start - 40, 0):start].split(" ", 1)[-1] if start > 40 else text[:start]
            after = text[end:end + 40].rsplit(" ", 1)[0] if len(text) > end + 40 else text[end:]
            snippet = text[start:end].strip()  # (as written on the page, not as folded)
            context = " ".join(p for p in (before.strip(), f"[{snippet}]", after.strip()) if p)
            out.append(Match(number, tuple(rects), snippet, context))
        if on_page is not None:
            on_page(number, out[first:])
        if progress is not None and progress(done, len(numbers)) is False:
            break
    return out
