"""La comparación visual de dos PDF: cada página de uno se dibuja junto a la del mismo número del otro, en gris y
a la misma escala, y se buscan los píxeles que no coinciden. Lo que difiere se da como rectángulos (en puntos de
la página), uniendo las celdas vecinas de una rejilla, para enmarcarlo; y una imagen superpuesta muestra el uno
en rojo y el otro en azul, en negro lo que tienen en común. No compara el texto (eso es Comparar con otra
versión, annotate/compare.py), sino lo que se ve: también las imágenes, los dibujos y la posición de cada cosa.

No usa numpy: los grises se comparan con Pillow (cada uno a pocos niveles, la diferencia, y la rejilla de celdas
reduciendo la imagen), y las celdas vecinas se unen por tramos de cada fila, no celda por celda."""

from __future__ import annotations

import re

import pymupdf

SCALE = 1.0  # (píxeles por punto al comparar: 72 ppp bastan para ver qué cambió, y es rápido)
CELL = 6  # (el lado de una celda de la rejilla, en píxeles: los cambios a menos de una celda se unen)
LEVEL = 48  # (cuánto deben diferir dos grises para contar: el suavizado de los bordes no es un cambio)
RED, BLUE = 0xE53935, 0x1E88E5  # (this document, and the other, in the overlay)
_DIFFERENT = re.compile(rb"[^\x00]+")

Rect = tuple[float, float, float, float]


def _gray(page: pymupdf.Page | None, width: int, height: int, scale: float) -> bytes:
    """PAGE rendered in grey at SCALE, on a white sheet of WIDTH x HEIGHT pixels (a missing page: all white)."""
    sheet = bytearray(b"\xff" * (width * height))
    if page is None:
        return bytes(sheet)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False)
    data, stride = pix.samples, pix.stride
    w, h = min(pix.width, width), min(pix.height, height)
    for y in range(h):
        sheet[y * width:y * width + w] = data[y * stride:y * stride + w]
    return bytes(sheet)


def _quantized(row: bytes) -> bytes:
    # (cada gris, a uno de pocos niveles: dos grises casi iguales quedan iguales)
    return row.translate(_LEVELS)


_LEVELS = bytes(min(255, (g // LEVEL) * LEVEL) for g in range(256))


def differences(page: pymupdf.Page | None, other: pymupdf.Page | None, scale: float = SCALE) -> list[Rect]:
    """Where PAGE and OTHER look different, as rectangles in points (of PAGE; both are laid from their top
    left corner); [] if they look the same. A page missing on one side differs wholly."""
    if page is None and other is None:
        return []
    rects = [p.rect for p in (page, other) if p is not None]
    width = max(round(r.width * scale) for r in rects)
    height = max(round(r.height * scale) for r in rects)
    if page is None or other is None:
        r = rects[0]
        return [(0.0, 0.0, r.width, r.height)]
    a = _gray(page, width, height, scale)
    b = _gray(other, width, height, scale)
    if a == b:
        return []
    columns, rows = (width + CELL - 1) // CELL, (height + CELL - 1) // CELL
    from PIL import Image, ImageChops

    # Cada gris, a uno de pocos niveles (dos casi iguales quedan iguales); lo que no es cero en la diferencia, cambió
    levels = list(_LEVELS)
    diff = ImageChops.difference(Image.frombytes("L", (width, height), a).point(levels),
                                 Image.frombytes("L", (width, height), b).point(levels))
    # (la rejilla: la imagen, completada hasta celdas enteras, reducida a una celda por píxel; reduce promedia, y
    # una celda con un solo píxel distinto no da cero)
    whole = Image.new("L", (columns * CELL, rows * CELL), 0)
    whole.paste(diff, (0, 0))
    grid = whole.reduce(CELL).tobytes()
    return [(x0 * CELL / scale, y0 * CELL / scale, min(x1 * CELL, width) / scale, min(y1 * CELL, height) / scale)
            for x0, y0, x1, y1 in _boxes(grid, columns, rows)]


def _boxes(grid: bytes, columns: int, rows: int) -> list[tuple[int, int, int, int]]:
    """The cells of GRID (a byte per cell, COLUMNS by ROWS; not zero: changed) in groups of neighbours (touching,
    also by a corner, or one cell apart), each as the box around it, in cells: (x0, y0, x1, y1), x1 and y1 past
    the last. By runs of each row, joined with those of the same row and of the two above."""
    runs: list[tuple[int, int, int]] = []  # (row, first, past the last)
    parent: list[int] = []

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i: int, j: int):
        i, j = find(i), find(j)
        if i != j:
            parent[j] = i

    by_row: list[list[int]] = []
    for y in range(rows):
        row = []
        for m in _DIFFERENT.finditer(grid, y * columns, (y + 1) * columns):
            row.append(len(runs))
            parent.append(len(runs))
            runs.append((y, m.start() - y * columns, m.end() - y * columns))
        # Two runs are neighbours if a cell of one is at most two cells from one of the other, in each direction
        for back in (1, 2):
            if y >= back:
                for i in row:
                    s, e = runs[i][1:]
                    for j in by_row[y - back]:
                        if runs[j][1] <= e + 1 and s <= runs[j][2] + 1:
                            join(i, j)
        for k in range(1, len(row)):
            if runs[row[k]][1] <= runs[row[k - 1]][2] + 1:
                join(row[k - 1], row[k])
        by_row.append(row)
    boxes: dict[int, tuple[int, int, int, int]] = {}
    for i, (y, s, e) in enumerate(runs):
        r = find(i)
        b = boxes.get(r)
        boxes[r] = (s, y, e, y + 1) if b is None else (min(b[0], s), min(b[1], y), max(b[2], e), max(b[3], y + 1))
    # (de arriba abajo, de izquierda a derecha; y, entre dos que empiezan en la misma celda, la menor primero)
    return sorted(boxes.values(), key=lambda b: (b[1], b[0], b[3], b[2]))


def tinted(page: pymupdf.Page | None, colour: int, scale: float) -> pymupdf.Pixmap | None:
    """PAGE rendered at SCALE with its black in COLOUR (and its white white), for the overlay."""
    if page is None:
        return None
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    pix.tint_with(colour, 0xFFFFFF)
    return pix


# ----------------------------------------------------------------- the pages paired, as PDF4QT's diff lines them up

def _signature(page: pymupdf.Page) -> str:
    """What a page is, to know it again in the other document: its words, or, without text (a scan), a coarse
    picture of it in a few greys."""
    words = " ".join(page.get_text().split())
    if words:
        return words
    pix = page.get_pixmap(matrix=pymupdf.Matrix(16 / max(page.rect.width, 1), 16 / max(page.rect.height, 1)),
                          colorspace=pymupdf.csGRAY, alpha=False)
    # (cuatro grises bastan: dos escaneos de la misma página dan casi lo mismo)
    return "\x00" + bytes(v // 64 + 48 for v in pix.samples).decode("ascii")


def pair_pages(doc: pymupdf.Document, other: pymupdf.Document) -> list[tuple[int | None, int | None]]:
    """The pages of DOC and of OTHER put side by side by what they have (difflib), so that a page added to
    one or taken out of the other doesn't make every later pair differ: (page of DOC, page of OTHER), 0-based,
    None where one has a page the other hasn't. Pages changed, but at the same place, are still paired."""
    import difflib

    mine = [_signature(doc[n]) for n in range(doc.page_count)]
    theirs = [_signature(other[n]) for n in range(other.page_count)]
    pairs: list[tuple[int | None, int | None]] = []
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, mine, theirs, autojunk=False).get_opcodes():
        if op == "equal":
            pairs += list(zip(range(a0, a1), range(b0, b1), strict=True))
        elif op == "delete":
            pairs += [(a, None) for a in range(a0, a1)]
        elif op == "insert":
            pairs += [(None, b) for b in range(b0, b1)]
        else:
            # Cambiadas en el mismo sitio: una con otra, mientras haya de las dos; las que sobran, solas
            both = min(a1 - a0, b1 - b0)
            pairs += list(zip(range(a0, a0 + both), range(b0, b0 + both), strict=True))
            pairs += [(a, None) for a in range(a0 + both, a1)] + [(None, b) for b in range(b0 + both, b1)]
    return pairs


def plain_pairs(doc: pymupdf.Document, other: pymupdf.Document) -> list[tuple[int | None, int | None]]:
    """Page N with page N, as far as each document goes."""
    return [(n if n < doc.page_count else None, n if n < other.page_count else None)
            for n in range(max(doc.page_count, other.page_count))]
