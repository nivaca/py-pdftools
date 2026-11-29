"""La barra de lectura, como la de Skim: una franja sobre una línea del texto (o unas pocas), que se baja y se
sube con las flechas para no perder el renglón; al pasar la última de una página, sigue en la primera de la
siguiente, y la vista la acompaña. Puede atenuar el resto de la página. Las líneas salen de las palabras de la
página: las de un mismo renglón (columnas, notas al margen) se juntan. (Mezclada en PageCanvas.)"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsPathItem, QGraphicsRectItem

MAX_LINES = 6  # (the most lines the bar may cover at once)
PAD = 1.5  # points above and below the line


def text_lines(words: list) -> list[tuple[float, float, float, float]]:
    """The lines of a page, from its words ((rect, block, line), as page_words gives them): (x0, y0, x1, y1) of
    each, top to bottom; those that share a height (across columns) made one."""
    lines: dict[tuple, list[float]] = {}
    for (x0, y0, x1, y1), block, line in ((w[0], w[1], w[2]) for w in words):
        r = lines.setdefault((block, line), [x0, y0, x1, y1])
        r[0], r[1], r[2], r[3] = min(r[0], x0), min(r[1], y0), max(r[2], x1), max(r[3], y1)
    out: list[list[float]] = []
    for r in sorted(lines.values(), key=lambda r: (r[1], r[0])):
        last = out[-1] if out else None
        # (se solapan en altura más de la mitad de la menor: el mismo renglón)
        if last is not None and min(last[3], r[3]) - max(last[1], r[1]) > 0.5 * min(last[3] - last[1], r[3] - r[1]):
            last[0], last[1], last[2], last[3] = min(last[0], r[0]), min(last[1], r[1]), max(last[2], r[2]), \
                max(last[3], r[3])
        else:
            out.append(list(r))
    return [tuple(r) for r in out]


class ReadingBarMixin:
    """(Mixed into PageCanvas: it uses its pages, page_words and scroll bars.)"""

    def _init_reading_bar(self):
        self.bar_on = False
        self.bar_lines = 1  # (how many lines it covers)
        self.bar_dim = False  # (the rest of the page dimmed)
        self.bar_at: tuple[int, int] | None = None  # (page, first line)
        self._bar_items: list = []

    def set_reading_bar(self, on: bool, lines: int | None = None, dim: bool | None = None):
        """The bar shown (ON) or taken away; LINES, DIM: as set_bar_look."""
        self.bar_on = on and self.doc is not None
        if lines is not None:
            self.bar_lines = max(1, min(int(lines), MAX_LINES))
        if dim is not None:
            self.bar_dim = bool(dim)
        if self.bar_on and self.bar_at is None:
            self.bar_at = self._first_line_in_view()
        self.draw_bar()

    def _first_line_in_view(self) -> tuple[int, int] | None:
        """The first line of the page shown below the top of the view."""
        if self.doc is None:
            return None
        n = self.page
        item = self.pages.get(n)
        top = item.mapFromScene(self.mapToScene(0, 0)).y() if item is not None else 0
        lines = text_lines(self.page_words(n))
        for i, line in enumerate(lines):
            if line[3] >= top:
                return n, i
        return (n, 0) if lines else self._next_with_lines(n, 1)

    def _next_with_lines(self, n: int, step: int) -> tuple[int, int] | None:
        """The first (or, going back, the last) line of the next page that has text, from N on."""
        count = self.doc.page_count if self.doc is not None else 0
        m = n + step
        while 0 <= m < count:
            lines = text_lines(self.page_words(m))
            if lines:
                return (m, 0) if step > 0 else (m, len(lines) - 1)
            m += step
        return None

    def move_bar(self, step: int) -> bool:
        """The bar a line down (STEP 1) or up (-1), on to the next page or back to the one before."""
        if not self.bar_on or self.bar_at is None:
            return False
        n, i = self.bar_at
        lines = text_lines(self.page_words(n))
        i += step * self.bar_lines if abs(step) == 1 else step
        if 0 <= i < len(lines):
            self.bar_at = (n, i)
        else:
            found = self._next_with_lines(n, 1 if i >= len(lines) else -1)
            if found is None:
                return False
            self.bar_at = found
        self.draw_bar(follow=True)
        return True

    def bar_rect(self) -> tuple[int, QRectF] | None:
        """(page, the band, in its points): the width of the page, the height of the lines it covers."""
        if self.bar_at is None or self.doc is None:
            return None
        n, i = self.bar_at
        lines = text_lines(self.page_words(n))
        if not lines:
            return None
        i = max(0, min(i, len(lines) - 1))
        chosen = lines[i:i + self.bar_lines]
        item = self.pages.get(n)
        width = item.rect().width() if item is not None else self.doc[n].rect.width
        y0, y1 = min(r[1] for r in chosen) - PAD, max(r[3] for r in chosen) + PAD
        return n, QRectF(0, y0, width, y1 - y0)

    def draw_bar(self, follow: bool = False):
        """The bar drawn where it is (FOLLOW: the view brought to it, if it is out of sight)."""
        for it in self._bar_items:
            if it.scene() is not None:
                it.scene().removeItem(it)
        self._bar_items = []
        found = self.bar_rect() if self.bar_on else None
        if found is None:
            return
        n, band = found
        page = self.pages.get(n)
        if page is None:
            if follow:
                self.go_to(n)
                page = self.pages.get(n)
            if page is None:
                return
        if self.bar_dim:
            # Todo lo demás de la página, en penumbra: un camino de la página con la franja recortada
            path = QPainterPath()
            path.addRect(page.rect())
            hole = QPainterPath()
            hole.addRect(band)
            item = QGraphicsPathItem(path.subtracted(hole), page)
            item.setBrush(QBrush(QColor(0, 0, 0, 90)))
            item.setPen(QPen(Qt.PenStyle.NoPen))
        else:
            item = QGraphicsRectItem(band, page)
            item.setBrush(QBrush(QColor(255, 230, 0, 70)))
            item.setPen(QPen(QColor(200, 160, 0, 160), 0))
        item.setZValue(3)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._bar_items.append(item)
        if follow:
            # (la vista sigue a la barra, con algo de aire por encima y por debajo)
            self.ensureVisible(page.mapRectToScene(band), 0, round(self.viewport().height() * 0.25))
