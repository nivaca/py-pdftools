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
SCAN_SHARE = 0.85  # (a picture covering this share of a page with text is the scan under its OCR: left out)


class ReflowError(ValueError):
    pass


def _has_text(doc: pymupdf.Document) -> bool:
    """Whether most pages of DOC have text (else it is a scan, without OCR)."""
    with_text = sum(1 for page in doc if page.get_text("text").strip())
    return with_text >= max(1, doc.page_count // 2)


def _repeated(doc: pymupdf.Document) -> set[str]:
    """The texts of the edges of the pages that come back on many of them: running heads, page numbers (with
    their digits taken out, so “12” and “13” are one)."""
    seen: dict[str, int] = {}
    for page in doc:
        h, turn = page.rect.height, page.rotation_matrix
        for b in page.get_text("dict")["blocks"]:
            if b["type"] != 0:
                continue
            # Las mismas partes que lee to_html (ver _pieces), medidas en la página como se muestra: una página
            # girada tiene arriba otro borde del archivo
            for piece in _pieces(b, turn):
                _x0, y0, _x1, y1 = piece["bbox"]
                if y1 < h * EDGE or y0 > h * (1 - EDGE):
                    text = _paragraph(["".join(s["text"] for s in line) for line in piece["lines"]])
                    key = "".join(c for c in text if not c.isdigit()).strip().lower()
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


def _shown(bbox, turn: pymupdf.Matrix) -> tuple[float, float, float, float]:
    """BBOX, as MuPDF gives it, on the page as it is shown (TURN: its rotation_matrix)."""
    return tuple((pymupdf.Rect(bbox) * turn).normalize())


def _pieces(block: dict, turn: pymupdf.Matrix) -> list[dict]:
    """The text BLOCK (of get_text('dict')) as the parts to read one after the other: itself, or, when a blank band
    runs down all of it (a gutter: some programs write a page line across both its columns, and MuPDF then makes
    one block of each pair of lines), a part for each column. Each part: {'bbox', 'lines': [[spans]]}, on the page
    as shown."""
    segments = []  # (línea, sus spans, su caja): una línea se corta donde hay un hueco del ancho de un canal
    for n, line in enumerate(block["lines"]):
        spans = [dict(s, bbox=_shown(s["bbox"], turn)) for s in line["spans"]]
        if not spans:
            continue
        gutter = max(2 * (spans[0]["bbox"][3] - spans[0]["bbox"][1]), 8.0)
        run = [spans[0]]
        for s in spans[1:]:
            if s["bbox"][0] - run[-1]["bbox"][2] > gutter:
                segments.append((n, run))
                run = []
            run.append(s)
        segments.append((n, run))

    def box(spans):
        # (por las letras que se ven: los espacios del OCR, más altos que el texto, harían que las líneas se tocaran)
        seen = [s for s in spans if s["text"].strip()] or spans
        return (min(s["bbox"][0] for s in seen), min(s["bbox"][1] for s in seen),
                max(s["bbox"][2] for s in seen), max(s["bbox"][3] for s in seen))

    boxes = [box(run) for _, run in segments]
    if not boxes:
        return []
    heights = sorted(b[3] - b[1] for b in boxes)
    gutter = max(2 * heights[len(heights) // 2], 8.0)
    # Las columnas: los tramos a lo ancho que ocupan los segmentos, unidos salvo donde los separa un canal
    columns: list[list[float]] = []
    for x0, _y0, x1, _y1 in sorted(boxes):
        if columns and x0 - columns[-1][1] <= gutter:
            columns[-1][1] = max(columns[-1][1], x1)
        else:
            columns.append([x0, x1])
    out = []
    for c0, c1 in columns:
        lines: dict[int, list] = {}
        for (n, run), b in zip(segments, boxes):
            if c0 <= b[0] and b[2] <= c1:
                lines.setdefault(n, []).extend(run)
        spans = [s for run in lines.values() for s in run]
        out.append({"bbox": box(spans), "lines": list(lines.values())})
    return out


def to_html(doc: pymupdf.Document, archive: pymupdf.Archive) -> str:
    """DOC's text and pictures as HTML, page after page, in reading order; the pictures put in ARCHIVE."""
    sizes = [round(s["size"], 1) for page in doc for b in page.get_text("dict")["blocks"] if b["type"] == 0
             for line in b["lines"] for s in line["spans"] if s["text"].strip()]
    body = statistics.median(sizes) if sizes else 10.0
    repeated = _repeated(doc)
    parts = []
    for n, page in enumerate(doc):
        steps.report(n, doc.page_count, tr("page {number}", number=n + 1))
        h, area = page.rect.height, page.rect.width * page.rect.height
        # The order, and what lies at the top or the foot, as the page is shown (turned, if it has /Rotate); a text
        # block across two columns is read as one part for each (see _pieces)
        turn = page.rotation_matrix
        pieces: dict[str, dict] = {}
        found = page.get_text("dict")["blocks"]
        has_text = any(b["type"] == 0 for b in found)
        for i, b in enumerate(found):
            if b["type"] == 1:
                pieces[f"{i}"] = {"bbox": _shown(b["bbox"], turn), "image": b}
                continue
            for j, piece in enumerate(_pieces(b, turn)):
                pieces[f"{i}.{j}"] = piece
        for key in xy_cut({k: piece["bbox"] for k, piece in pieces.items()}):
            piece = pieces[key]
            x0, y0, x1, y1 = piece["bbox"]
            if "image" in piece:  # (una imagen: a lo ancho de la pantalla, si no es una mota)
                b = piece["image"]
                if (x1 - x0) * (y1 - y0) < 400 or not b.get("image"):
                    continue
                # Una imagen que cubre casi toda una página con texto es el escaneo mismo, bajo su OCR: el texto ya
                # está en la copia
                if has_text and (x1 - x0) * (y1 - y0) >= SCAN_SHARE * area:
                    continue
                name = f"p{n}-{key}.{b.get('ext', 'png')}"
                archive.add(b["image"], name)
                parts.append(f'<p class="pic"><img src="{name}"/></p>')
                continue
            lines = ["".join(s["text"] for s in line) for line in piece["lines"]]
            text = _paragraph(lines)
            if not text:
                continue
            at_edge = y1 < h * EDGE or y0 > h * (1 - EDGE)
            bare = text.strip().lower()
            if at_edge and (bare.isdigit() or (bare and set(bare) <= ROMAN)
                            or "".join(c for c in bare if not c.isdigit()).strip() in repeated):
                continue  # (un encabezado o un número de página, que vuelve en cada página)
            # (solo las letras que se ven: el OCR de ABBYY da a los espacios un cuerpo mucho mayor que el del texto)
            biggest = max((s["size"] for line in piece["lines"] for s in line if s["text"].strip()), default=body)
            if biggest >= body * 1.25 and len(text) < 200:
                parts.append(f"<h2>{html.escape(text)}</h2>")
            elif parts and parts[-1].startswith("<p>") and text[:1].islower() \
                    and not parts[-1][:-4].rstrip().endswith((".", ":", ";", "!", "?", "»", "”", '"')):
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
        # (leer las páginas, medido; componer las nuevas, cuyo número no se sabe hasta el final, no)
        steps.plan((tr("Reading the pages"), 3), (tr("Setting the text in pages"), 2))
        steps.step()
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
    steps.step(measured=False)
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
            steps.report(0, 0, tr("page {number}", number=count))  # (sin total: cuántas lleva)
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
