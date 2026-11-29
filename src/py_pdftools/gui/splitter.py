"""El separador entre el panel de la izquierda (miniaturas, marcadores...) y las páginas: su asa lleva unos puntos
que la hacen ver, y el panel no se puede cerrar arrastrándola hasta el borde (se queda en su ancho mínimo). Un
ancho cero guardado por una versión anterior se devuelve a uno razonable (see unfold)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QSplitter, QSplitterHandle

DOTS = 5  # (the grip: dots down the middle of the handle)
DOT_GAP = 5  # pixels between two dots
FOLDED = 40  # pixels: a panel narrower than this was folded away, and is opened again
OPENED = 190  # pixels: the width it is opened to


class GripHandle(QSplitterHandle):
    """A handle with a grip of dots in its middle, so that it is seen (and can be found to drag)."""

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.palette().mid())
        cx, cy = self.width() / 2, self.height() / 2
        # (en vertical para un separador horizontal, y al revés)
        across = self.orientation() == Qt.Orientation.Horizontal
        for i in range(DOTS):
            off = (i - (DOTS - 1) / 2) * DOT_GAP
            p.drawEllipse(QPointF(cx, cy + off) if across else QPointF(cx + off, cy), 1.4, 1.4)
        p.end()


class GripSplitter(QSplitter):
    """A splitter whose panes can't be folded away by dragging, with a handle that can be seen."""

    def __init__(self, *args):
        super().__init__(*args)
        self.setChildrenCollapsible(False)
        self.setHandleWidth(max(self.handleWidth(), 7))

    def restoreState(self, state) -> bool:
        # (el estado guardado trae también si los paneles se pueden cerrar: se vuelve a impedir)
        done = super().restoreState(state)
        self.setChildrenCollapsible(False)
        return done

    def createHandle(self) -> QSplitterHandle:
        return GripHandle(self.orientation(), self)

    def unfold(self, index: int = 0) -> bool:
        """Pane INDEX opened again if it was folded away (a state kept by an older version, where dragging could
        fold it): whether it was."""
        sizes = self.sizes()
        if not 0 <= index < len(sizes) or sizes[index] >= FOLDED or not self.widget(index).isVisibleTo(self):
            return False
        total = sum(sizes)
        if total <= OPENED:
            return False
        # Lo que se le da sale del panel más ancho (el de las páginas, casi siempre)
        widest = max((i for i in range(len(sizes)) if i != index), key=lambda i: sizes[i])
        sizes[widest] -= OPENED - sizes[index]
        sizes[index] = OPENED
        self.setSizes(sizes)
        return True
