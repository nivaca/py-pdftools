"""El orden de lectura de una página en columnas, por el corte XY (como XYCutForBoundingBoxes de Okular): los
bloques de texto se parten una y otra vez por la franja en blanco más ancha, a lo ancho o a lo alto, y se leen de
arriba abajo y de izquierda a derecha. Así una página de dos columnas se lee columna tras columna, y un título que
las cruza, antes, aunque el archivo guarde su texto en otro orden. Dentro de cada bloque, las palabras siguen el
orden que tienen. Todo se mide en la página tal como se muestra: en una página girada (/Rotate), las cajas que da
MuPDF se giran antes con su rotation_matrix (ver shown)."""

from __future__ import annotations

MIN_GAP = 4.0  # points: a narrower blank band doesn't part two blocks


def _gaps(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The blank bands between SPANS ((start, end) on one axis), as (where it begins, how wide)."""
    out, reach = [], None
    for start, end in sorted(spans):
        if reach is not None and start - reach >= MIN_GAP:
            out.append((reach, start - reach))
        reach = end if reach is None else max(reach, end)
    return out


def xy_cut(boxes: dict) -> list:
    """The keys of BOXES ({key: (x0, y0, x1, y1)}) in reading order."""
    keys = list(boxes)
    if len(keys) <= 1:
        return keys
    across = _gaps([(boxes[k][1], boxes[k][3]) for k in keys])  # (bandas horizontales: arriba / abajo)
    down = _gaps([(boxes[k][0], boxes[k][2]) for k in keys])  # (bandas verticales: izquierda / derecha)
    best_across = max(across, key=lambda g: g[1], default=None)
    best_down = max(down, key=lambda g: g[1], default=None)
    if best_across is None and best_down is None:
        # (nada que cortar: de arriba abajo y de izquierda a derecha)
        return sorted(keys, key=lambda k: (round(boxes[k][1]), boxes[k][0]))
    # La franja más ancha manda; a igual anchura, la del medianil (las líneas de dos columnas suelen alinearse)
    if best_down is not None and (best_across is None or best_down[1] >= best_across[1]):
        cut = best_down[0] + best_down[1] / 2
        first = {k: b for k, b in boxes.items() if (b[0] + b[2]) / 2 < cut}
    else:
        cut = best_across[0] + best_across[1] / 2
        first = {k: b for k, b in boxes.items() if (b[1] + b[3]) / 2 < cut}
    rest = {k: b for k, b in boxes.items() if k not in first}
    if not first or not rest:
        return sorted(keys, key=lambda k: (round(boxes[k][1]), boxes[k][0]))
    return xy_cut(first) + xy_cut(rest)


def shown(words: list, turn=None) -> list:
    """WORDS (as get_text('words') gives them) with their rectangles as the page is shown: turned by TURN, the
    page's rotation_matrix (None, or a page not turned: as they are)."""
    if turn is None or (turn.a, turn.b, turn.c, turn.d) == (1, 0, 0, 1):
        return words
    out = []
    for x0, y0, x1, y1, *rest in words:
        # (las cuatro esquinas giradas: la caja que las contiene)
        xs = [turn.a * x + turn.c * y + turn.e for x in (x0, x1) for y in (y0, y1)]
        ys = [turn.b * x + turn.d * y + turn.f for x in (x0, x1) for y in (y0, y1)]
        out.append((min(xs), min(ys), max(xs), max(ys), *rest))
    return out


def runs(words: list) -> list[int]:
    """For each of WORDS, the run it belongs to: the words of a line, cut where two are far apart (a gutter is much
    wider than a space: more than twice the height of the line), so that a line written across two columns
    is two runs."""
    out, run, key, last = [], -1, None, None
    for x0, y0, x1, y1, _text, block, line, *_ in words:
        gap = x0 - last[2] if last is not None else 0.0
        if (block, line) != key or gap > max(2 * (y1 - y0), 8.0):
            run += 1
        out.append(run)
        key, last = (block, line), (x0, y0, x1, y1)
    return out


def by_columns(words: list, turn=None) -> list:
    """WORDS (as get_text('words') gives them: x0, y0, x1, y1, text, block, line, word) in the order of the XY
    cut of their runs (see runs); the words of each run in their order. TURN: the page's rotation_matrix, so
    that the columns are those of the page as shown (the words come back as they were given)."""
    seen = shown(words, turn)
    of = runs(seen)
    boxes: dict[int, list[float]] = {}
    for (x0, y0, x1, y1, *_), r in zip(seen, of):
        b = boxes.setdefault(r, [x0, y0, x1, y1])
        b[0], b[1], b[2], b[3] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)
    order = {r: i for i, r in enumerate(xy_cut({k: tuple(v) for k, v in boxes.items()}))}
    ranked = sorted(range(len(words)), key=lambda i: order[of[i]])  # (sorted keeps the order within a run)
    return [words[i] for i in ranked]


COLUMN_GAP = 10.0  # points: a vertical blank band at least this wide parts two columns


def regions(boxes: list) -> list[tuple[float, float, float, float]]:
    """The parts of a page read one after the other, for reading by columns: BOXES (the runs of its text, see
    runs) cut into columns where a vertical band is blank, and into bands across where something spans the
    columns (a title over them, a note under them); text without columns stays one part, its paragraphs
    together. In reading order: each band from the top, its columns from the left."""
    if not boxes:
        return []

    def around(group):
        return (min(b[0] for b in group), min(b[1] for b in group), max(b[2] for b in group), max(b[3] for b in group))

    def cut(group: list) -> list:
        down = [g for g in _gaps([(b[0], b[2]) for b in group]) if g[1] >= COLUMN_GAP]
        if down:  # (columns: from the widest gutter, each side cut again)
            start, width = max(down, key=lambda g: g[1])
            middle = start + width / 2
            left = [b for b in group if (b[0] + b[2]) / 2 < middle]
            right = [b for b in group if (b[0] + b[2]) / 2 >= middle]
            if left and right:
                return cut(left) + cut(right)
        across = _gaps([(b[1], b[3]) for b in group])
        if across:
            # Bandas a lo ancho: si alguna tiene columnas, cada una se corta aparte; si ninguna, todo es una parte
            edges = [start + width / 2 for start, width in sorted(across)]
            bands, lows = [], [float("-inf"), *edges]
            highs = [*edges, float("inf")]
            for low, high in zip(lows, highs):
                band = [b for b in group if low <= (b[1] + b[3]) / 2 < high]
                if band:
                    bands.append(band)
            if len(bands) > 1 and any(any(g[1] >= COLUMN_GAP for g in _gaps([(b[0], b[2]) for b in band]))
                                      for band in bands):
                # Las bandas seguidas de la misma clase se juntan (las líneas de unas columnas, los párrafos de una
                # nota a lo ancho); luego las de columnas se cortan juntas, y las otras son una parte cada tramo
                stretches, run, kind = [], [], None
                for band in bands:
                    cols = any(g[1] >= COLUMN_GAP for g in _gaps([(b[0], b[2]) for b in band]))
                    if run and cols != kind:
                        stretches.append((run, kind))
                        run = []
                    run, kind = run + band, cols
                stretches.append((run, kind))
                if len(stretches) > 1:  # (one stretch would be the group again: cutting it would never end)
                    out = []
                    for stretch, cols in stretches:
                        out += cut(stretch) if cols else [around(stretch)]
                    return out
        return [around(group)]

    return cut([tuple(b) for b in boxes])


def page_regions(words: list, turn=None) -> list[tuple[float, float, float, float]]:
    """The parts of a page to read one after the other (see regions), from its WORDS as get_text('words')
    gives them, as the page is shown (TURN: its rotation_matrix, see shown)."""
    words = shown(words, turn)
    of = runs(words)
    boxes: dict[int, list[float]] = {}
    for (x0, y0, x1, y1, *_), r in zip(words, of):
        b = boxes.setdefault(r, [x0, y0, x1, y1])
        b[0], b[1], b[2], b[3] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)
    return regions(list(boxes.values()))
