"""Las imágenes de un documento con su resolución tal como están puestas en la página (como -image-resolution de
cpdf): su página, su tamaño en píxeles, los puntos por pulgada a los que se imprimen (el ancho en píxeles entre el
ancho en pulgadas del lugar que ocupan) y su color. Antes de mandar un libro a la imprenta, dice qué figuras
saldrán borrosas."""

from __future__ import annotations

import dataclasses
import math

import pymupdf

LOW = 150  # dpi: below this a picture is marked (300 is the usual for print)


@dataclasses.dataclass(frozen=True)
class Picture:
    page: int  # (0-based)
    width: int  # pixels
    height: int
    dpi: float  # (the smaller of across and down, as placed)
    colour: str
    rect: tuple[float, float, float, float]  # (where it is on the page)


def pictures(doc: pymupdf.Document) -> list[Picture]:
    """Every picture of DOC, page by page, as each page places it (one picture used on several pages, or twice on
    one, is listed each time: its resolution may differ)."""
    found = []
    for page in doc:
        try:
            infos = page.get_image_info(xrefs=True)
        except (RuntimeError, ValueError):
            continue
        for info in infos:
            w, h = info.get("width") or 0, info.get("height") or 0
            a, b, c, d, _e, _f = info.get("transform") or (0, 0, 0, 0, 0, 0)
            # El lugar que ocupa, a lo ancho y a lo alto de la imagen (también girada): la matriz lleva el
            # cuadrado unidad a ese lugar
            across, down = math.hypot(a, b) / 72, math.hypot(c, d) / 72
            if not (w and h and across and down):
                continue
            dpi = min(w / across, h / down)
            colour = {1: "grey", 3: "RGB", 4: "CMYK"}.get(info.get("colorspace") or 0, "")
            found.append(Picture(page.number, w, h, round(dpi, 1), colour, tuple(info["bbox"])))
    return found
