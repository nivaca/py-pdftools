"""El orden de lectura de una página en columnas, por el corte XY (como XYCutForBoundingBoxes de Okular): los
bloques de texto se parten una y otra vez por la franja en blanco más ancha, a lo ancho o a lo alto, y se leen de
arriba abajo y de izquierda a derecha. Así una página de dos columnas se lee columna tras columna, y un título que
las cruza, antes, aunque el archivo guarde su texto en otro orden. Dentro de cada bloque, las palabras siguen el
orden que tienen."""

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


def by_columns(words: list) -> list:
    """WORDS (as get_text('words') gives them: x0, y0, x1, y1, text, block, line, word) in the order of the XY
    cut of their runs (see runs); the words of each run in their order."""
    of = runs(words)
    boxes: dict[int, list[float]] = {}
    for (x0, y0, x1, y1, *_), r in zip(words, of):
        b = boxes.setdefault(r, [x0, y0, x1, y1])
        b[0], b[1], b[2], b[3] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)
    order = {r: i for i, r in enumerate(xy_cut({k: tuple(v) for k, v in boxes.items()}))}
    ranked = sorted(range(len(words)), key=lambda i: order[of[i]])  # (sorted keeps the order within a run)
    return [words[i] for i in ranked]
