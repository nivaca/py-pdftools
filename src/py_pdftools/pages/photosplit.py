"""Las fotografías escaneadas juntas en una página (cuatro fotos, tarjetas o recortes sobre el cristal), cada una
por separado, como hace Stirling-PDF: se halla cada una como una mancha más oscura que el fondo claro del escáner,
se toma el rectángulo más pequeño que la contiene, girado como esté, y se endereza con pages/perspective.py.
Se trabaja sobre una rejilla pequeña de la página (unos 300 puntos en su lado mayor), donde buscar a mano
basta."""

from __future__ import annotations

import math

import pymupdf

from ..core.interface import tr
from .perspective import Corners, flatten

SIDE = 300  # cells along the longer side of the grid
DARKER = 28  # (levels of grey under the paper: darker than that is a photograph)
SMALLEST = 0.01  # (a part of the page smaller than this is a speck, not a photograph)


class SplitError(ValueError):
    pass


def _grid(pix: pymupdf.Pixmap):
    """PIX in grey on a grid of about SIDE cells, the dark spread a little (so that a light part of a photograph
    stays in it); and the factor back to PIX's pixels."""
    from PIL import Image, ImageFilter

    img = Image.frombuffer("RGB" if pix.n >= 3 else "L", (pix.width, pix.height), pix.samples,
                           "raw", "RGB" if pix.n >= 3 else "L", pix.stride, 1).convert("L")
    factor = max(img.width, img.height) / SIDE
    small = img.resize((max(1, round(img.width / factor)), max(1, round(img.height / factor))))
    return small.filter(ImageFilter.MinFilter(5)), factor


def _paper(small) -> int:
    """The grey of the scanner's paper: the light that most of the edge of the page has."""
    w, h = small.size
    edge = [small.getpixel((x, 0)) for x in range(w)] + [small.getpixel((x, h - 1)) for x in range(w)]
    edge += [small.getpixel((0, y)) for y in range(h)] + [small.getpixel((w - 1, y)) for y in range(h)]
    edge.sort()
    return edge[len(edge) // 2]


def _blobs(small, paper: int) -> list[list[tuple[int, int]]]:
    """The groups of cells darker than PAPER, each the cells that touch one another."""
    w, h = small.size
    data = small.load()
    dark = [[data[x, y] < paper - DARKER for x in range(w)] for y in range(h)]
    seen = [[False] * w for _ in range(h)]
    out = []
    for y in range(h):
        for x in range(w):
            if not dark[y][x] or seen[y][x]:
                continue
            group, todo = [], [(x, y)]
            seen[y][x] = True
            while todo:
                cx, cy = todo.pop()
                group.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < w and 0 <= ny < h and dark[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        todo.append((nx, ny))
            out.append(group)
    return out


def _hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The convex hull of POINTS (Andrew's monotone chain), counter-clockwise."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


SPREAD = 2  # cells the dark is spread by (MinFilter(5)), taken back off the rectangle


def _smallest_box(points: list[tuple[float, float]], inset: float = 0.0) -> Corners:
    """The rectangle of least area around POINTS, turned as an edge of their hull is (rotating calipers), INSET
    on each side: its corners, upper left, upper right, lower right, lower left."""
    hull = _hull(points)
    best = None
    for i in range(len(hull)):
        (x1, y1), (x2, y2) = hull[i], hull[(i + 1) % len(hull)]
        angle = math.atan2(y2 - y1, x2 - x1)
        c, s = math.cos(-angle), math.sin(-angle)
        turned = [(px * c - py * s, px * s + py * c) for px, py in hull]
        xs, ys = [p[0] for p in turned], [p[1] for p in turned]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if best is None or area < best[0]:
            best = (area, angle, min(xs), max(xs), min(ys), max(ys))
    _area, angle, x0, x1, y0, y1 = best
    if x1 - x0 > 2 * inset and y1 - y0 > 2 * inset:
        x0, x1, y0, y1 = x0 + inset, x1 - inset, y0 + inset, y1 - inset
    c, s = math.cos(angle), math.sin(angle)
    corners = [(x * c - y * s, x * s + y * c) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    # (en orden: la de arriba a la izquierda primero, y luego en el sentido de las agujas)
    cx, cy = sum(p[0] for p in corners) / 4, sum(p[1] for p in corners) / 4
    corners.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
    start = min(range(4), key=lambda k: corners[k][0] + corners[k][1])
    ordered = corners[start:] + corners[:start]
    return tuple(ordered)  # type: ignore[return-value]


def find_photos(pix: pymupdf.Pixmap) -> list[Corners]:
    """The corners of each photograph on PIX (in its pixels), from the top left to the bottom right."""
    small, factor = _grid(pix)
    paper = _paper(small)
    if paper < 128:  # (a dark background: not a scanner's glass with photographs on it)
        return []
    total = small.width * small.height
    found = []
    for group in _blobs(small, paper):
        if len(group) < SMALLEST * total:
            continue
        # (el borde de cada celda, no su centro: el rectángulo toma la celda entera)
        edge = [(x + dx, y + dy) for x, y in group for dx in (0, 1) for dy in (0, 1)]
        corners = _smallest_box(edge, SPREAD)
        found.append(tuple((px * factor, py * factor) for px, py in corners))
    found.sort(key=lambda c: (round(min(p[1] for p in c) / (pix.height / 6)), min(p[0] for p in c)))
    return found


def split_page(page: pymupdf.Page, dpi: int = 300) -> list[pymupdf.Pixmap]:
    """Each photograph on PAGE, straightened, drawn at DPI."""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return [flatten(pix, corners) for corners in find_photos(pix)]


def split_to_pdf(page: pymupdf.Page, dpi: int = 300) -> pymupdf.Document:
    """A new PDF with a page for each photograph on PAGE, each page the size of its photograph at DPI."""
    photos = split_page(page, dpi)
    if not photos:
        raise SplitError(tr("No photographs were found on the page (on a light background)"))
    out = pymupdf.open()
    for pix in photos:
        w, h = pix.width * 72 / dpi, pix.height * 72 / dpi
        new = out.new_page(width=w, height=h)
        new.insert_image(new.rect, stream=pix.tobytes("jpeg", jpg_quality=92))
    return out
