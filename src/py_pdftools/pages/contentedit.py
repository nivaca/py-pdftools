"""Cambiar el contenido mismo de una página (el modo Editar PDF): el texto de un bloque, otro texto nuevo, una
imagen nueva. El texto de un bloque se quita del contenido de la página con una censura que solo toca el texto
(las imágenes y los dibujos quedan), y el nuevo se escribe en su lugar con la composición de MuPDF
(Page.insert_htmlbox), del mismo tamaño y color, con la fuente del bloque si está en el archivo y tiene todas las
letras del texto nuevo; si no, MuPDF busca letra a letra otra parecida (con serifa, sin ella, de ancho fijo),
como se avisa. Todo es texto de verdad, que se busca y se copia. Estas funciones cambian un pymupdf.Document;
la ventana las hace pasos del historial (gui/editing.py)."""

from __future__ import annotations

import html
import re
import statistics
from dataclasses import dataclass

import pymupdf

from ..core.interface import tr

SERIF, MONO, BOLD, ITALIC = 4, 8, 16, 2  # (the flags of a span, as PyMuPDF gives them)
FAMILIES = ("sans-serif", "serif", "monospace")


class EditError(ValueError):
    pass


@dataclass
class Block:
    """A block of text of a page: its box (points, as the page is shown), its text (its lines one under the other),
    and how it looks: size, colour (0xRRGGBB), the name and the xref of its font, its family, bold, italic."""

    rect: tuple[float, float, float, float]
    text: str
    size: float
    colour: int
    font: str
    font_xref: int
    family: str
    bold: bool
    italic: bool
    align: str = "left"  # (justify, if its lines run to its right edge)
    leading: float = 1.18  # (the distance between its lines, in sizes of its letters)
    flowing: bool = False  # (a paragraph: its lines joined, to wrap again in its box; else each line kept)


def blocks(page: pymupdf.Page) -> list[Block]:
    """The blocks of text of PAGE."""
    fonts = {}
    for xref, _ext, _type, basefont, _name, _enc, *_ in page.get_fonts():
        # (sin el prefijo de un subconjunto, ABCDEF+: así lo nombra el texto)
        fonts.setdefault(basefont.split("+", 1)[-1], xref)
    out = []
    # (las ligaduras, como letras sueltas: «ﬀ», un solo carácter, no lo tiene la fuente y se perdía)
    flags = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES
    for b in page.get_text("dict", flags=flags)["blocks"]:
        if b.get("type") != 0:
            continue
        spans = [s for line in b["lines"] for s in line["spans"] if s["text"].strip()]
        if not spans:
            continue
        rows = [line for line in b["lines"] if "".join(s["text"] for s in line["spans"]).strip()]
        lines = ["".join(s["text"] for s in line["spans"]).strip() for line in rows]
        main = max(spans, key=lambda s: len(s["text"]))  # (the look of most of it)
        flags = main["flags"]
        family = "monospace" if flags & MONO else "serif" if flags & SERIF else "sans-serif"
        size = round(statistics.median(s["size"] for s in spans), 2)
        x0, _y0, x1, _y1 = b["bbox"]
        # Un párrafo: sus líneas, salvo la última, llegan casi al borde derecho (y si todas, justificado)
        full = [line["bbox"][2] >= x1 - 0.04 * (x1 - x0) for line in rows[:-1]]
        flowing = len(rows) >= 2 and sum(full) >= 0.6 * len(full)
        justified = len(rows) >= 3 and all(full)
        # (la distancia entre las líneas, medida: así el texto nuevo ocupa lo mismo que el viejo)
        steps = [rows[i + 1]["bbox"][3] - rows[i]["bbox"][3] for i in range(len(rows) - 1)
                 if rows[i + 1]["bbox"][3] > rows[i]["bbox"][3]]
        leading = round(statistics.median(steps) / size, 3) if steps and size else 1.18
        text = _joined(lines) if flowing else "\n".join(lines)
        out.append(Block(tuple(b["bbox"]), text, size, main["color"], main["font"], fonts.get(main["font"], 0),
                         family, bool(flags & BOLD), bool(flags & ITALIC), "justify" if justified else "left",
                         max(0.9, min(leading, 2.5)), flowing))
    return out


def _joined(lines: list[str]) -> str:
    """The lines of a paragraph as one: a word cut at the end of a line joined again."""
    out = ""
    for line in lines:
        if out.endswith("-") and line[:1].islower():
            out = out[:-1] + line
        else:
            out = f"{out} {line}" if out else line
    return out


def block_at(page: pymupdf.Page, x: float, y: float) -> Block | None:
    """The block of text under (X, Y), if any (a little room around each)."""
    for b in blocks(page):
        x0, y0, x1, y1 = b.rect
        if x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2:
            return b
    return None


def _font_buffer(doc: pymupdf.Document, xref: int, text: str) -> bytes | None:
    """The program of font XREF, if the file has it and it has a letter for every one of TEXT; else None."""
    if not xref:
        return None
    try:
        _name, ext, _kind, buffer = doc.extract_font(xref)
    except (RuntimeError, ValueError):
        return None
    if not buffer or ext in ("n/a", ""):
        return None
    try:
        font = pymupdf.Font(fontbuffer=buffer)
    except (RuntimeError, ValueError):
        return None
    # (los espacios aparte: muchos subconjuntos, y los de LaTeX, no tienen uno con anchura; ver write_text)
    if all(font.has_glyph(ord(c)) for c in set(text) if not c.isspace()):
        return buffer
    return None


def write_text(page: pymupdf.Page, rect, text: str, size: float, colour: int = 0, family: str = "sans-serif",
               bold: bool = False, italic: bool = False, align: str = "left", font: bytes | None = None,
               leading: float = 1.18, grow: bool = True) -> bool:
    """TEXT written into PAGE's content in RECT (points, as shown): SIZE, COLOUR, the FONT given (its program)
    or else a font of FAMILY. GROW: down the page if it doesn't fit (new text); else smaller, within RECT (text
    in place of a block: what follows it stays clear). Whether the page's own font was used."""
    archive = None
    faces = f"'{family}'" if family in FAMILIES else "sans-serif"
    css = "span.space {font-family: '" + family + "';} "
    spaceless = False
    if font:
        try:
            spaceless = pymupdf.Font(fontbuffer=font).glyph_advance(32) < 0.15
        except (RuntimeError, ValueError):
            spaceless = True
        archive = pymupdf.Archive()
        archive.add(font, "kept-font")
        css += "@font-face {font-family: kept; src: url(kept-font);} "
        faces = f"kept, {family}"
    css += (f"* {{font-family: {faces}; font-size: {size}pt; color: #{colour:06x}; line-height: {leading}; "
            f"text-align: {align}; font-weight: {'bold' if bold else 'normal'}; "
            f"font-style: {'italic' if italic else 'normal'}; margin: 0; padding: 0;}}")
    lines = [html.escape(line) for line in text.split("\n")]
    if font:
        # Las ligaduras (ff, fi, fl) que la composición forma con la fuente del archivo: en un subconjunto suelen
        # estar vacías, y «offer» salía «oer»; la segunda letra en un tramo aparte, de la misma fuente, no se une
        lines = [re.sub(r"f([fil])", r"f<span>\1</span>", line) for line in lines]
    if spaceless:  # (un espacio sin anchura en la fuente: cada espacio, de la otra fuente, en su lugar)
        lines = [line.replace(" ", '<span class="space"> </span>') for line in lines]
    body = "<br/>".join(lines)  # (each line break kept)
    box = pymupdf.Rect(rect)
    if not grow:  # (en su caja, más pequeño si hace falta)
        page.insert_htmlbox(box, f"<p>{body}</p>", css=css, archive=archive, scale_low=0)
        return font is not None
    # A su tamaño, aunque haya que alargar la caja hacia abajo; más pequeño solo si la página no deja sitio
    tall = pymupdf.Rect(box.x0, box.y0, box.x1, max(box.y1, page.rect.y1 - 4))
    spare, _scale = page.insert_htmlbox(tall, f"<p>{body}</p>", css=css, archive=archive, scale_low=1)
    if spare < 0:
        page.insert_htmlbox(tall, f"<p>{body}</p>", css=css, archive=archive, scale_low=0)
    return font is not None


def remove_text(page: pymupdf.Page, rect) -> None:
    """The text within RECT taken out of PAGE's content; its pictures, drawings and annotations stay."""
    page.add_redact_annot(pymupdf.Rect(rect))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)


def replace_block(doc: pymupdf.Document, number: int, block: Block, text: str, size: float | None = None,
                  colour: int | None = None, family: str | None = None, align: str = "",
                  bold: bool | None = None, italic: bool | None = None) -> bool:
    """BLOCK of page NUMBER with TEXT instead (empty: the block gone), in its look unless given. Whether its own
    font was kept (else another, of its family)."""
    page = doc[number]
    room = _room(page, block)  # (before taking the text away: the blocks around it are measured)
    remove_text(page, block.rect)
    if not text.strip():
        return True
    font = _font_buffer(doc, block.font_xref, text) if family in (None, block.family) else None
    return write_text(page, room, text, size or block.size, block.colour if colour is None else colour,
                      family or block.family, block.bold if bold is None else bold,
                      block.italic if italic is None else italic, align or block.align, font, block.leading,
                      grow=False)


def _room(page: pymupdf.Page, block: Block) -> tuple:
    """Where the new text of BLOCK may go: down to the next block below it (that shares some of its width), and,
    for a line on its own, across to the margin of the page; so it keeps its size and runs into nothing."""
    x0, y0, x1, y1 = block.rect
    margin = min(36.0, page.rect.width * 0.06)
    below = [b.rect[1] for b in blocks(page) if b.rect[1] >= y1 - 1 and b.rect[0] < x1 and b.rect[2] > x0
             and b.rect != block.rect]
    bottom = min(below, default=page.rect.y1 - margin) - 1
    right = x1 if block.flowing else max(x1, page.rect.x1 - margin)
    return (x0, y0, right, max(y1 + 1, bottom))


def add_text(doc: pymupdf.Document, number: int, rect, text: str, size: float = 11.0, colour: int = 0,
             family: str = "sans-serif", align: str = "left", bold: bool = False, italic: bool = False) -> None:
    """New TEXT in RECT of page NUMBER, part of its content."""
    if not text.strip():
        raise EditError(tr("There is no text to write"))
    write_text(doc[number], rect, text, size, colour, family, bold, italic, align)


def add_picture(doc: pymupdf.Document, number: int, x: float, y: float, data: bytes) -> tuple:
    """The picture DATA (PNG, JPEG...) on page NUMBER, its top left corner at (X, Y), at most half the page wide,
    its proportions kept. Its box."""
    try:
        pix = pymupdf.Pixmap(data)
    except Exception as e:  # noqa: BLE001 (MuPDF's own errors: not a picture it knows)
        raise EditError(tr("The picture cannot be read: {error}", error=e)) from None
    page = doc[number]
    w, h = pix.width * 0.75, pix.height * 0.75  # (at 96 dpi, as on a screen)
    f = min(1.0, page.rect.width / 2 / w, page.rect.height / 2 / h)
    w, h = w * f, h * f
    x = min(max(x, 0.0), page.rect.width - w)
    y = min(max(y, 0.0), page.rect.height - h)
    box = pymupdf.Rect(x, y, x + w, y + h)
    page.insert_image(box, stream=data)
    return tuple(box)
