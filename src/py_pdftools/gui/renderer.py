"""Pages rendered in other processes, so that the window answers while they
are rendered (see rendering.py). There are two lanes: 'view' for the pages
shown and those next to them, 'thumbs' for the thumbnails; so a page asked
for never waits behind the thumbnails. Each lane has a few processes (its
slots), each rendering one page at a time; the lane keeps one queue, so a
request can go before the others (the page just asked for) and those no
longer wanted can be dropped (the pages next to one left behind).

A page that takes longer than LIMIT seconds, or that makes its process die,
is not tried again: its process is killed (or found dead) and replaced, and
those who asked for the page get a Skipped instead of a picture, which they
show as such. (The window must not render such a page itself: it would hang
or die with it.) If no process can be started at all, available() is False
and the window renders in its own process, as before.
"""

from __future__ import annotations

import multiprocessing
import os
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter

from ..core import rendering
from . import performance, reading
from ..core.interface import tr

# Global switch read by available(); tests set it to False to render synchronously in the window.
ENABLED = True  # (the tests turn it off: they want the page drawn at once)
LIMIT = 20.0  # seconds a page may take to render, before its process is killed and the page skipped
GRACE = 3.0  # seconds after the watchdog stopped a process: see _after_kill
# processes of each lane: two for the pages in view (the one in the middle and the next); for the
# thumbnails, more on a machine with more cores (each process holds its own copy of the documents)
WORKERS = {"view": 2, "thumbs": max(1, min(3, (os.cpu_count() or 2) // 4))}

# path, password, stamp (the file's time and size), and whether to render the pages without the
# annotations the window draws itself
# (and, if any were changed in the panel Layers, the layers shown or hidden: see core/rendering.apply_layers)
Source = tuple


class Skipped:
    """What a request gets instead of a picture when its page was skipped: it took too long, or its
    process died (REASON says which, for the user)."""

    def __init__(self, reason: str):
        self.reason = reason

    def __repr__(self):
        return f"Skipped({self.reason!r})"


class Slot:
    """One process of a lane, and what it is doing."""

    def __init__(self):
        self.pool: ProcessPoolExecutor | None = None
        self.ready = False  # (the process has started: see rendering.ready)
        self.busy: tuple | None = None  # the key being rendered
        self.started = 0.0  # (when it began: see LIMIT)
        self.killed = False  # (by the watchdog: its page took too long)
        self.killed_at = 0.0
        self.future = None  # (what it was last given: an answer of another is late, and is let go)


class Lane:
    # Los procesos se crean la primera vez que hacen falta: así no se lanza ninguno si nunca se usa.
    def __init__(self, workers: int):
        self.slots = [Slot() for _ in range(workers)]
        self.waiting: list[tuple] = []  # (key, arguments), in order
        # Varias peticiones de la misma imagen esperan una sola renderización y reciben todas el resultado.
        self.callbacks: dict[tuple, list[Callable]] = {}

    def rendering(self, key: tuple) -> bool:
        return any(s.busy == key for s in self.slots)


class Renderer(QObject):
    # Futures finish in a thread of the executor; the signal moves the result to the GUI thread,
    # where QImage and the callbacks are safe to use.
    _arrived = Signal(object)  # (lane, slot, key, future): from the executor's thread to the window's
    # the words of a page, read by the process that drew it: (path, stamp, page, words as get_text('words'))
    words_found = Signal(str, object, int, object)
    # the fingerprint of a page, worked out by the process that drew it: (path, stamp, page, its digest)
    print_found = Signal(str, object, int, object)

    def __init__(self):
        super().__init__()
        self.lanes: dict[str, Lane] = {}
        self.broken = False
        # pages skipped, (path, stamp, page) -> why: never tried again while the file is the same
        self.skipped: dict[tuple, str] = {}
        self._arrived.connect(self._deliver)
        # El vigilante mira cada medio segundo si algún proceso lleva demasiado tiempo con una página.
        self.watchdog = QTimer(self, interval=500)
        self.watchdog.timeout.connect(self._watch)

    def available(self) -> bool:
        return ENABLED and not self.broken

    def request(self, lane: str, source: Source, number: int, scale: float, callback: Callable,
                first: bool = False, clip: tuple | None = None, words: bool = False, backend: str = "mupdf",
                prints: bool = False, pictures: bool = True) -> None:
        """Render page NUMBER of SOURCE at SCALE (only CLIP of it, if given), and give CALLBACK the
        QImage (None if it couldn't be rendered there; a Skipped if the page is skipped).
        FIRST: before those waiting. WORDS: read its words too, given by words_found. BACKEND: the engine that
        draws it (see core/backends.py)."""
        ln = self.lanes.get(lane)
        if ln is None:
            ln = self.lanes[lane] = Lane(WORKERS.get(lane, 1))
        why = self.skipped.get((source[0], source[2], number))
        if why is not None:
            _call(callback, Skipped(why))
            return
        # La clave no lleva la contraseña: ruta, sello del archivo, página, escala, si van sin anotaciones
        # y el recorte. Si el archivo cambia en disco, el sello cambia y la clave también.
        # (reading colours: only for the pages in view, not the thumbnails)
        tint = reading.TINT if lane == "view" else None
        # (the sharpness of the text: also only in view)
        sharpness = reading.view_sharpness() if lane == "view" else reading.SHARPNESS["drawn"]
        layers = source[4] if len(source) > 4 else ()
        key = (source[0], source[2], number, scale, source[3], clip, performance.ANTIALIAS, tint, sharpness, words,
               backend, layers, prints, pictures)
        ln.callbacks.setdefault(key, []).append(callback)
        # Already being rendered: the callback is added and will get the same image.
        if ln.rendering(key):
            return
        # Una petición que ya esperaba se saca de la cola, para volver a ponerla delante o al final.
        entry = next((e for e in ln.waiting if e[0] == key), None)
        if entry is not None:
            ln.waiting.remove(entry)
        else:
            entry = (key, (source[0], source[1], source[2], number, scale, source[3], clip, performance.ANTIALIAS,
                           tint, sharpness, words, backend, layers, prints, pictures))
        if first:
            ln.waiting.insert(0, entry)
        else:
            ln.waiting.append(entry)
        self._next(lane)

    def prepare(self, lane: str, source: Source, number: int, pictures: bool = True) -> None:
        """Have the processes of LANE that have started open SOURCE and get page NUMBER ready, before the page
        is asked for (see rendering.prepare): sent straight to each process, without waiting for it to be
        free, so that it goes before the page; nothing comes back."""
        if not self.available() or source is None:
            return
        ln = self.lanes.get(lane)
        if ln is None:
            return
        for slot in ln.slots:
            if slot.pool is None or slot.killed:
                continue
            try:
                slot.pool.submit(rendering.prepare, source[0], source[1], source[2], number, source[3], pictures)
            except Exception:  # (a process that can't take it: the page will open the document itself)
                pass

    def drop(self, lane: str, keep: Callable[[str, int], bool] = lambda path, number: False) -> None:
        """Forget the requests waiting in LANE, but those whose (path, page) KEEP wants."""
        ln = self.lanes.get(lane)
        if ln is None:
            return
        # Only waiting requests are dropped; those being rendered finish and are delivered anyway.
        for entry in [e for e in ln.waiting if not keep(e[0][0], e[0][2])]:
            ln.waiting.remove(entry)
            ln.callbacks.pop(entry[0], None)

    def busy(self, lane: str) -> bool:
        ln = self.lanes.get(lane)
        return ln is not None and (any(s.busy is not None for s in ln.slots) or bool(ln.waiting))

    def _next(self, lane: str) -> None:
        ln = self.lanes.get(lane)
        if ln is None:
            return
        # Cada proceso libre toma la primera petición de la cola: la cola puede reordenarse hasta el último momento.
        for slot in ln.slots:
            if not ln.waiting:
                return
            if slot.busy is not None:
                continue
            if not slot.ready:
                if not self._start(lane, slot):
                    return
                continue
            try:
                key, args = ln.waiting.pop(0)
                slot.busy, slot.started = key, time.monotonic()
                # Una vez enviada al proceso, la petición ya no se puede cancelar: drop() solo toca la cola.
                future = slot.pool.submit(rendering.render, *args)
            except Exception:  # (no process could be started: render in the window's)
                self._fail()
                return
            self._watch_future(lane, slot, future)

    def _start(self, lane: str, slot: Slot) -> bool:
        """Start the process of SLOT (in LANE), if it has none, and have it get ready (rendering.ready): its
        first page waits until then, so the time it takes to start is not counted against that page. Whether
        it could be started (else the processes can't render: see _fail)."""
        try:
            if slot.pool is None:
                # Spawn, not fork: a forked child would inherit Qt's state and threads, which is not safe.
                # (the thumbnails' processes run below the others: see rendering.lower_priority)
                slot.pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"),
                                                initializer=rendering.lower_priority if lane == "thumbs" else None)
                slot.ready, slot.killed = False, False
            slot.busy = ("ready",)
            future = slot.pool.submit(rendering.ready)
        except Exception:  # (no process could be started: render in the window's)
            self._fail()
            return False
        self._watch_future(lane, slot, future)
        return True

    def _watch_future(self, lane: str, slot: Slot, future) -> None:
        slot.future = future
        future.add_done_callback(lambda f, slot=slot, key=slot.busy: self._arrived.emit((lane, slot, key, f)))
        if not self.watchdog.isActive():
            self.watchdog.start()

    def warm(self, lane: str = "view") -> None:
        """Start the processes of LANE now, before any page is asked for: starting one (Python, and importing
        PyMuPDF) takes some 0.3 to 0.4 seconds, which the first page would otherwise wait."""
        if not self.available():
            return
        ln = self.lanes.get(lane)
        if ln is None:
            ln = self.lanes[lane] = Lane(WORKERS.get(lane, 1))
        for slot in ln.slots:
            if slot.pool is None and slot.busy is None and not self._start(lane, slot):
                return

    def _deliver(self, item: tuple) -> None:
        lane, slot, key, future = item
        ln = self.lanes.get(lane)
        if ln is None or slot not in ln.slots:
            return  # (a lane emptied meanwhile, by _fail or shutdown)
        if future is not slot.future:
            return  # (late: the page was already given up for, see _watch)
        slot.future = None
        slot.busy = None
        if key == ("ready",):
            if future.exception() is None:
                slot.ready = True
            else:  # (the process could not start)
                self._fail()
                return
            self._next(lane)
            return
        result = None
        try:
            width, height, stride, data, *found = future.result()
            extras = found[0] if found and isinstance(found[0], dict) else {}
            if "words" in extras:  # (the words of the page, asked for with it)
                self.words_found.emit(key[0], key[1], key[2], extras["words"])
            if extras.get("print") is not None:  # (and its fingerprint)
                self.print_found.emit(key[0], key[1], key[2], extras["print"])
            # Las páginas de la vista, en el formato de la pantalla; las miniaturas, como llegan (ver rgb_image)
            from .canvas import rgb_image

            result = rgb_image(data, width, height, stride, screen=lane == "view")
        except Exception as e:
            from concurrent.futures.process import BrokenProcessPool

            # El proceso murió (lo mató el vigilante, o la página lo hizo caer): se reemplaza, y la página no se
            # vuelve a intentar, ni aquí ni en la ventana. Otros errores (una página dañada) solo devuelven None a
            # quien la pidió, que la renderiza en la ventana.
            if isinstance(e, BrokenProcessPool):
                why = (tr("it took longer than {seconds:g} seconds to draw", seconds=LIMIT) if slot.killed
                       else tr("its drawing stopped the process that drew it"))
                self.skipped[(key[0], key[1], key[2])] = why
                slot.pool.shutdown(wait=False, cancel_futures=True)
                slot.pool, slot.ready, slot.killed = None, False, False
                result = Skipped(why)
                # Its replacement starts at once, not when the next page is asked for.
                self._start(lane, slot)
                # Lo que esperaba de esa misma página en este carril tampoco se intenta.
                for other in [e for e in ln.waiting if e[0][:3] == key[:3]]:
                    ln.waiting.remove(other)
                    for callback in ln.callbacks.pop(other[0], []):
                        _call(callback, result)
        for callback in ln.callbacks.pop(key, []):
            _call(callback, result)
        self._next(lane)

    def _watch(self) -> None:
        """Kill the processes whose page has taken longer than LIMIT (see _deliver)."""
        now, working = time.monotonic(), False
        for lane, ln in list(self.lanes.items()):
            for slot in list(ln.slots):
                if slot.killed and slot.busy is not None:
                    working = True
                    self._after_kill(lane, slot, now)
                    continue
                if slot.busy is None or slot.busy == ("ready",) or slot.killed:
                    working = working or slot.busy is not None
                    continue
                working = True
                if now - slot.started > LIMIT and slot.pool is not None:
                    slot.killed, slot.killed_at = True, now
                    # (the executor then fails the page's future with BrokenProcessPool: see _deliver)
                    for process in list((getattr(slot.pool, "_processes", None) or {}).values()):
                        process.terminate()
        if not working:
            self.watchdog.stop()

    def _after_kill(self, lane: str, slot: Slot, now: float) -> None:
        """A process stopped by the watchdog whose page hasn't come back: the executor didn't notice (it happened
        on macOS, and the page and the others of the lane waited for ever). After GRACE seconds the process is
        killed outright; after twice that, the page is given up for here, as if the executor had said so."""
        from concurrent.futures import Future
        from concurrent.futures.process import BrokenProcessPool

        if now - slot.killed_at > GRACE and slot.pool is not None:
            for process in list((getattr(slot.pool, "_processes", None) or {}).values()):
                try:
                    process.kill()
                except (OSError, AttributeError):
                    pass
        if now - slot.killed_at > 2 * GRACE:
            gave_up = Future()
            gave_up.set_exception(BrokenProcessPool("killed"))
            slot.future = gave_up
            self._deliver((lane, slot, slot.busy, gave_up))

    def _fail(self) -> None:
        """The processes can't render: tell all who wait (they render themselves)."""
        self.broken = True
        self.watchdog.stop()
        # Se vacían los carriles antes de llamar a nadie: una devolución de llamada podría pedir otra
        # página y no debe encontrar el carril viejo.
        lanes, self.lanes = self.lanes, {}
        for ln in lanes.values():
            for slot in ln.slots:
                if slot.pool is not None:
                    # wait=False: closing must not block the window on a page still being rendered.
                    slot.pool.shutdown(wait=False, cancel_futures=True)
            for callbacks in ln.callbacks.values():
                for callback in callbacks:
                    _call(callback, None)

    def shutdown(self) -> None:
        self.watchdog.stop()
        for ln in self.lanes.values():
            for slot in ln.slots:
                if slot.pool is not None:
                    slot.pool.shutdown(wait=False, cancel_futures=True)
                    # Un proceso que aún dibuja se mata: Python espera, al salir, a los hilos del ejecutor, y estos a él
                    if slot.busy is not None:
                        for process in list((getattr(slot.pool, "_processes", None) or {}).values()):
                            try:
                                process.kill()
                            except (OSError, AttributeError):
                                pass
        self.lanes = {}


def skipped_image(width: int, height: int, skipped: Skipped, words: bool = True) -> QImage:
    """A grey picture of WIDTH × HEIGHT in place of a page that was SKIPPED, saying why (WORDS)."""
    image = QImage(max(width, 1), max(height, 1), QImage.Format.Format_RGB888)
    image.fill(QColor(225, 225, 225))
    if words and width > 120 and height > 60:
        p = QPainter(image)
        p.setPen(QColor(90, 90, 90))
        font = QFont()
        font.setPixelSize(max(11, min(width, height) // 30))
        p.setFont(font)
        text = tr("This page was not drawn: {reason}.", reason=skipped.reason)
        p.drawText(image.rect().adjusted(20, 20, -20, -20),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), text)
        p.end()
    return image


def _call(callback: Callable, image) -> None:
    try:
        callback(image)
    except RuntimeError:  # (its window was closed meanwhile)
        pass


_RENDERER: Renderer | None = None


def renderer() -> Renderer:
    """The one renderer of the application, for all its windows."""
    global _RENDERER
    # Un solo renderizador para todas las ventanas: los procesos se comparten y se cierran al salir.
    if _RENDERER is None:
        _RENDERER = Renderer()
        from PySide6.QtCore import QCoreApplication

        app = QCoreApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(_RENDERER.shutdown)
    return _RENDERER
