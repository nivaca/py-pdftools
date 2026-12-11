"""Una copia para una pantalla pequeña (un teléfono, un lector de libros electrónicos), como la que hace KOReader:
el texto de cada página, en el orden de sus columnas (core/readingorder.py), compuesto de nuevo al ancho de la
pantalla, con letra mayor, sin márgenes, encabezados ni pies repetidos; los títulos, por su tamaño; las imágenes,
a lo ancho. Lo compone MuPDF (pymupdf.Story), así que la copia es texto de verdad, que se busca y se copia. Un
libro escaneado, sin texto, lo recompone k2pdfopt (el programa de KOReader), si está instalado; si no, se dice
que antes hay que leer su texto (OCR)."""

from __future__ import annotations

import html
import io
import os
import statistics
import subprocess
import tempfile
from pathlib import Path

import pymupdf

from ..core import progress as steps
from ..core import replacing
from ..core.interface import N_, tr
from ..core.readingorder import xy_cut

MM = 72 / 25.4
# The sizes offered: name, (width, height) in millimetres
SIZES = {"phone": (N_("Phone"), (68, 120)), "reader": (N_("E-reader, 6 inches"), (90, 122)),
         "tablet": (N_("Small tablet"), (120, 170)), "a6": (N_("A6"), (105, 148))}
MARGIN = 3 * MM
EDGE = 0.1  # (the share of a page, at its top and foot, where running heads and page numbers are)
ROMAN = set("ivxlcdm")


class ReflowError(ValueError):
    pass


def _has_text(doc: pymupdf.Document) -> bool:
    """Whether most pages of DOC have text (else it is a scan, without OCR)."""
    with_text = sum(1 for page in doc if page.get_text("text").strip())
    return with_text >= max(1, doc.page_count // 2)


def _repeated(doc: pymupdf.Document) -> set[str]:
    """The texts of the edges of the pages that come back on many of them: running heads, page numbers (with
    their digits taken out, so «12» and «13» are one)."""
    seen: dict[str, int] = {}
    for page in doc:
        h = page.rect.height
        for b in page.get_text("blocks"):
            if b[6] == 0 and (b[3] < h * EDGE or b[1] > h * (1 - EDGE)):
                key = "".join(c for c in b[4] if not c.isdigit()).strip().lower()
                seen[key] = seen.get(key, 0) + 1
    return {k for k, n in seen.items() if n >= max(3, doc.page_count // 3)}


def _paragraph(lines: list[str]) -> str:
    """The lines of a block as one paragraph: a word cut at the end of a line joined again."""
    out = ""
    for line in (l.strip() for l in lines):
        if not line:
            continue
        if out.endswith("-") and line[:1].islower():
            out = out[:-1] + line
        else:
            out = f"{out} {line}" if out else line
    return out


def to_html(doc: pymupdf.Document, archive: pymupdf.Archive) -> str:
    """DOC's text and pictures as HTML, page after page, in reading order; the pictures put in ARCHIVE."""
    sizes = [round(s["size"], 1) for page in doc for b in page.get_text("dict")["blocks"] if b["type"] == 0
             for line in b["lines"] for s in line["spans"] if s["text"].strip()]
    body = statistics.median(sizes) if sizes else 10.0
    repeated = _repeated(doc)
    parts = []
    for n, page in enumerate(doc):
        steps.report(n + 1, doc.page_count, tr("page {number}", number=n + 1))
        h = page.rect.height
        blocks = {i: b for i, b in enumerate(page.get_text("dict")["blocks"])}
        # The order, and what lies at the top or the foot, as the page is shown (turned, if it has /Rotate)
        turn = page.rotation_matrix
        boxes = {i: tuple((pymupdf.Rect(b["bbox"]) * turn).normalize()) for i, b in blocks.items()}
        order = xy_cut(boxes)
        for i in order:
            b = blocks[i]
            x0, y0, x1, y1 = boxes[i]
            if b["type"] == 1:  # (una imagen: a lo ancho de la pantalla, si no es una mota)
                if (x1 - x0) * (y1 - y0) < 400 or not b.get("image"):
                    continue
                name = f"p{n}-{i}.{b.get('ext', 'png')}"
                archive.add(b["image"], name)
                parts.append(f'<p class="pic"><img src="{name}"/></p>')
                continue
            lines = ["".join(s["text"] for s in line["spans"]) for line in b["lines"]]
            text = _paragraph(lines)
            if not text:
                continue
            at_edge = y1 < h * EDGE or y0 > h * (1 - EDGE)
            bare = text.strip().lower()
            if at_edge and (bare.isdigit() or (bare and set(bare) <= ROMAN)
                            or "".join(c for c in bare if not c.isdigit()).strip() in repeated):
                continue  # (un encabezado o un número de página, que vuelve en cada página)
            biggest = max((s["size"] for line in b["lines"] for s in line["spans"]), default=body)
            if biggest >= body * 1.25 and len(text) < 200:
                parts.append(f"<h2>{html.escape(text)}</h2>")
            elif parts and parts[-1].startswith("<p>") and text[:1].islower() \
                    and not parts[-1][:-4].rstrip().endswith((".", ":", ";", "!", "?", "»", '"')):
                # (un párrafo partido por el final de una página: una sola pieza otra vez)
                parts[-1] = parts[-1][:-4] + " " + html.escape(text) + "</p>"
            else:
                parts.append(f"<p>{html.escape(text)}</p>")
    return "\n".join(parts)


def reflow(source: Path, target: Path, size: str = "reader", font_size: float = 11.0, password: str = "") -> int:
    """SOURCE made a copy for a small screen of SIZE (see SIZES) with letters of FONT_SIZE points, saved as TARGET.
    How many pages it has."""
    if size not in SIZES:
        raise ReflowError(tr("Unknown size: {size}", size=size))
    try:
        doc = pymupdf.open(source)
    except (pymupdf.FileDataError, RuntimeError) as e:
        raise ReflowError(tr("{path} cannot be read as a PDF: {error}", path=source, error=e)) from None
    if doc.needs_pass and not doc.authenticate(password):
        raise ReflowError(tr("{path} is protected by a password", path=source))
    w, h = (v * MM for v in SIZES[size][1])
    with doc:
        if not _has_text(doc):
            return _k2pdfopt(source, target, w, h, password)
        archive = pymupdf.Archive()
        body = to_html(doc, archive)
    if not body.strip():
        raise ReflowError(tr("The document has no text to set again"))
    css = (f"* {{font-family: serif; font-size: {font_size}pt; line-height: 1.35;}} "
           f"p {{margin: 0 0 {font_size * 0.5}pt 0; text-align: left;}} "
           f"h2 {{font-size: {font_size * 1.3}pt; font-weight: bold; margin: {font_size}pt 0 {font_size * 0.5}pt 0;"
           f" text-align: left;}} p.pic {{text-align: center;}} img {{width: 100%;}}")
    story = pymupdf.Story(html=f"<body>{body}</body>", user_css=css, archive=archive)
    page_box = pymupdf.Rect(0, 0, w, h)
    where = page_box + (MARGIN, MARGIN, -MARGIN, -MARGIN)
    count = 0
    # En memoria: en Windows, el archivo de DocumentWriter seguía abierto tras close() y no se podía mover
    buffer = io.BytesIO()
    try:
        writer = pymupdf.DocumentWriter(buffer)
        more = True
        while more:
            device = writer.begin_page(page_box)
            more, _filled = story.place(where)
            story.draw(device)
            writer.end_page()
            count += 1
        writer.close()
    except (RuntimeError, ValueError, OSError) as e:
        raise ReflowError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    # Then a temporary file beside TARGET, put in its place at once
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(buffer.getvalue())
        replacing.replace(tmp, target)
    except OSError as e:
        Path(tmp).unlink(missing_ok=True)
        raise ReflowError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    return count


def _k2pdfopt(source: Path, target: Path, w: float, h: float, password: str) -> int:
    """A scanned book, its lines cut out and set again by k2pdfopt, at W × H points (as KOReader does)."""
    from ..core.programs import find

    program = find("k2pdfopt")
    if program is None:
        raise ReflowError(tr("The document is scanned, without text: read its text first (OCR), or install "
                             "k2pdfopt to set its lines again as pictures"))
    import pikepdf

    from ..core import plaincopy

    dpi = 167  # (la de un lector de 6 pulgadas)
    try:
        # Sin -pw: la contraseña se vería en la lista de procesos. k2pdfopt lee una copia ya descifrada,
        # privada, que se borra al terminar
        with plaincopy.plain(source, password, prefix="py-pdftools-reflow-") as given:
            cmd = [program, "-ui-", "-x", "-a-", "-w", str(round(w / 72 * dpi)), "-h", str(round(h / 72 * dpi)),
                   "-dpi", str(dpi), "-o", str(target), str(given)]
            done = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=3600)
    except pikepdf.PdfError as e:
        raise ReflowError(tr("{path} cannot be read as a PDF: {error}", path=source, error=e)) from None
    except (OSError, subprocess.SubprocessError) as e:
        raise ReflowError(tr("k2pdfopt could not be run: {error}", error=e)) from None
    if done.returncode != 0 or not target.is_file():
        raise ReflowError(tr("k2pdfopt failed: {error}", error=(done.stdout + done.stderr).strip()[-400:]))
    with pymupdf.open(target) as out:
        return out.page_count
