"""Una copia del documento con todos sus colores en gris, en RGB o en CMYK: el contenido de las páginas, sus
imágenes y sus degradados, por medio de MuPDF (Document.recolor, la idea de «mutool recolor»), y también los
colores de las anotaciones. Sirve para imprimir en blanco y negro, para tener un archivo más pequeño o para
preparar una copia CMYK.

El filtro de contenido de MuPDF, que hace el cambio, pierde un color dado con sc o scn sin un cs antes (legal:
al empezar una página el espacio es DeviceGray), y un relleno blanco salía negro. Por eso cada página empieza,
antes, con «/DeviceGray CS /DeviceGray cs», que no cambia nada de lo que dibuja."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

import pymupdf

from ..core import progress as steps  # (cuánto lleva: ver core/progress.py)
from ..core.interface import N_, tr
from ..core.pdfdoc import kept_encryption, open_pdf
from ..core.replacing import replace

# components: the name of the colours of the copy
SPACES = {1: N_("Grey"), 3: N_("RGB"), 4: N_("CMYK")}
SAVED = {1: N_("Saved {path}, in grey"), 3: N_("Saved {path}, in RGB"), 4: N_("Saved {path}, in CMYK")}


class RecolorError(Exception):
    pass


def _gray(rgb) -> float:
    # La luminancia de siempre (ITU-R 601), la que usa MuPDF para pasar a gris
    r, g, b = rgb
    return 0.30 * r + 0.59 * g + 0.11 * b


def _rgb(color) -> tuple[float, ...]:
    """COLOR (of 1, 3 or 4 components) as RGB."""
    if len(color) == 1:
        return (color[0],) * 3
    if len(color) == 4:
        c, m, y, k = color
        return tuple((1 - min(1.0, v + k)) for v in (c, m, y))
    return tuple(color)


def convert(color, components: int) -> tuple[float, ...]:
    """COLOR (a list of 1, 3 or 4 numbers) with COMPONENTS numbers: grey, RGB or CMYK."""
    rgb = _rgb(color)
    if components == 1:
        return (round(_gray(rgb), 4),)
    if components == 3:
        return tuple(round(v, 4) for v in rgb)
    # (de RGB a CMYK, la conversión sencilla: el negro aparte)
    k = 1 - max(rgb)
    if k >= 1:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(round((1 - v - k) / (1 - k), 4) for v in rgb) + (round(k, 4),)


def _prefix(doc: pymupdf.Document) -> None:
    """Each page begins by naming its colour space (see the module's text)."""
    for page in doc:
        contents = page.get_contents()
        if not contents:
            continue
        head = doc.get_new_xref()
        doc.update_object(head, "<<>>")
        doc.update_stream(head, b"/DeviceGray CS /DeviceGray cs\n")
        doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in [head, *contents]) + "]")


def _annotations(doc: pymupdf.Document, components: int) -> int:
    """The colours of the annotations (/C, /IC) made of COMPONENTS numbers; their looks MuPDF has already
    changed. How many annotations changed."""
    changed = 0
    for number in range(doc.page_count):
        # Los números de las anotaciones, leídos de /Annots tal cual: annots() y annot_xrefs() leen además su
        # nombre (/NM), y con un documento cifrado PyMuPDF falla a veces al decodificarlo
        kind, value = doc.xref_get_key(doc[number].xref, "Annots")
        if kind == "xref":
            kind, value = "array", doc.xref_object(int(value.split()[0]), compressed=True)
        if kind != "array":
            continue
        for xref in (int(x) for x in re.findall(r"(\d+) \d+ R", value)):
            for key in ("C", "IC"):
                kind, value = doc.xref_get_key(xref, key)
                if kind != "array":
                    continue
                try:
                    color = [float(v) for v in value.strip("[] ").split()]
                except ValueError:
                    continue
                if len(color) not in (1, 3, 4) or len(color) == components:
                    continue
                new = convert(color, components)
                doc.xref_set_key(xref, key, "[" + " ".join(f"{v:g}" for v in new) + "]")
                changed += 1
    return changed


# Medido con el manual, un libro escaneado y unas fotografías: una página, más las muestras de sus imágenes (tres por
# píxel en RGB), que se convierten
PAGE = 0.0035  # seconds
SAMPLE = 2.3e-9  # seconds


def _pages_time(doc: pymupdf.Document) -> float:
    """The seconds the pages of DOC should take to change colours: each page, and the samples of its pictures
    (as the pages list them, without decoding any)."""
    samples = 0
    for page in doc:
        try:
            samples += sum(i[2] * i[3] * {"DeviceGray": 1, "DeviceCMYK": 4}.get(i[5], 3)
                           for i in page.get_images(full=True))
        except (RuntimeError, ValueError):
            continue
    return steps.LEAST + doc.page_count * PAGE + samples * SAMPLE


def recolor(source: Path, target: Path, components: int = 1, password: str = "") -> None:
    """SOURCE saved as TARGET (which may be SOURCE) with its colours in grey (COMPONENTS 1), RGB (3) or CMYK (4):
    the pages, their pictures and the annotations."""
    if components not in SPACES:
        raise RecolorError(tr("Unknown colours: {components}", components=components))
    doc = open_pdf(source, password, RecolorError, RecolorError)
    with doc:
        # (antes de cambiar nada: si estaba protegido, la copia lo está igual)
        encryption = kept_encryption(doc)
        try:
            # Las páginas, una a una (como doc.recolor, pero contando: ver core/progress.py), y luego escribir
            steps.plan((tr("Pages"), _pages_time(doc)), (tr("Writing the file"), steps.writing(doc, thorough=False, raw=False)))
            steps.step()
            _prefix(doc)
            for n in range(doc.page_count):
                steps.report(n, doc.page_count, tr("page {number}", number=n + 1))
                doc.load_page(n).recolor(components)
            _annotations(doc, components)
            steps.step(measured=False)  # (MuPDF guarda sin decir cuánto lleva)
        except (RuntimeError, ValueError) as e:
            raise RecolorError(tr("The colours could not be changed: {error}", error=e)) from None
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
        os.close(fd)
        try:
            # (garbage: las imágenes de antes, ya sin usar, se quitan; sin clean, que filtraría otra vez)
            doc.save(tmp, garbage=3, deflate=True, encryption=encryption)
        except (RuntimeError, OSError) as e:
            Path(tmp).unlink(missing_ok=True)
            raise RecolorError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    replace(tmp, target)
