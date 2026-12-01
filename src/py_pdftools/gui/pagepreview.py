"""Una página en pequeño en los diálogos que la cambian (Recortar, Otro PDF encima o debajo): cómo quedará antes
de aceptar. Recortar marca la caja y oscurece lo que se quita, y sus bordes se pueden arrastrar; Otro PDF muestra
la página ya con el otro encima o debajo."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

GRAB = 6  # pixels: how near an edge of the box the pointer takes it
SIZE = QSize(240, 320)  # the room of the preview


def page_picture(page, longest: int = 640) -> QImage:
    """PAGE (of PyMuPDF) drawn with its longest side LONGEST pixels, as a QImage of its own."""
    import pymupdf

    scale = longest / max(page.rect.width, page.rect.height)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    # (copy(): la imagen no debe apuntar a la memoria del pixmap, que se va)
    return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()


class PagePreview(QWidget):
    """A page fitted in its room; with a box (points of the page, as it is shown), what lies outside it darkened,
    and the box's edges dragged when EDITABLE (box_dragged, while they move)."""

    box_dragged = Signal(tuple)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image: QImage | None = None
        self.page_size = (1.0, 1.0)  # (points)
        self.box: tuple | None = None
        self.editable = False
        self.note = ""  # (a line under the page: what the preview leaves out, if anything)
        self._edge: str | None = None  # (the edge being dragged: left, right, top, bottom)
        self.setMinimumSize(SIZE)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def sizeHint(self) -> QSize:
        return SIZE

    def set_page(self, image: QImage | None, size: tuple[float, float]):
        self.image, self.page_size = image, size
        self.update()

    def set_box(self, box: tuple | None):
        self.box = box
        self.update()

    def set_note(self, note: str):
        self.note = note
        self.update()

    # ----------------------------------------------------------------- where things are

    def _page_rect(self) -> QRectF:
        """Where the page is drawn: fitted in the widget, in its middle (a line left below for the note)."""
        room = QRectF(self.rect()).adjusted(4, 4, -4, -(22 if self.note else 4))
        w, h = self.page_size
        f = min(room.width() / w, room.height() / h)
        return QRectF(room.center().x() - w * f / 2, room.center().y() - h * f / 2, w * f, h * f)

    def _scale(self) -> float:
        return self._page_rect().width() / self.page_size[0]

    def _box_rect(self) -> QRectF | None:
        if self.box is None:
            return None
        page, f = self._page_rect(), self._scale()
        x0, y0, x1, y1 = self.box
        return QRectF(page.x() + x0 * f, page.y() + y0 * f, (x1 - x0) * f, (y1 - y0) * f)

    def _edge_at(self, pos: QPointF) -> str | None:
        r = self._box_rect()
        if r is None or not self.editable:
            return None
        inside_y = r.top() - GRAB <= pos.y() <= r.bottom() + GRAB
        inside_x = r.left() - GRAB <= pos.x() <= r.right() + GRAB
        for name, near in (("left", abs(pos.x() - r.left()) <= GRAB and inside_y),
                           ("right", abs(pos.x() - r.right()) <= GRAB and inside_y),
                           ("top", abs(pos.y() - r.top()) <= GRAB and inside_x),
                           ("bottom", abs(pos.y() - r.bottom()) <= GRAB and inside_x)):
            if near:
                return name
        return None

    # ----------------------------------------------------------------- drawing

    def paintEvent(self, _event):
        p = QPainter(self)
        page = self._page_rect()
        if self.image is not None:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(page, self.image)
        else:
            p.fillRect(page, QColor("white"))
        p.setPen(QPen(self.palette().color(self.foregroundRole()), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(page)
        box = self._box_rect()
        if box is not None:
            # Lo que se quita, oscurecido: cuatro bandas alrededor de la caja
            shade = QColor(0, 0, 0, 110)
            for band in (QRectF(page.left(), page.top(), page.width(), box.top() - page.top()),
                         QRectF(page.left(), box.bottom(), page.width(), page.bottom() - box.bottom()),
                         QRectF(page.left(), box.top(), box.left() - page.left(), box.height()),
                         QRectF(box.right(), box.top(), page.right() - box.right(), box.height())):
                if band.width() > 0 and band.height() > 0:
                    p.fillRect(band, shade)
            pen = QPen(self.palette().color(self.palette().ColorRole.Highlight), 2)
            pen.setStyle(Qt.PenStyle.DashLine if not self.editable else Qt.PenStyle.SolidLine)
            p.setPen(pen)
            p.drawRect(box)
        if self.note:
            p.setPen(self.palette().color(self.palette().ColorRole.PlaceholderText))
            p.drawText(QRectF(0, self.height() - 20, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.note)
        p.end()

    # ----------------------------------------------------------------- dragging the edges

    def mousePressEvent(self, event):
        self._edge = self._edge_at(event.position())

    def mouseMoveEvent(self, event):
        if self._edge is None:
            edge = self._edge_at(event.position())
            shape = {"left": Qt.CursorShape.SizeHorCursor, "right": Qt.CursorShape.SizeHorCursor,
                     "top": Qt.CursorShape.SizeVerCursor, "bottom": Qt.CursorShape.SizeVerCursor}
            self.setCursor(shape.get(edge, Qt.CursorShape.ArrowCursor))
            return
        page, f = self._page_rect(), self._scale()
        w, h = self.page_size
        x = min(max((event.position().x() - page.x()) / f, 0.0), w)
        y = min(max((event.position().y() - page.y()) / f, 0.0), h)
        x0, y0, x1, y1 = self.box
        # (un borde no pasa del otro: queda al menos un punto de página)
        if self._edge == "left":
            x0 = min(x, x1 - 1)
        elif self._edge == "right":
            x1 = max(x, x0 + 1)
        elif self._edge == "top":
            y0 = min(y, y1 - 1)
        else:
            y1 = max(y, y0 + 1)
        self.box = (x0, y0, x1, y1)
        self.update()
        self.box_dragged.emit(self.box)

    def mouseReleaseEvent(self, _event):
        self._edge = None
