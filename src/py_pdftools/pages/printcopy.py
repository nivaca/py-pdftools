"""Una copia para imprimir (como varias órdenes de cpdf): con las cajas de cada página dibujadas (para revisar un
archivo para la imprenta), en borrador sin imágenes (cada una, un recuadro con una cruz: el texto se corrige en
papel sin imprimir figuras pesadas), con las líneas finas engrosadas a un ancho mínimo (las rayas de las tablas que
algunas impresoras pierden) y con el texto en negro (y, si se quiere, las líneas), para que las diapositivas de
texto gris o de color no salgan pálidas en una impresora en blanco y negro.

El texto y las líneas se cambian en el contenido de las páginas (y en el de los dibujos que reutilizan, sus Form
XObjects), operador por operador, con pikepdf; las imágenes y las cajas, con PyMuPDF. El archivo no cambia: se
escribe una copia."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pikepdf
import pymupdf

from ..core.interface import tr

# The colours of the boxes drawn (as Outline the page boxes shows them: gui/boxes.py), RGB 0-1
BOX_RGB = {"MediaBox": (0.47, 0.47, 0.47), "BleedBox": (0.82, 0.16, 0.63), "TrimBox": (0.08, 0.67, 0.75),
           "ArtBox": (0.59, 0.51, 0.08)}
FILL_COLOUR_OPS = {"g", "rg", "k", "sc", "scn", "cs"}
STROKE_COLOUR_OPS = {"G", "RG", "K", "SC", "SCN", "CS"}


class PrintCopyError(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Options:
    boxes: bool = False
    draft: bool = False
    min_line: float = 0.0  # points; 0: lines left as they are
    black_text: bool = False
    black_lines: bool = False


def _rewrite(ops: list, options: Options) -> tuple[list, bool]:
    """The operators OPS of a content stream with thin lines thickened and text (and lines) in black."""
    out, changed = [], False
    in_text = False
    fill_state: list = []  # (the colour operators of fills in effect outside text, to put back after it)
    stroke_state: list = []
    black_fill = [pikepdf.ContentStreamInstruction([0], pikepdf.Operator("g"))]
    black_stroke = [pikepdf.ContentStreamInstruction([0], pikepdf.Operator("G"))]
    for operands, operator in ops:
        op = str(operator)
        if options.min_line and op == "w" and operands and float(operands[0]) < options.min_line:
            out.append(pikepdf.ContentStreamInstruction([options.min_line], operator))
            changed = True
            continue
        if options.black_text and op == "BT":
            in_text = True
            out.append(pikepdf.ContentStreamInstruction(operands, operator))
            out += black_fill + black_stroke  # (la letra, rellena o contorneada, en negro)
            changed = True
            continue
        if options.black_text and op == "ET":
            in_text = False
            out.append(pikepdf.ContentStreamInstruction(operands, operator))
            # Después del texto, los colores que había fuera de él (el negro no debe seguir a los dibujos)
            out += fill_state or [pikepdf.ContentStreamInstruction([0], pikepdf.Operator("g"))]
            out += stroke_state or [pikepdf.ContentStreamInstruction([0], pikepdf.Operator("G"))]
            continue
        if in_text and op in FILL_COLOUR_OPS | STROKE_COLOUR_OPS:
            changed = True
            continue  # (un color dentro del texto: queda el negro)
        if op in FILL_COLOUR_OPS and not in_text:
            fill_state = ([] if op in ("g", "rg", "k", "cs") else fill_state) + \
                [pikepdf.ContentStreamInstruction(operands, operator)]
        if op in STROKE_COLOUR_OPS and not in_text:
            if options.black_lines:
                if op not in ("CS",):
                    out += black_stroke
                    changed = True
                continue
            stroke_state = ([] if op in ("G", "RG", "K", "CS") else stroke_state) + \
                [pikepdf.ContentStreamInstruction(operands, operator)]
        if op == "Q":
            fill_state, stroke_state = [], []  # (lo de antes de q vuelve: no se sabe ya cuál es)
        out.append(pikepdf.ContentStreamInstruction(operands, operator))
    return out, changed


def _forms(resources, seen: set) -> list:
    """The Form XObjects of RESOURCES (and of theirs), each once."""
    found = []
    xobjects = resources.get("/XObject") if resources is not None else None
    if not isinstance(xobjects, pikepdf.Dictionary):
        return found
    for _, obj in xobjects.items():
        if isinstance(obj, pikepdf.Stream) and obj.get("/Subtype") == "/Form" and obj.objgen not in seen:
            seen.add(obj.objgen)
            found.append(obj)
            found += _forms(obj.get("/Resources"), seen)
    return found


def _contents(pdf: pikepdf.Pdf, options: Options) -> int:
    """Thin lines and text colours changed in every page and form of PDF; how many streams changed."""
    changed = 0
    seen: set = set()
    for page in pdf.pages:
        ops, did = _rewrite(list(pikepdf.parse_content_stream(page)), options)
        if did:
            page.Contents = pdf.make_stream(pikepdf.unparse_content_stream(ops))
            changed += 1
        for form in _forms(page.obj.get("/Resources"), seen):
            ops, did = _rewrite(list(pikepdf.parse_content_stream(form)), options)
            if did:
                form.write(pikepdf.unparse_content_stream(ops))
                changed += 1
    return changed


def _boxes_and_pictures(doc: pymupdf.Document, options: Options) -> tuple[int, int]:
    """The boxes of each page drawn, and its pictures replaced by crossed boxes; how many of each."""
    boxes = pictures = 0
    done: set[int] = set()
    for page in doc:
        if options.draft:
            for info in page.get_image_info(xrefs=True):
                r = pymupdf.Rect(info["bbox"])
                if info.get("xref") and info["xref"] not in done:
                    page.delete_image(info["xref"])
                    done.add(info["xref"])
                if r.is_empty:
                    continue
                shape = page.new_shape()
                shape.draw_rect(r)
                shape.draw_line(r.tl, r.br)
                shape.draw_line(r.tr, r.bl)
                shape.finish(color=(0.4, 0.4, 0.4), width=0.8)
                shape.commit()
                pictures += 1
        if options.boxes:
            crop = page.cropbox
            for name, rgb in BOX_RGB.items():
                if name != "MediaBox" and doc.xref_get_key(page.xref, name)[0] == "null":
                    continue
                box = {"MediaBox": page.mediabox, "BleedBox": page.bleedbox, "TrimBox": page.trimbox,
                       "ArtBox": page.artbox}[name]
                if name == "MediaBox" and max(abs(a - b) for a, b in zip(box, crop)) < 0.5:
                    continue
                r = pymupdf.Rect(box.x0 - crop.x0, box.y0 - crop.y0, box.x1 - crop.x0, box.y1 - crop.y0)
                page.draw_rect(r, color=rgb, width=0.6, dashes="[2 2] 0")
                boxes += 1
    return boxes, pictures


def make(source: Path, target: Path, options: Options, password: str = "") -> dict[str, int]:
    """SOURCE as a copy for printing (see the module and Options), written as TARGET. Returns what was done:
    {'streams', 'boxes', 'pictures'}."""
    import tempfile

    if not (options.boxes or options.draft or options.min_line or options.black_text or options.black_lines):
        raise PrintCopyError(tr("Nothing to change: choose at least one thing"))
    try:
        with pikepdf.open(source, password=password) as pdf:
            streams = _contents(pdf, options)
            fd, middle = tempfile.mkstemp(suffix=".pdf")
            import os

            os.close(fd)
            pdf.save(middle)
        try:
            doc = pymupdf.open(middle)
            boxes, pictures = _boxes_and_pictures(doc, options)
            doc.save(target, garbage=3, deflate=True)
            doc.close()
        finally:
            Path(middle).unlink(missing_ok=True)
    except (OSError, pikepdf.PdfError, RuntimeError, ValueError) as e:
        raise PrintCopyError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    return {"streams": streams, "boxes": boxes, "pictures": pictures}
