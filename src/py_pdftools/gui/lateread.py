"""Las anotaciones de un documento con miles, leídas en dos tiempos.

Leer las anotaciones de un documento con muchas cuesta: unos 0,1 ms cada una, y en uno de prueba con 5158
la primera página tardaba 1,2 s en lugar de 0,5. Al abrirlo (véase window._load), se leen enseguida las de las
páginas donde se abre y, durante un momento, las de las primeras; si falta algo, el resto se lee a ratos,
entre los eventos de la ventana, mientras la primera página ya se dibuja.

Mientras tanto, las listas de la ventana (annotations, saved, file_annotations) están a medias. Por eso son
propiedades: quien las pida (un cambio, guardar, el panel de anotaciones, otra pestaña) hace leer antes todo
lo que falta, de una vez, y nunca ve una lista a medias. La lista entera conserva los lugares de la que se
dio antes: las anotaciones ya leídas van primero (Reader.result), así que un índice de entonces, el de una
anotación elegida por ejemplo, sigue señalando la misma.
"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QTimer

from ..annotate import annots

# (lo que se lee de una vez, antes de dar paso a los eventos: la primera vez, en _load; luego, a cada rato).
# La primera, corta: lo que lee va antes de la primera página (con 80 ms, las 801 del manual, leídas enteras,
# la retrasaban unos 70 ms); un documento con pocas cabe igual de una vez
FIRST_MS = 10
STEP_MS = 15
NEAR = (-2, 4)  # (the pages read first: from two before the start to three after it)


class _Reading:
    """What is left to read: the reader, its own copy of the document (the window's has its annotations
    taken out), and the pages put first. The copy is opened only when the reading goes on (see ready), after
    the first page: opening it cost some 8 ms of each opening."""

    def __init__(self, reader: annots.Reader, path: Path, password: str, first: list[int]):
        self.reader, self.path, self.password, self.first = reader, path, password, first
        self.doc = None

    def ready(self):
        """The reader on a copy of its own, opened now if it isn't yet (raises if the file can't be opened)."""
        if self.doc is None:
            self.doc = annots.open_pdf(self.path, self.password)
            self.reader.doc, self.reader.targets = self.doc, annots._Targets(self.doc)
        return self.reader

    def close(self):
        if self.doc is not None:
            self.doc.close()


def _late(name: str) -> property:
    """A list of the window that waits for the annotations still to be read (see the module's docstring)."""

    def get(self):
        if self.__dict__.get("_reading") is not None:
            self.read_rest(soon=True)
        return self.__dict__.get(name, [])

    def put(self, value):
        # Otra lista dada entera (deshacer, otra pestaña...): las otras dos han de estar enteras también, así que
        # se lee antes lo que falta. (Lo que read_first dejó pendiente no: _load y open_path dan las listas antes
        # de read_later.)
        if self.__dict__.get("_reading") is not None:
            self.read_rest(soon=True)
        self.__dict__[name] = value

    return property(get, put)


class LateReadMixin:
    annotations = _late("_annotations")
    saved = _late("_saved")  # (as the file has them)
    file_annotations = _late("_file_annotations")

    def read_first(self, doc, path: Path, password: str, start: int, late: bool) -> list:
        """The annotations of DOC (just opened from PATH), read as much as fits now; LATE: the rest may wait (it
        is then read later, from a copy of its own; see read_later). START: the page it opens at."""
        reader = annots.Reader(doc)
        if not late:
            reader.read(range(doc.page_count))
            return reader.result()
        first = [n for n in range(start + NEAR[0], start + NEAR[1]) if 0 <= n < doc.page_count]
        reader.read(first)
        # (y las demás desde el principio, mientras quede tiempo: un documento con pocas, entero ahora)
        began = time.perf_counter()
        for number in range(doc.page_count):
            if time.perf_counter() - began > FIRST_MS / 1000:
                break
            reader.read((number,))
        if reader.done():
            return reader.result()
        # (el resto, de una copia propia que se abre después: véase _Reading.ready)
        self.__dict__["_pending"] = _Reading(reader, path, password, first)
        return reader.result(first)

    def read_later(self) -> None:
        """(The window has the annotations read by read_first.) The rest, from now on, a little at a time."""
        pending = self.__dict__.pop("_pending", None)
        if pending is None:
            return
        self.__dict__["_reading"] = pending
        QTimer.singleShot(0, self, self._read_more_annotations)

    def annotations_pending(self) -> bool:
        """Whether some annotations of the document are still to be read (or will be, once read_later starts:
        the opening's message, written before, doesn't count those read so far as all of them)."""
        return self.__dict__.get("_reading") is not None or self.__dict__.get("_pending") is not None

    def _read_more_annotations(self):
        pending = self.__dict__.get("_reading")
        if pending is None:
            return
        began = time.perf_counter()
        try:
            reader = pending.ready()  # (la copia, abierta la primera vez)
            for number in range(reader.doc.page_count):
                if time.perf_counter() - began > STEP_MS / 1000:
                    break
                reader.read((number,))
        except Exception:  # noqa: BLE001 (lo que falle, al leerlo todo de una vez en read_rest, que lo dice)
            self.read_rest()
            return
        if reader.done():
            self.read_rest()
        else:
            QTimer.singleShot(0, self, self._read_more_annotations)

    def read_rest(self, soon: bool = False) -> None:
        """Read now what is still to be read, and give the window the whole lists. SOON: shown at the next turn of
        the event loop, not now (asked for by some other work, in the middle of it: a drag, a change...)."""
        pending = self.__dict__.pop("_reading", None)
        if pending is None:
            return
        reader = pending.reader
        try:
            reader = pending.ready()
            reader.read(range(reader.doc.page_count))
            found = reader.result(pending.first)
        except Exception as e:  # noqa: BLE001
            # (un documento que no se deja leer entero: las que se leyeron, y el aviso)
            found = reader.result(pending.first)
            self.status(str(e), error=True)
        finally:
            pending.close()
        self.__dict__["_file_annotations"] = list(found)
        self.__dict__["_annotations"], self.__dict__["_saved"] = list(found), list(found)
        used = {a.layer for a in found}
        if self.doc is not None:
            self.layers = self.apart_layers({name: on for name, on in annots.layers(self.doc).items()
                                             if name in used})
            self.saved_layers = dict(self.layers)
        if soon:
            QTimer.singleShot(0, self, self._show_late_read)
        else:
            self._show_late_read()

    def _show_late_read(self):
        # Las anotaciones de todas las páginas, a la vista; y el mensaje de la apertura, ya con cuántas son.
        self.refresh()
        self.say_opened()

    def drop_late_read(self, pending: bool = False) -> None:
        """Forget what was still to be read of the document shown (its lists are no longer wanted: it is
        closed); PENDING: also what read_first has left for the one being opened."""
        for key in ("_reading", "_pending") if pending else ("_reading",):
            left = self.__dict__.pop(key, None)
            if left is not None:
                left.close()
