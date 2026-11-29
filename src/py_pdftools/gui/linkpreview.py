"""La imagen de adonde va un enlace del documento, al dejar el puntero sobre él un momento: una nota al pie,
una figura, una entrada de la bibliografía, sin perder el sitio. Como en Evince, el lugar de destino queda a
un tercio de la altura; como en Skim, el ancho es el de la parte impresa de la página (sin sus márgenes
blancos), y la etiqueta de la página va en una esquina. Al salir del enlace, se va. Se apaga en
Configuración > Documentos."""

from __future__ import annotations

import pymupdf
from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QLabel

from ..core import config

WAIT_MS = 300  # (over a link this long before the picture shows: passing over one shows nothing)
WIDTH = 460  # pixels of the picture, across
SHARE = 0.4  # (at most this share of the height of the screen)
ABOVE = 0.3  # (the place gone to, at this share of the picture's height)


def enabled() -> bool:
    return bool(config.get("link_preview"))


def target_of(doc: pymupdf.Document, link: dict) -> tuple[int, float] | None:
    """(page, height on it, as it is shown) where LINK goes inside DOC; None if it goes out of it."""
    page = link.get("page", -1) if link.get("kind") in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) else -1
    if link.get("kind") == pymupdf.LINK_NAMED and page < 0 and link.get("nameddest"):
        try:
            found = doc.resolve_names().get(link["nameddest"], {})
        except (RuntimeError, ValueError, AttributeError):
            found = {}
        page = found.get("page", -1)
    if not isinstance(page, int) or not 0 <= page < doc.page_count:
        return None
    to = link.get("to")
    y = float(to.y) if isinstance(to, pymupdf.Point) else 0.0
    return page, max(0.0, min(y, doc[page].rect.height))


class LinkPreview(QLabel):
    """The picture, in a window of its own beside the pointer, over CANVAS."""

    def __init__(self, canvas):
        # (una ventana propia, como una ayuda emergente, pero hija del lienzo: se va con él)
        super().__init__(canvas, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.canvas = canvas
        self.setStyleSheet("border: 1px solid palette(mid); background: white;")
        self.shown_for: tuple | None = None  # (page of the link, its rectangle): what the picture is of
        self.pending: tuple | None = None
        self.timer = QTimer(self, singleShot=True, interval=WAIT_MS)
        self.timer.timeout.connect(self._show_pending)

    def over(self, page: int, rect: tuple, link: dict, where: QPoint) -> bool:
        """The pointer is over LINK (at RECT of PAGE): the picture after a moment, if it goes inside the
        document. Whether it will show one."""
        if not enabled() or self.canvas.doc is None or target_of(self.canvas.doc, link) is None:
            self.leave()
            return False
        key = (page, tuple(rect))
        if key == self.shown_for and self.isVisible():
            return True
        self.hide()
        self.pending = (key, link, QPoint(where))
        self.timer.start()
        return True

    def watch(self, widget):
        """Go when the pointer leaves WIDGET (a list whose entries show it, as the bookmarks)."""
        if widget is not self.__dict__.get("_watched"):
            widget.installEventFilter(self)
            self._watched = widget

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent

        if event.type() in (QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            self.leave()
        return False

    def leave(self):
        self.timer.stop()
        self.pending = None
        self.shown_for = None
        self.hide()

    def _show_pending(self):
        if self.pending is None:
            return
        key, link, where = self.pending
        picture = self.picture(link)
        if picture is None:
            return
        self.setPixmap(picture)
        self.adjustSize()
        self.shown_for = key
        # Debajo del puntero, a la derecha; dentro de la pantalla (encima, si abajo no cabe)
        screen = (QApplication.screenAt(where) or QApplication.primaryScreen()).availableGeometry()
        x = min(max(where.x() + 12, screen.left()), screen.right() - self.width())
        y = where.y() + 18
        if y + self.height() > screen.bottom():
            y = where.y() - self.height() - 12
        self.move(x, max(screen.top(), y))
        self.show()

    def picture(self, link: dict, width: int = WIDTH) -> QPixmap | None:
        """The picture of where LINK goes: the printed width of its page, the place a third of the way down."""
        from .canvas import page_image

        doc = self.canvas.doc
        target = target_of(doc, link)
        if target is None:
            return None
        n, y = target
        page = doc[n]
        ink = self.canvas.ink_rect(n)
        # (el ancho de lo impreso, salvo una página en blanco: entonces la página entera)
        left, right = (ink.left(), ink.right()) if ink.width() > 20 else (0.0, page.rect.width)
        across = right - left
        scale = width / across * (self.devicePixelRatioF() or 1)
        screen = QApplication.primaryScreen()
        tall = min(page.rect.height, (screen.availableGeometry().height() * SHARE if screen else 400)
                   * across / width)
        top = max(0.0, min(y - tall * ABOVE, page.rect.height - tall))
        image = page_image(page, scale, clip=(left, top, right, top + tall), backend=self.canvas.backend)
        pix = QPixmap.fromImage(image)
        pix.setDevicePixelRatio(self.devicePixelRatioF() or 1)
        label = self.canvas.label_of(n) if callable(getattr(self.canvas, "label_of", None)) else str(n + 1)
        self._corner(pix, label)
        return pix

    @staticmethod
    def _corner(pix: QPixmap, label: str):
        # La etiqueta de la página, en la esquina de abajo a la derecha, sobre un fondo claro
        painter = QPainter(pix)
        font = QFont()
        font.setPointSizeF(9)
        painter.setFont(font)
        r = painter.fontMetrics().boundingRect(label).adjusted(-5, -2, 5, 2)
        size = pix.size() / (pix.devicePixelRatio() or 1)
        r.moveBottomRight(QPoint(size.width() - 4, size.height() - 4))
        painter.fillRect(QRectF(r), QColor(255, 255, 230, 230))
        painter.setPen(QColor(60, 60, 60))
        painter.drawText(QRectF(r), Qt.AlignmentFlag.AlignCenter, label)
        painter.end()
