"""Ways of moving through the pages with the mouse and the keyboard (mixed into PageCanvas):

- Space held down turns any tool into Hand for a moment: dragging moves the pages; let go, the tool is back.
- The middle button scrolls by itself (autoscroll): pressed and let go, the pages run towards where the pointer
  goes, faster the farther it is from where it was pressed, until the next click; held down and dragged, only
  while it is held.
- (One page at a time, the wheel goes on to the next page past the end of one: see PageCanvas.wheelEvent.)
- Down a screen, Up a screen (Shift+Page Down, Shift+Page Up): the height of the view, less a share of it
  that stays in sight (Settings > Documents, OVERLAP), so the last lines read are still there.
- La rueda desplaza con suavidad (GLIDE, Configuración > Desplazamiento), y el zoom (Ctrl+rueda, Acercar,
  Alejar) se anima: unas pocas imágenes en las que la tarjeta gráfica, o el procesador, escala la imagen que ya
  hay; la nítida se pide al terminar. Configuración > Rendimiento puede apagarlo (SMOOTH).
- Configuración > Desplazamiento: la velocidad de la rueda y del panel táctil, la aceleración de la rueda
  cuando gira rápido (ACCELERATION), y la inercia del panel táctil: al levantar los dedos, las páginas siguen
  un poco y frenan solas (INERTIA)."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QCursor, QTransform
from PySide6.QtWidgets import QApplication, QGraphicsView

DEAD_ZONE = 8  # pixels around the place pressed where the autoscroll stands still
SPEED = 1 / 6  # (pixels scrolled at each step, for each pixel away from that place)
STEP_MS = 16
SMOOTH = True  # (zooming animated: Settings > Performance, see performance.py)
GLIDE = True  # (the wheel, and Down a screen, glide instead of jumping: Settings > Scrolling, smooth_wheel)
# How long a step of the zoom takes: 160 ms with OutCubic did a third of the step in the first frame, and looked
# like a jump; 220 ms with OutSine spreads it over some 14 frames, none above about a tenth of it
ZOOM_MS = 220
SCROLL_MS = 140  # how long a turn of the wheel takes to scroll (Settings > Scrolling: glide_ms)
WHEEL_SPEED = 1.0  # (how far a turn of the wheel scrolls, times the usual: wheel_speed)
TOUCHPAD_SPEED = 1.0  # (how far a touchpad scrolls, times the fingers' movement: touchpad_speed)
# La aceleración de la rueda (wheel_accel): cuántas veces más lejos va un paso cuando la rueda gira deprisa
ACCELERATIONS = {"off": 1.0, "some": 2.0, "more": 4.0}
ACCELERATION = 1.0
FAST_MS = 120  # (two notches closer than this: the wheel turns fast)
FAST_NOTCHES = 6  # (notches in a row until the whole acceleration is reached)
INERTIA = False  # (the touchpad goes on after the fingers leave it, slowing down: touchpad_inertia)
INERTIA_TAU = 325.0  # ms: the speed falls to a third in about this time (as on phones)
INERTIA_SAMPLE_MS = 80  # (the fingers' speed: their movement in the last moments before they left)
INERTIA_MIN = 0.25  # (pixels per ms: slower than this, no glide after the fingers)
# 5 % to 10000 %, for every zoom (set_zoom too): so deep, only the part in view is drawn, in tiles (see canvas.py)
MIN_ZOOM, MAX_ZOOM = 0.05, 100
MAX_OVERLAP = 50  # (per cent of the view kept in sight by Down a screen: more would hardly move)


class ScrollingMixin:
    """(Mixed into PageCanvas: it uses its mode and its scroll bars.)"""

    def _init_scrolling(self):
        self._space_mode: str | None = None  # (the tool to come back to, while Space is held)
        self._auto_origin: QPointF | None = None  # (where the middle button was pressed: autoscroll on)
        self._auto_held = False  # (the middle button dragged: the autoscroll ends when it is let go)
        self._auto_timer = QTimer(self, interval=STEP_MS)
        self._auto_timer.timeout.connect(self._auto_step)
        # El zoom animado: de la escala de ahora a la buscada, alrededor de un punto de la vista que no se mueve
        self._zoom_anim = QVariantAnimation(self)
        self._zoom_anim.setDuration(ZOOM_MS)
        self._zoom_anim.setEasingCurve(QEasingCurve.Type.OutSine)  # (empieza enseguida, y frena sin saltos)
        # (Qt da None como valor si el inicio y el fin coinciden: se pasa por alto)
        self._zoom_anim.valueChanged.connect(
            lambda z: None if z is None else self._zoom_about(float(z), self._zoom_point, self._zoom_spot))
        self._zoom_anim.finished.connect(self._zoom_done)
        self._zoom_point = QPointF()
        # (lo que está bajo ese punto, en la escena, fijado al empezar: recalcularlo en cada cuadro sumaba los
        # redondeos de las barras, unos píxeles al final)
        self._zoom_spot = QPointF()
        # (the scroll of the wheel: towards a goal that each further turn moves on)
        self._scroll_anim = QVariantAnimation(self)
        self._scroll_anim.setDuration(SCROLL_MS)
        self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_anim.valueChanged.connect(
            lambda v: None if v is None else self.verticalScrollBar().setValue(round(float(v))))
        self.verticalScrollBar().sliderPressed.connect(self._scroll_anim.stop)
        # La rueda que gira deprisa: cuándo fue la última muesca, y cuántas seguidas
        self._notch_at = 0.0
        self._notches = 0
        # (la inercia del panel táctil: lo movido hace poco, y la velocidad que queda, en píxeles por ms)
        self._pad_moves: list[tuple[float, float, float]] = []
        self._fling_speed = [0.0, 0.0]
        self._fling_rest = [0.0, 0.0]
        self._fling_at = 0.0
        self._fling = QTimer(self, interval=STEP_MS)
        self._fling.timeout.connect(self._fling_step)
        self.verticalScrollBar().sliderPressed.connect(self._fling.stop)

    # ----------------------------------------------------------------- zoom and wheel, animated

    def _animating(self, animation: QVariantAnimation) -> bool:
        return animation.state() == QVariantAnimation.State.Running

    def zoom_smoothly(self, factor: float, point: QPointF | None = None):
        """Zoom by FACTOR about POINT of the view (its centre, if None), which stays where it is: animated if
        the settings say so, else at once. A step asked while another runs goes on from where that one goes."""
        start = float(self._zoom_anim.endValue()) if self._animating(self._zoom_anim) else self.zoom()
        goal = max(MIN_ZOOM, min(start * factor, MAX_ZOOM))
        # Ya en el zoom más alto (o el más bajo): nada que animar
        if abs(goal - self.zoom()) < 1e-9 and not self._animating(self._zoom_anim):
            return
        self._zoom_point = QPointF(self.viewport().rect().center()) if point is None else QPointF(point)
        self._zoom_spot = self.mapToScene(self._zoom_point.toPoint())
        self._zoom_anim.stop()
        if not SMOOTH or not self.isVisible():
            self._zoom_about(goal, self._zoom_point, self._zoom_spot)
            self._zoom_done()
            return
        self._zoom_anim.setStartValue(self.zoom())
        self._zoom_anim.setEndValue(goal)
        self._zoom_anim.start()

    def pinch(self, factor: float, point: QPointF) -> None:
        """One step of a pinch (a touchpad's or a touch screen's): the zoom times FACTOR about POINT of the view, at
        once, without the animation of the wheel, so that the page follows the fingers."""
        if factor <= 0 or getattr(self, "doc", None) is None:
            return
        self.stop_animations()
        goal = max(MIN_ZOOM, min(self.zoom() * factor, MAX_ZOOM))
        self._zoom_about(goal, QPointF(point))

    def _zoom_about(self, z: float, point: QPointF, spot: QPointF | None = None):
        """The scale Z, with what is at POINT of the view left there (SPOT, in the scene, if known)."""
        spot = self.mapToScene(point.toPoint()) if spot is None else spot
        anchor = self.transformationAnchor()
        # (sin ancla: Qt no mueve la vista por su cuenta; se mueve abajo, para que SPOT siga bajo POINT)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setTransform(QTransform.fromScale(z, z))
        moved = self.mapFromScene(spot) - point.toPoint()
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() + moved.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() + moved.y())
        self.setTransformationAnchor(anchor)
        self.fit = ""
        self.render_timer.start()  # (the sharp rendering, once the zoom stands still)
        self.zoom_changed.emit(z)
        self._rezoom_icons()

    def _zoom_done(self):
        self.render_timer.start()
        self.zoom_changed.emit(self.zoom())
        self._rezoom_icons()

    def stop_animations(self):
        """End the animations at once, where they were going (before a zoom or a jump of the program)."""
        if self._animating(self._zoom_anim):
            goal = float(self._zoom_anim.endValue())
            self._zoom_anim.stop()
            self._zoom_about(goal, self._zoom_point, self._zoom_spot)
            self._zoom_done()
        if self._animating(self._scroll_anim):
            goal = round(float(self._scroll_anim.endValue()))
            self._scroll_anim.stop()
            self.verticalScrollBar().setValue(goal)
        self._fling.stop()  # (the touchpad's glide stops where it is)

    @staticmethod
    def from_touchpad(event) -> bool:
        """Whether a wheel event comes from a touchpad (or a touch surface), not from a mouse wheel. Both may
        carry pixels: on Wayland, Qt gives a notch of the wheel the desktop's pixels too (some 15), and taking
        those for a touchpad's left the wheel's speed unused. A touchpad's events have a phase (begin, update,
        end) or come from the system; a notch of the wheel has neither."""
        if event.pixelDelta().isNull():
            return False
        return (event.phase() != Qt.ScrollPhase.NoScrollPhase
                or event.source() == Qt.MouseEventSource.MouseEventSynthesizedBySystem)

    def scroll_smoothly(self, event) -> bool:
        """A turn of the wheel (not of a touchpad, which already scrolls by pixels) scrolls with an animation,
        as far as it would at once; whether it was taken."""
        dy = event.angleDelta().y()
        if not dy or self.from_touchpad(event) or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        bar = self.verticalScrollBar()
        self._fling.stop()
        # (lo mismo que la barra haría sola: líneas de la rueda por el paso de la barra, por cada 120 de giro; por
        # la velocidad de Configuración > Desplazamiento, y más lejos si la rueda gira deprisa)
        step = bar.singleStep() * QApplication.wheelScrollLines() * -dy / 120 * WHEEL_SPEED * self._speeding(dy)
        if not GLIDE or not self.isVisible():  # (sin animación: de una vez, pero a la misma velocidad)
            bar.setValue(round(max(bar.minimum(), min(bar.value() + step, bar.maximum()))))
            return True
        start = float(self._scroll_anim.endValue()) if self._animating(self._scroll_anim) else bar.value()
        goal = max(bar.minimum(), min(start + step, bar.maximum()))
        self._scroll_anim.stop()
        self._scroll_anim.setDuration(SCROLL_MS)
        if round(goal) == bar.value():
            return True
        self._scroll_anim.setStartValue(float(bar.value()))
        self._scroll_anim.setEndValue(float(goal))
        self._scroll_anim.start()
        return True

    def _speeding(self, dy: int) -> float:
        """How many times farther this turn goes: 1 if the wheel turns slowly (or the acceleration is off),
        up to ACCELERATION after FAST_NOTCHES quick notches the same way."""
        now = time.monotonic() * 1000
        quick = now - self._notch_at < FAST_MS and (dy > 0) == (self.__dict__.get("_notch_up", dy > 0))
        self._notch_at, self._notch_up = now, dy > 0
        # Se cuenta por el giro (120 = una muesca), no por eventos: una rueda de alta resolución manda varios
        # trozos por muesca, y contarlos como muescas aceleraba aun girándola despacio
        self._notches = self._notches + abs(dy) / 120 if quick else 0
        if ACCELERATION <= 1:
            return 1.0
        # (crece poco a poco: una sola muesca rápida no salta)
        return 1 + (ACCELERATION - 1) * min(self._notches, FAST_NOTCHES) / FAST_NOTCHES

    def scroll_by_pixels(self, event) -> bool:
        """A touchpad's movement (pixels, not turns of a wheel) scrolls exactly as far as the fingers moved, both
        ways: Qt scrolls it by its angle instead, a step of the bar per twelfth of a turn, which went three times
        as far and in uneven jumps. Whether it was taken."""
        pixels = event.pixelDelta()
        # (la rueda del ratón trae píxeles también en Wayland: esa va por scroll_smoothly, con su velocidad)
        if not self.from_touchpad(event) or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        self._scroll_anim.stop()  # (a turn of the wheel still gliding gives way to the fingers)
        self._fling.stop()
        # (por la velocidad de Configuración > Desplazamiento; lo que no llega a un píxel se guarda para el siguiente)
        rest = self.__dict__.setdefault("_pixel_rest", [0.0, 0.0])
        moved = [0.0, 0.0]
        for k, (bar, delta) in enumerate(((self.verticalScrollBar(), pixels.y()),
                                          (self.horizontalScrollBar(), pixels.x()))):
            if delta:
                moved[k] = -delta * TOUCHPAD_SPEED
                rest[k] += moved[k]
                whole = int(rest[k])
                rest[k] -= whole
                bar.setValue(bar.value() + whole)
        # Lo movido se recuerda un momento: con ello se mide la velocidad de los dedos al levantarlos
        now = time.monotonic() * 1000
        self._pad_moves = [m for m in self._pad_moves if now - m[0] <= INERTIA_SAMPLE_MS]
        self._pad_moves.append((now, moved[0], moved[1]))
        return True

    def touchpad_lifted(self, event) -> bool:
        """The fingers left the touchpad (the end of its scroll): with the inertia on, and the fingers moving
        fast enough, the pages go on at their speed and slow down by themselves. Whether it was taken."""
        if event.phase() == Qt.ScrollPhase.ScrollBegin:
            self._fling.stop()  # (fingers down again: the glide stops under them)
            self._pad_moves = []
            return False
        if event.phase() != Qt.ScrollPhase.ScrollEnd or not event.pixelDelta().isNull():
            return False
        now = time.monotonic() * 1000
        moves = [m for m in self._pad_moves if now - m[0] <= INERTIA_SAMPLE_MS]
        self._pad_moves = []
        if not INERTIA or len(moves) < 2:
            return True
        # (la velocidad: lo movido entre la primera muestra y ahora; al menos un cuadro, para no dividir por casi 0)
        span = max(now - moves[0][0], STEP_MS)
        speed = [sum(m[1] for m in moves) / span, sum(m[2] for m in moves) / span]
        if math.hypot(*speed) < INERTIA_MIN:
            return True
        self._fling_speed = speed
        self._fling_rest = [0.0, 0.0]
        self._fling_at = now
        self._fling.start()
        return True

    def _fling_step(self):
        """One frame of the touchpad's glide: as far as the speed goes in the time passed; the speed falls."""
        now = time.monotonic() * 1000
        dt = max(1.0, now - self._fling_at)
        self._fling_at = now
        stopped = True
        for k, bar in enumerate((self.verticalScrollBar(), self.horizontalScrollBar())):
            self._fling_rest[k] += self._fling_speed[k] * dt
            whole = int(self._fling_rest[k])
            self._fling_rest[k] -= whole
            before = bar.value()
            bar.setValue(before + whole)
            # Al llegar al final de la barra, ese sentido se para
            if whole and bar.value() == before:
                self._fling_speed[k] = 0.0
            self._fling_speed[k] *= math.exp(-dt / INERTIA_TAU)
            if abs(self._fling_speed[k]) >= 0.02:
                stopped = False
        if stopped:
            self._fling.stop()

    def scroll_screen(self, down: bool = True, overlap: int | None = None) -> bool:
        """Down (or up) the height of the view, less OVERLAP per cent of it (the setting, if None), which stays
        in sight; one page at a time, past the end of the page, the next one (its top), as the wheel does.
        Whether it moved."""
        if self.doc is None:
            return False
        if overlap is None:
            from ..core import config

            try:
                overlap = int(config.get("overlap"))
            except (TypeError, ValueError):
                overlap = 0
        overlap = max(0, min(overlap, MAX_OVERLAP))
        self.stop_animations()
        bar = self.verticalScrollBar()
        step = max(1, round(self.viewport().height() * (100 - overlap) / 100))
        if not self.continuous:
            # Sola una página: al final de ella, la siguiente desde arriba; al principio, la anterior desde abajo
            if down and bar.value() >= bar.maximum() and self.neighbour(self.page, 1) != self.row_of(self.page)[0]:
                self.go_to(self.neighbour(self.page, 1))
                bar.setValue(bar.minimum())
                return True
            if not down and bar.value() <= bar.minimum() and self.row_of(self.page)[0] > 0:
                self.go_to(self.neighbour(self.page, -1))
                bar.setValue(bar.maximum())
                return True
        goal = max(bar.minimum(), min(bar.value() + (step if down else -step), bar.maximum()))
        if goal == bar.value():
            return False
        if GLIDE and self.isVisible():
            # (animado como la rueda, hacia la misma meta)
            self._scroll_anim.setStartValue(float(bar.value()))
            self._scroll_anim.setEndValue(float(goal))
            self._scroll_anim.start()
        else:
            bar.setValue(goal)
        return True

    # ----------------------------------------------------------------- Space: Hand for a moment

    def space_pressed(self, event) -> bool:
        if event.key() != Qt.Key.Key_Space or event.modifiers() != Qt.KeyboardModifier.NoModifier:
            return False
        if event.isAutoRepeat():
            return self._space_mode is not None
        if self.doc is None or self._drag is not None or self.mode == "hand":
            return False
        self._space_mode = self.mode
        self.mode = "hand"
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.viewport().setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        return True

    def space_released(self, event) -> bool:
        if event.key() != Qt.Key.Key_Space or self._space_mode is None:
            return False
        if event.isAutoRepeat():
            return True
        self.mode, self._space_mode = self._space_mode, None
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.viewport().unsetCursor()
        return True

    # ----------------------------------------------------------------- the middle button: autoscroll

    def autoscroll_press(self, event) -> bool:
        """A press, while the autoscroll is on, ends it; one of the middle button starts it."""
        if self._auto_origin is not None:
            self.stop_autoscroll()
            return True
        if event.button() != Qt.MouseButton.MiddleButton or self.doc is None:
            return False
        self._auto_origin = event.position()
        self._auto_pointer = event.position()
        self._auto_held = False
        self.viewport().setCursor(QCursor(Qt.CursorShape.SizeAllCursor))
        self._auto_timer.start()
        return True

    def autoscroll_move(self, event) -> bool:
        if self._auto_origin is None:
            return False
        self._auto_pointer = event.position()
        if event.buttons() & Qt.MouseButton.MiddleButton and \
                (event.position() - self._auto_origin).manhattanLength() > DEAD_ZONE:
            self._auto_held = True
        return True

    def autoscroll_release(self, event) -> bool:
        if self._auto_origin is None:
            return False
        if event.button() == Qt.MouseButton.MiddleButton and self._auto_held:
            self.stop_autoscroll()
        return True

    def stop_autoscroll(self):
        self._auto_timer.stop()
        self._auto_origin = None
        self.viewport().unsetCursor()

    def _auto_step(self):
        if self._auto_origin is None:
            return
        d = self._auto_pointer - self._auto_origin
        for bar, offset in ((self.horizontalScrollBar(), d.x()), (self.verticalScrollBar(), d.y())):
            if abs(offset) > DEAD_ZONE:
                move = (abs(offset) - DEAD_ZONE) * SPEED
                bar.setValue(bar.value() + round(move if offset > 0 else -move))
