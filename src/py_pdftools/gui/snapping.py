"""Al dibujar, el punto se ajusta a lo que hay cerca, como en PDF4QT y Xournal++: las esquinas, los puntos medios
de los bordes y el centro de la página, de cada anotación y de cada imagen de la página. Lo hace la vista
(canvas.py) en _clamp, por donde pasa todo punto dibujado; Alt, mientras se dibuja, lo deja libre."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF

REACH = 8  # pixels of the screen: nearer than this, a point goes to the target


def points_of(rect) -> list[tuple[float, float]]:
    """The corners, the middles of the edges and the centre of RECT (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = rect
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    return [(x0, y0), (x1, y0), (x0, y1), (x1, y1), (xm, y0), (xm, y1), (x0, ym), (x1, ym), (xm, ym)]


def nearest(point: QPointF, targets, reach: float) -> QPointF | None:
    """The target nearest to POINT, if it is within REACH (in the same units); None if none is."""
    best, found = reach, None
    for x, y in targets:
        d = math.hypot(point.x() - x, point.y() - y)
        if d <= best:
            best, found = d, QPointF(x, y)
    return found
