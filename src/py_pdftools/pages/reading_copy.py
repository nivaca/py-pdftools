"""Una copia en colores de lectura (blanco sobre negro, amarillo sobre negro, un par propio), en el archivo mismo,
para lectores sin esos colores o para quien ve poco, como la de Stirling-PDF. No se reescriben los colores del
contenido, que tiene muchas formas de ponerlos: sobre cada página se ponen hasta tres rectángulos con modos de
fusión de PDF 1.4, sobre una hoja blanca puesta debajo. «Difference» con blanco invierte la página (el texto negro, blanco; el papel, negro);
«Multiply» con el color del texto tiñe lo claro; «Screen» con el color del papel aclara lo negro. El texto sigue
siendo texto. Las imágenes, si se pide, quedan fuera de los rectángulos (recortadas con la regla par-impar). Las
anotaciones, encima del contenido, conservan sus colores."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pikepdf
import pymupdf
from pikepdf import Dictionary, Name

from ..core import progress as steps
from ..core.interface import tr
from ..core.replacing import replace
from .stamps import matrix_text, number, shown_frame


class ReadingCopyError(ValueError):
    pass


def _rgb(colour: int) -> str:
    """'r g b' (0 to 1) of COLOUR (0xRRGGBB)."""
    return " ".join(number(((colour >> s) & 0xFF) / 255) for s in (16, 8, 0))


def _picture_boxes(doc: pymupdf.Document, n: int, height: float) -> list[tuple[float, float, float, float]]:
    """The boxes of the pictures of page N as it is shown, from its lower left corner (y up), as shown_frame's
    space."""
    out = []
    try:
        infos = doc[n].get_image_info()
    except (RuntimeError, ValueError):
        return out
    for info in infos:
        x0, y0, x1, y1 = info["bbox"]
        out.append((x0, height - y1, x1, height - y0))
    return out


def overlay(width: float, height: float, text: int, paper: int, holes=()) -> bytes:
    """What goes over a page WIDTH × HEIGHT (as shown) to put it in the colours TEXT on PAPER: the operators,
    with the names /RCDif, /RCMul and /RCScr of the states of fusion (see write). HOLES: boxes left as they are
    (the pictures)."""
    path = f"0 0 {number(width)} {number(height)} re"
    for x0, y0, x1, y1 in holes:
        path += f" {number(x0)} {number(y0)} {number(x1 - x0)} {number(y1 - y0)} re"
    fill = "f*" if holes else "f"  # (even-odd: the boxes of the pictures are holes)
    ops = [f"q /RCDif gs 1 1 1 rg {path} {fill} Q"]
    if text != 0xFFFFFF:  # (white text needs no tint)
        ops.append(f"q /RCMul gs {_rgb(text)} rg {path} {fill} Q")
    if paper != 0x000000:  # (a black paper needs no lifting)
        ops.append(f"q /RCScr gs {_rgb(paper)} rg {path} {fill} Q")
    return "\n".join(ops).encode()


def write(source: Path, target: Path, text: int, paper: int, spare_pictures: bool = False,
          password: str = "") -> int:
    """SOURCE saved as TARGET (which may be SOURCE) with TEXT on PAPER (0xRRGGBB), the pictures left as they are
    with SPARE_PICTURES. How many pages. Its protection, if it has one, is kept."""
    try:
        pdf = pikepdf.open(source, password=password)
    except pikepdf.PasswordError:
        raise ReadingCopyError(tr("{path} is protected by a password", path=source)) from None
    except (pikepdf.PdfError, OSError) as e:
        raise ReadingCopyError(tr("{path} cannot be read as a PDF: {error}", path=source, error=e)) from None
    doc = None
    if spare_pictures:
        doc = pymupdf.open(source)
        if doc.needs_pass:
            doc.authenticate(password)
    with pdf:
        states = {name: pdf.make_indirect(Dictionary(Type=Name.ExtGState, BM=Name(mode)))
                  for name, mode in (("/RCDif", "/Difference"), ("/RCMul", "/Multiply"), ("/RCScr", "/Screen"))}
        count = len(pdf.pages)
        steps.plan((tr("Pages"), 2), (tr("Writing the file"), 1))
        steps.step()
        for i, page in enumerate(pdf.pages):
            steps.report(i, count, tr("page {number}", number=i + 1))
            width, height, frame = shown_frame(page)
            holes = _picture_boxes(doc, i, height) if doc is not None else ()
            # (los estados, con nombres propios en los recursos de la página)
            resources = page.obj.get("/Resources")
            if resources is None:
                page.obj.Resources = Dictionary()
            names = {}
            for name, state in states.items():
                names[name] = str(page.add_resource(state, Name.ExtGState, prefix=name[1:]))
            body = overlay(width, height, text, paper, holes).decode()
            for name, given in names.items():
                body = body.replace(f"{name} gs", f"{given} gs")
            # Debajo, una hoja blanca: el papel de una página no es parte de su contenido, y sin ella la fusión
            # no tendría blanco que invertir. El contenido de antes, entre q y Q: lo que deje cambiado no toca
            # los rectángulos
            sheet = f"q {matrix_text(frame)} cm 1 1 1 rg 0 0 {number(width)} {number(height)} re f Q\nq\n"
            page.contents_add(pdf.make_stream(sheet.encode()), prepend=True)
            page.contents_add(pdf.make_stream(f"Q\nq {matrix_text(frame)} cm\n{body}\nQ\n".encode()))
        steps.step(measured=False)  # (pikepdf guarda sin decir cuánto lleva)
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
        os.close(fd)
        try:
            pdf.save(tmp, encryption=True if pdf.is_encrypted else None)
        except (pikepdf.PdfError, OSError) as e:
            Path(tmp).unlink(missing_ok=True)
            raise ReadingCopyError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    if doc is not None:
        doc.close()
    replace(tmp, target)  # (the usual permissions, not those of mkstemp)
    return count
