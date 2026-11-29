"""Las tablas de las páginas, como texto con filas y columnas: halladas por PyMuPDF (Page.find_tables), primero
por sus líneas y, si no las tienen, por cómo se alinea el texto; el texto de cada celda leído de su caja (el que
da PyMuPDF pierde los espacios). Se copian como texto separado por tabuladores y como tabla HTML (Okular,
PDF4QT), o se exportan como CSV o Markdown (MuPDF)."""

from __future__ import annotations

import csv
import html
import io
from pathlib import Path

import pymupdf

from ..core.interface import tr

Table = list[list[str]]  # rows of cells, as text


class TableError(ValueError):
    pass


def _cells(page: pymupdf.Page, found) -> Table:
    """The rows of FOUND (a table of find_tables), each cell's text read from its box: the words whose middle is
    in it, in reading order (a clip took the tail of a letter of the row above); rows all empty left out."""
    words = page.get_text("words", sort=True)

    def text_in(box) -> str:
        if not box:
            return ""
        r = pymupdf.Rect(box)
        return " ".join(w[4] for w in words if r.contains(pymupdf.Point((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)))

    rows = []
    for row in found.rows:
        cells = [text_in(box) for box in row.cells]
        if any(cells):
            rows.append(cells)
    # (columnas vacías en todas las filas: restos de la búsqueda por el texto)
    if rows:
        keep = [c for c in range(max(map(len, rows))) if any(c < len(r) and r[c] for r in rows)]
        rows = [[r[c] if c < len(r) else "" for c in keep] for r in rows]
    return rows


def find(page: pymupdf.Page, clip=None) -> list[Table]:
    """The tables of PAGE (only within CLIP, x0 y0 x1 y1 as the page is shown, if given): by their rules first,
    else by the alignment of their text."""
    area = pymupdf.Rect(clip) if clip is not None else None
    out = []
    for strategy in ("lines", "text"):
        try:
            found = page.find_tables(clip=area, strategy=strategy) if area is not None \
                else page.find_tables(strategy=strategy)
        except (RuntimeError, ValueError):
            continue
        out = [t for t in (_cells(page, f) for f in found.tables) if len(t) > 1 or (t and len(t[0]) > 1)]
        # (por el texto, solo si las reglas no dieron nada: el PyMuPDF 1.28 de Fedora no halla por las reglas
        # una tabla sin ellas, como sí lo hace PyMuPDF 2; la prosa no la toma por tabla)
        if out:
            break
    return out


def to_tsv(table: Table) -> str:
    return "\n".join("\t".join(c.replace("\t", " ") for c in row) for row in table) + "\n"


def to_csv(table: Table) -> str:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(table)
    return out.getvalue()


def to_html(table: Table) -> str:
    """TABLE as an HTML table, its first row as the header."""
    if not table:
        return ""
    head = "".join(f"<th>{html.escape(c)}</th>" for c in table[0])
    body = "".join("<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>" for row in table[1:])
    return f"<table>\n<thead><tr>{head}</tr></thead>\n<tbody>{body}</tbody>\n</table>\n"


def to_markdown(table: Table) -> str:
    """TABLE as a Markdown table (a pipe in a cell escaped), its first row as the header."""
    if not table:
        return ""
    width = max(map(len, table))

    def line(row):
        cells = [c.replace("|", "\\|") for c in row] + [""] * (width - len(row))
        return "| " + " | ".join(cells) + " |"

    return "\n".join([line(table[0]), "|" + "---|" * width, *(line(r) for r in table[1:])]) + "\n"


def export(source: Path, target: Path, pages: list[int] | None = None, password: str = "") -> int:
    """Every table of PAGES (all if None) of SOURCE written to TARGET: a Markdown file (.md), each table under a
    line with its page; or a folder of CSV files, one for each table (NAME-pPAGE-N.csv). How many tables."""
    from ..core.pdfdoc import open_pdf

    doc = open_pdf(source, password, TableError, TableError)
    found: list[tuple[int, int, Table]] = []
    with doc:
        for n in (range(doc.page_count) if pages is None else pages):
            for i, table in enumerate(find(doc[n]), 1):
                found.append((n, i, table))
    try:
        if Path(target).suffix.lower() in (".md", ".markdown"):
            parts = [tr("Page {page}, table {number}", page=n + 1, number=i) + f"\n\n{to_markdown(t)}"
                     for n, i, t in found]
            Path(target).write_text("\n".join(parts), encoding="utf-8")
        else:
            folder = Path(target)
            folder.mkdir(parents=True, exist_ok=True)
            for n, i, table in found:
                (folder / f"{Path(source).stem}-p{n + 1}-{i}.csv").write_text(to_csv(table), encoding="utf-8")
    except OSError as e:
        raise TableError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    return len(found)
