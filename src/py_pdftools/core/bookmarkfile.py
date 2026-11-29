"""Los marcadores como un archivo de texto, para escribirlos o corregirlos en un editor (como las listas de
marcadores de cpdf): uno por línea, el título y, tras una barra, la página; dos espacios de sangría por nivel.

    Prefacio | v
    Primera parte | 1
      Capítulo 1 | 3
        Una sección | 7

La página es la etiqueta que el libro imprime (v, 12), o @N para la página N del archivo; si ninguna página
lleva esa etiqueta, un número es la página de ese número. Un marcador que se escribe cerrado lleva [-] al final.
Las líneas en blanco y las que empiezan con # no cuentan. Al leerlo de nuevo, un marcador con el mismo título y la
misma página que uno de antes (o, si se corrigió el título, el siguiente de esa página) conserva su lugar en la
página y su estilo (negrita, cursiva, color)."""

from __future__ import annotations

from .interface import tr

INDENT = "  "  # (one level)
CLOSED = "[-]"
KEPT = ("to", "zoom", "bold", "italic", "color")  # (what a bookmark read again keeps of the one it was)


class BookmarkError(ValueError):
    pass


def header(name: str) -> str:
    return "\n".join([
        "# " + tr("Bookmarks of {name}, one per line: the title, | and the page.", name=name),
        "# " + tr("Two spaces of indent for each level; the page as the book prints it (its label), or @N for the "
                  "page N of the file; [-] at the end: closed."),
    ]) + "\n"


def _page_text(page: int, labels: list[str]) -> str:
    """Page PAGE (from 1) as the file writes it: its label if it has one that is no other page's, else @N."""
    if 1 <= page <= len(labels):
        label = labels[page - 1]
        if label and "|" not in label and labels.count(label) == 1 and not label.startswith("@"):
            return label
    return f"@{page}"


def dump(toc: list, labels: list[str], name: str = "") -> str:
    """The text of the outline TOC (as PyMuPDF's get_toc(simple=False) gives it), with LABELS the labels of the
    pages ('' where a page has none)."""
    lines = [header(name)] if name else []
    for entry in toc:
        level, title, page = entry[0], entry[1], entry[2]
        dest = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
        # (un título de varias líneas, o con la barra, en una sola línea que se pueda leer de vuelta)
        title = " ".join(str(title).split()).replace("|", "/")
        where = _page_text(page, labels) if page and page > 0 else "@0"
        closed = f" {CLOSED}" if dest.get("collapse") else ""
        lines.append(f"{INDENT * (level - 1)}{title} | {where}{closed}")
    return "\n".join(lines) + "\n"


def _page_of(where: str, labels: list[str], count: int, line: int) -> int:
    """The page (from 1) that WHERE names (see the module)."""
    if where.startswith("@"):
        try:
            page = int(where[1:])
        except ValueError:
            raise BookmarkError(tr("Line {line}: {page} is not a page", line=line, page=where)) from None
    elif where in labels:
        page = labels.index(where) + 1
    elif where.isdigit():
        page = int(where)
    else:
        raise BookmarkError(tr("Line {line}: no page has the label {page}", line=line, page=where))
    if not 1 <= page <= count:
        raise BookmarkError(tr("Line {line}: the document has no page {page}", line=line, page=page))
    return page


def parse(text: str, labels: list[str], count: int, old: list | None = None) -> list:
    """The outline that TEXT writes, as PyMuPDF's set_toc takes it. LABELS: the labels of the COUNT pages. OLD: the
    outline there was (get_toc(simple=False)), whose bookmarks keep their place and style where the title and the
    page are the same. A BookmarkError says the line that is wrong."""
    olds = [(" ".join(str(e[1]).split()), e[2], e[3]) for e in old or [] if len(e) > 3 and isinstance(e[3], dict)]
    used: set[int] = set()

    def former(title: str, page: int) -> dict:
        """The bookmark there was for this one: the same title and page; else the next unused on that page (a
        title corrected keeps its place)."""
        for same_title in (True, False):
            for i, (t, p, dest) in enumerate(olds):
                if i not in used and p == page and (t == title or not same_title):
                    used.add(i)
                    return dest
        return {}

    toc, previous = [], 0
    for number, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        body = raw.rstrip().expandtabs(len(INDENT))
        indent = len(body) - len(body.lstrip(" "))
        level = indent // len(INDENT) + 1
        if "|" not in body:
            raise BookmarkError(tr("Line {line}: the page is missing (write | and the page after the title)",
                                   line=number))
        title, _, where = body.strip().rpartition("|")
        title, where = title.strip(), where.strip()
        closed = where.endswith(CLOSED)
        if closed:
            where = where[:-len(CLOSED)].strip()
        if not title:
            raise BookmarkError(tr("Line {line}: the title is missing", line=number))
        if level > previous + 1:
            raise BookmarkError(tr("Line {line}: indented more than one level below the bookmark before it",
                                   line=number))
        page = _page_of(where, labels, count, number)
        # Del de antes, el lugar, el zoom y el estilo; siempre un salto a su página (1: LINK_GOTO), no a un
        # destino con nombre, que no sobrevive al escribirse de nuevo
        dest = {k: v for k, v in former(title, page).items() if k in KEPT}
        dest.update(kind=1, page=page - 1, collapse=closed)
        toc.append([level, title, page, dest])
        previous = level
    return toc
