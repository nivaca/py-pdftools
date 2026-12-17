"""Marcas en la barra de desplazamiento donde la búsqueda halló algo, como en SumatraPDF: una raya fina por cada
sitio (las de la misma altura, una sola), y la del sitio que se muestra, más fuerte. Van en una capa transparente
sobre la barra, que deja pasar el ratón: la barra sigue siendo la de siempre, con lo que ya tiene conectado."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QStyleOptionSlider, QWidget

FOUND = QColor(230, 180, 0)  # (the places found)
CURRENT = QColor(230, 90, 0)  # (the one shown)
MARK = QColor(30, 120, 220)  # (the place marked: View > Go to > Mark this place)


class ScrollMarks(QWidget):
    """The layer of marks over CANVAS' vertical scroll bar."""

    def __init__(self, canvas):
        bar = canvas.verticalScrollBar()
        super().__init__(bar)
        self.canvas = canvas
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # (los clics, a la barra)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self._cache: tuple | None = None  # ((what they were made from), [(fraction, current)])
        self._follow = _Follow(self)
        bar.installEventFilter(self._follow)
        self.setGeometry(bar.rect())
        self.show()

    def fractions(self) -> list[tuple[float, bool]]:
        """Where the places found are, as fractions of the height of the whole layout (0 the top), and whether
        each is the one shown."""
        c = self.canvas
        rects_of, pages, current = c._found_of, c._found_pages, c._found_current
        scene = c.sceneRect()
        if rects_of is None or not pages or scene.height() <= 0:
            return []
        key = (id(rects_of), len(pages), current is not None and (current[0], len(current[1])), scene.height(),
               len(c.pages))
        if self._cache is not None and self._cache[0] == key:
            return self._cache[1]
        out = []
        for number in sorted(pages):
            item = c.pages.get(number)
            if item is None:
                continue
            try:
                rects = rects_of(number)
            except Exception:  # noqa: BLE001 (a page that can't be read: no mark)
                continue
            for r in rects:
                y = item.mapToScene(0, (r[1] + r[3]) / 2).y()
                out.append(((y - scene.top()) / scene.height(), False))
        if current is not None and current[0] in c.pages and current[1]:
            r = current[1][0]
            y = c.pages[current[0]].mapToScene(0, (r[1] + r[3]) / 2).y()
            out.append(((y - scene.top()) / scene.height(), True))
        self._cache = (key, out)
        return out

    def groove(self) -> QRectF:
        """Where the slider runs, in the bar (without its arrows)."""
        bar = self.parentWidget()
        opt = QStyleOptionSlider()
        bar.initStyleOption(opt)
        r = bar.style().subControlRect(QStyle.ComplexControl.CC_ScrollBar, opt,
                                       QStyle.SubControl.SC_ScrollBarGroove, bar)
        return QRectF(r)

    def mark_fraction(self) -> float | None:
        """Where the place marked is (Mark this place), as a fraction of the height of the layout; None if none."""
        c = self.canvas
        mark = getattr(c, "place_mark", None)
        scene = c.sceneRect()
        if mark is None or mark[0] not in c.pages or scene.height() <= 0:
            return None
        y = c.pages[mark[0]].mapToScene(0, mark[1]).y()
        return (y - scene.top()) / scene.height()

    def paintEvent(self, _event):
        marks = self.fractions()
        marked = self.mark_fraction()
        if not marks and marked is None:
            return
        groove = self.groove()
        p = QPainter(self)
        if marked is not None:
            # (una raya azul, a todo el ancho, debajo de las de la búsqueda)
            y = round(groove.top() + min(max(marked, 0.0), 1.0) * (groove.height() - 1))
            p.fillRect(QRectF(groove.left(), y - 1, groove.width(), 3), MARK)
        rows: dict[int, bool] = {}
        for fraction, current in marks:
            y = round(groove.top() + min(max(fraction, 0.0), 1.0) * (groove.height() - 1))
            rows[y] = rows.get(y, False) or current
        for y, current in rows.items():
            if not current:
                p.fillRect(QRectF(groove.left() + 1, y - 1, groove.width() - 2, 2), FOUND)
        for y, current in rows.items():
            if current:  # (encima de las demás)
                p.fillRect(QRectF(groove.left(), y - 2, groove.width(), 4), CURRENT)
        p.end()


class _Follow(QObject):
    """Keeps the layer the size of its bar."""

    def __init__(self, marks: ScrollMarks):
        super().__init__(marks)
        self.marks = marks

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            self.marks.setGeometry(obj.rect())
            self.marks.raise_()
        return False
