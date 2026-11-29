"""Las fotos de páginas, enderezadas: se hallan las cuatro esquinas de la hoja (la región clara más grande sobre
un fondo más oscuro) y la foto se lleva a un rectángulo (Pixmap.warp de MuPDF), como en PDF4QT y PDFCraft. Las
esquinas pueden darse a mano (gui/corners_dialog.py). Se usa al hacer un PDF de imágenes (combine.from_images)."""

from __future__ import annotations

import io
import math
from pathlib import Path

import pymupdf

from ..core.interface import tr

Corners = tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]
SIDE = 400  # pixels: the longer side of the small copy in which the page is looked for
SMALLEST = 0.2  # (a page must cover at least this share of the photo)


class PerspectiveError(Exception):
    pass


def _gray_small(image):
    """IMAGE (Pillow) in grey, its longer side SIDE; and the factor back to IMAGE's pixels."""
    gray = image.convert("L")
    factor = max(gray.size) / SIDE
    if factor > 1:
        gray = gray.resize((round(gray.width / factor), round(gray.height / factor)))
    else:
        factor = 1.0
    return gray, factor


def find_corners(image) -> Corners | None:
    """The corners of the page in IMAGE (Pillow), in its pixels: upper left, upper right, lower right, lower
    left; None if no page stands out from the background (or the page fills the photo already)."""
    from PIL import ImageFilter

    from ..core.ocr import otsu

    gray, factor = _gray_small(image)
    level = otsu(gray)
    # La hoja: lo claro; sin las manchas pequeñas (un reflejo, una letra), ni los huecos de las letras
    mask = gray.point(lambda v: 255 if v > level else 0)
    mask = mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.MaxFilter(5))
    w, h = mask.size
    data = mask.tobytes()
    points = [(i % w, i // w) for i in range(len(data)) if data[i]]
    if len(points) < SMALLEST * w * h or len(points) > 0.97 * w * h:
        return None
    # Las esquinas: los extremos en las dos diagonales
    ul = min(points, key=lambda p: p[0] + p[1])
    lr = max(points, key=lambda p: p[0] + p[1])
    ur = max(points, key=lambda p: p[0] - p[1])
    ll = min(points, key=lambda p: p[0] - p[1])
    corners = tuple((x * factor + factor / 2, y * factor + factor / 2) for x, y in (ul, ur, lr, ll))
    return corners if convex(corners) else None


def convex(corners: Corners) -> bool:
    """Whether the four CORNERS, in order around, make a convex shape (else no page can be flattened)."""
    signs = set()
    for i in range(4):
        (x0, y0), (x1, y1), (x2, y2) = corners[i], corners[(i + 1) % 4], corners[(i + 2) % 4]
        cross = (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
        if abs(cross) < 1e-6:
            return False
        signs.add(cross > 0)
    return len(signs) == 1


def flat_size(corners: Corners) -> tuple[int, int]:
    """The width and height of the page the CORNERS frame: the longer of each pair of opposite sides."""
    ul, ur, lr, ll = corners
    width = max(math.dist(ul, ur), math.dist(ll, lr))
    height = max(math.dist(ul, ll), math.dist(ur, lr))
    return max(1, round(width)), max(1, round(height))


def flatten(pix: pymupdf.Pixmap, corners: Corners) -> pymupdf.Pixmap:
    """The part of PIX within CORNERS, made a rectangle."""
    if not convex(corners):
        raise PerspectiveError(tr("The four corners don't make a page"))
    ul, ur, lr, ll = corners
    width, height = flat_size(corners)
    # (Pixmap.warp de PyMuPDF 1.26-2.1 pasa una lista donde MuPDF 1.26+ quiere un fz_quad: se llama a MuPDF)
    quad = pymupdf.mupdf.fz_make_quad(*ul, *ur, *ll, *lr)
    flat = pymupdf.Pixmap(pymupdf.mupdf.fz_warp_pixmap(pix.this, quad, width, height))
    # (el resultado trae canal alfa: fuera)
    return pymupdf.Pixmap(flat, 0) if flat.alpha else flat


def straightened(path: Path, corners: Corners | None = None) -> bytes | None:
    """The picture at PATH with its page flattened (at CORNERS, or where they are found), as a JPEG (a PNG if
    it has transparency); None if no page was found in it."""
    from PIL import Image

    try:
        image = Image.open(path)
        image.load()
    except OSError as e:
        raise PerspectiveError(tr("{path} cannot be read as a picture: {error}", path=path, error=e)) from None
    if corners is None:
        corners = find_corners(image)
        if corners is None:
            return None
    rgb = image.convert("RGB")
    pix = pymupdf.Pixmap(pymupdf.csRGB, rgb.width, rgb.height, rgb.tobytes(), 0)
    flat = flatten(pix, corners)
    # (con la resolución de la foto: el PDF la usa para el tamaño de la página)
    dpi = image.info.get("dpi")
    if dpi:
        flat.set_dpi(round(dpi[0]), round(dpi[1]))
    out = io.BytesIO()
    Image.frombytes("RGB", (flat.width, flat.height), flat.samples).save(out, "JPEG", quality=90,
                                                                       dpi=dpi or (96, 96))
    return out.getvalue()
