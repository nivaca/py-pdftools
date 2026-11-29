"""El separador entre el panel de la izquierda (miniaturas, marcadores...) y las páginas. El panel se puede cerrar
del todo arrastrando su borde; el asa se queda entonces en el borde de la ventana, más ancha y con una flecha, y
se vuelve a abrir con un clic en ella, arrastrándola o con un doble clic (que también lo cierra). Abierto, el asa
lleva unos puntos que la hacen ver.

Cerrado, el asa está en el borde mismo de la ventana, donde el gestor de ventanas (KWin) toma el ratón para
cambiar el tamaño de la ventana: por eso se ensancha, y basta un clic para abrir el panel."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter, QPolygonF
from PySide6.QtWidgets import QSplitter, QSplitterHandle

from ..core.interface import tr

DOTS = 5  # (the grip: dots down the middle of the handle)
DOT_GAP = 5  # pixels between two dots
FOLDED = 40  # pixels: a panel narrower than this counts as closed
OPENED = 190  # pixels: the width a closed panel is opened to, if it had none before
HANDLE = 8  # pixels: the width of the handle (Qt's is 1 to 5, hard to find at the edge of the window)
CLOSED_HANDLE = 16  # pixels: its width while a panel is closed (beyond the window manager's border at the edge)


class GripHandle(QSplitterHandle):
    """A handle that can be seen: dots in its middle, or, with the panel before it closed, an arrow that points
    to where it opens. A double click closes the panel, or opens it again."""

    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)
        self.setToolTip(tr("Drag to resize the panel; double-click to close or open it"))
        self._pressed = None

    def _closed(self) -> bool:
        s = self.splitter()
        i = s.indexOf(self)
        return i > 0 and s.sizes()[i - 1] < FOLDED

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.palette().mid() if not self._closed() else self.palette().highlight())
        cx, cy = self.width() / 2, self.height() / 2
        across = self.orientation() == Qt.Orientation.Horizontal
        if self._closed():
            # Una flecha hacia dentro: el panel cerrado está detrás de este borde
            h = 7.0
            tri = ([QPointF(cx - 2.5, cy - h), QPointF(cx + 2.5, cy), QPointF(cx - 2.5, cy + h)] if across
                   else [QPointF(cx - h, cy - 2.5), QPointF(cx, cy + 2.5), QPointF(cx + h, cy - 2.5)])
            p.drawPolygon(QPolygonF(tri))
        else:
            # (en vertical para un separador horizontal, y al revés)
            for i in range(DOTS):
                off = (i - (DOTS - 1) / 2) * DOT_GAP
                p.drawEllipse(QPointF(cx, cy + off) if across else QPointF(cx + off, cy), 1.4, 1.4)
        p.end()

    def mousePressEvent(self, event):
        self._pressed = event.position() if event.button() == Qt.MouseButton.LeftButton else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        pressed, self._pressed = getattr(self, "_pressed", None), None
        s = self.splitter()
        i = s.indexOf(self)
        # Un clic (sin arrastre) en el asa de un panel cerrado lo abre
        if (pressed is not None and i > 0 and self._closed()
                and (event.position() - pressed).manhattanLength() < 4):
            s.unfold(i - 1)
        s.fit_handles()

    def mouseDoubleClickEvent(self, event):
        s = self.splitter()
        i = s.indexOf(self)
        if i > 0 and event.button() == Qt.MouseButton.LeftButton:
            s.toggle(i - 1)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class GripSplitter(QSplitter):
    """A splitter whose panes can be closed by dragging, with a handle that can always be seen and found."""

    def __init__(self, *args):
        super().__init__(*args)
        self.setHandleWidth(max(self.handleWidth(), HANDLE))
        self._widths: dict[int, int] = {}  # (the width of each pane before it was closed: see toggle)
        # (repintar el asa al moverla: la flecha o los puntos según el panel quede abierto o cerrado)
        self.splitterMoved.connect(self._moved)

    def createHandle(self) -> QSplitterHandle:
        return GripHandle(self.orientation(), self)

    def _moved(self, *_):
        sizes = self.sizes()
        for i, size in enumerate(sizes):
            if size >= FOLDED:
                self._widths[i] = size
        for i in range(1, self.count()):
            self.handle(i).update()

    def setSizes(self, sizes):
        super().setSizes(sizes)
        self._moved()
        self.fit_handles()

    def restoreState(self, state) -> bool:
        done = super().restoreState(state)
        self.fit_handles()
        return done

    def fit_handles(self) -> None:
        """The handles wider while a pane is closed (see CLOSED_HANDLE); not during a drag, only after it."""
        for i in range(1, self.count()):
            h = self.handle(i)
            h.setToolTip(tr("Click or drag to open the panel") if h._closed()
                         else tr("Drag to resize the panel; double-click to close or open it"))
        closed = any(i > 0 and self.handle(i)._closed() for i in range(1, self.count()))
        width = CLOSED_HANDLE if closed else HANDLE
        if self.handleWidth() != width:
            self.setHandleWidth(width)

    def toggle(self, index: int) -> None:
        """Close pane INDEX, or open it again at the width it had (a double click on its handle)."""
        if not self.unfold(index):
            sizes = self.sizes()
            if sizes[index] >= FOLDED:
                self._widths[index] = sizes[index]
            other = next(i for i in range(len(sizes)) if i != index)
            sizes[other] += sizes[index]
            sizes[index] = 0
            super().setSizes(sizes)
            self._moved()
            self.fit_handles()

    def unfold(self, index: int = 0) -> bool:
        """Pane INDEX opened again (at the width it had, else OPENED) if it is closed: whether it was."""
        sizes = self.sizes()
        if not 0 <= index < len(sizes) or sizes[index] >= FOLDED or not self.widget(index).isVisibleTo(self):
            return False
        width = self._widths.get(index, OPENED)
        # (el asa vuelve a su ancho antes de repartir: si no, lo que deja libre iría en parte al panel)
        if not any(i > 0 and i - 1 != index and self.handle(i)._closed() for i in range(1, self.count())):
            self.setHandleWidth(HANDLE)
            sizes = self.sizes()
        total = sum(sizes)
        if total <= width:
            return False
        # Lo que se le da sale del panel más ancho (el de las páginas, casi siempre)
        widest = max((i for i in range(len(sizes)) if i != index), key=lambda i: sizes[i])
        sizes[widest] -= width - sizes[index]
        sizes[index] = width
        self.setSizes(sizes)
        return True
