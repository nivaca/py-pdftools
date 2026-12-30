"""El dedo en una pantalla táctil, como en Okular, GNOME Papers y Xournal++: un dedo desplaza las páginas, con
inercia (QScroller); un golpe rápido de lado pasa la página, cuando se ve una a la vez; y mientras el lápiz está
cerca de la pantalla, los toques no cuentan (la palma que se apoya al escribir no mueve nada). Solo el tacto: el
ratón sigue como estaba."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, QPointF
from PySide6.QtWidgets import QApplication, QScroller

SWIPE_MS = 600  # a swipe is quicker than this
SWIPE_SHARE = 0.25  # and goes at least this share of the width of the view sideways
LATER_MS = 1500  # the pen's filter is installed this long after the first window (see _Proximity.watch)


def is_swipe(dx: float, dy: float, ms: float, width: float) -> int:
    """+1 (to the left: the next page), -1 (to the right: the one before) or 0, for a stroke of a finger DX, DY
    long in MS milliseconds, on a view WIDTH wide."""
    if ms > SWIPE_MS or abs(dx) < max(80.0, SWIPE_SHARE * width) or abs(dy) > abs(dx) / 2:
        return 0
    return 1 if dx < 0 else -1


class Touch(QObject):
    """Touch on WINDOW's view of the pages."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.port = window.canvas.viewport()
        self.pen_near = False
        self._start: tuple[QPointF, float] | None = None
        QScroller.grabGesture(self.port, QScroller.ScrollerGestureType.TouchGesture)
        self.port.installEventFilter(self)
        _Proximity.watch(self)

    def eventFilter(self, obj, event):
        kind = event.type()
        if obj is self.port and kind in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd):
            if self.pen_near:  # (la palma, con el lápiz cerca: no cuenta)
                return True
            points = event.points()
            if kind == QEvent.Type.TouchBegin and len(points) == 1:
                self._start = (points[0].position(), time.monotonic())
            elif kind == QEvent.Type.TouchEnd and self._start is not None and len(points) == 1:
                start, when = self._start
                self._start = None
                moved = points[0].position() - start
                step = is_swipe(moved.x(), moved.y(), (time.monotonic() - when) * 1000, self.port.width())
                # (solo con una página a la vez: en la vista continua el dedo ya desplaza)
                if step and not self.window.canvas.continuous:
                    self.window.turn_page(step)
            elif len(points) != 1:
                self._start = None  # (two fingers: a pinch, not a swipe)
        return False

    def set_pen_near(self, near: bool):
        """(Told by _Proximity: see it.)"""
        self._pen(near)

    def _pen(self, near: bool):
        """The pen near the screen (or gone): the finger's scrolling off while it is, so the palm moves nothing."""
        if near == self.pen_near:
            return
        self.pen_near = near
        if near:
            QScroller.ungrabGesture(self.port)
        else:
            QScroller.grabGesture(self.port, QScroller.ScrollerGestureType.TouchGesture)


class _Proximity(QObject):
    """The pen near the screen or gone: Qt tells only the application. The program's own says it here (tell);
    another application (the tests') gets one filter, for every window."""

    _one = None

    def __init__(self):
        super().__init__(QApplication.instance())
        import weakref

        self.touches = weakref.WeakSet()

    @classmethod
    def watch(cls, touch: Touch):
        app = QApplication.instance()
        if app is None:
            return
        if cls._one is None:
            cls._one = cls()
            # La aplicación del programa (gui/application.py) avisa ella misma: sin filtro, que vería cada evento
            # de cada objeto. Con otra (la de los tests), el filtro, instalado un momento después: mientras se
            # construye la ventana son miles (unos 12 ms de arranque), y en ese segundo y medio nadie acerca el lápiz.
            if not getattr(app, "tells_proximity", False):
                from PySide6.QtCore import QTimer

                QTimer.singleShot(LATER_MS, cls._one._install)
        cls._one.touches.add(touch)

    @classmethod
    def tell(cls, near: bool):
        """The pen came near the screen (NEAR) or went away: said by the program's application."""
        if cls._one is not None:
            cls._one._near(near)

    def _install(self):
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (QEvent.Type.TabletEnterProximity, QEvent.Type.TabletLeaveProximity):
            self._near(kind == QEvent.Type.TabletEnterProximity)
        return False

    def _near(self, near: bool):
        for touch in list(self.touches):
            try:
                touch.set_pen_near(near)
            except RuntimeError:  # (its window is gone)
                pass
