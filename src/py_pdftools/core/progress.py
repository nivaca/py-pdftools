"""Cuánto lleva un trabajo largo (combinar, reducir, rasterizar, exportar...): el trabajo llama a report(hechos,
total, qué) en su bucle, sin cambiar lo que recibe; en el proceso aparte donde lo corre la ventana (ver
gui/redact/background.py), cada aviso sube a ella, que muestra “3 de 40”, una barra y el tiempo. En otro sitio
(la línea de comandos, las pruebas) no hace nada.

Un trabajo de varias partes (las imágenes, las fuentes, escribir el archivo) las anuncia antes con plan() y
pasa a cada una con step(): la barra cuenta entonces el trabajo entero, con el peso de cada parte, y la
ventana dice en qué paso va. Una parte que no se puede medir (MuPDF guardando el archivo) lo dice también: la
barra va y viene mientras dura, en lugar de quedarse quieta y llena."""

from __future__ import annotations

import threading
import time
from typing import NamedTuple

EVERY = 0.05  # seconds: the reports sent at most this often (the last one, and a new step, always)


class Report(NamedTuple):
    """One report: DONE of TOTAL (TOTAL 0: not counted), WHAT is being done; SHARE, how much of the step is done
    (0-1; -1: it can't be measured); STEP of STEPS, its NAME, and the share of the whole work it covers, from
    START to END (without steps: step 0 of 0, from 0 to 1)."""
    done: int
    total: int
    what: str
    share: float
    step: int = 0
    steps: int = 0
    name: str = ""
    start: float = 0.0
    end: float = 1.0

    def whole(self) -> float:
        """How much of the whole work is done (0-1); -1 if this step can't be measured."""
        if self.share < 0:
            return -1.0
        return self.start + (self.end - self.start) * min(1.0, self.share)


class _State(threading.local):
    """What each thread knows of its work: who listens, when the last report went, the steps and the one in
    course. Each thread its own: a work run in a thread (Tools > Steps) and another in the window don't mix
    their reports, nor take each other's listener."""
    reporter = None  # (the function that takes them, where someone listens)
    last = 0.0
    plan: list[tuple[str, float]] = []  # (los pasos anunciados: su nombre y su peso)
    step = 0  # (el paso en curso, desde 1; 0 sin pasos)


_here = _State()


def listen(reporter) -> None:
    """REPORTER(report) takes the reports (a Report each) of the work of this thread from now on (None:
    nobody). The steps of the work before are forgotten."""
    _here.reporter, _here.last, _here.plan, _here.step = reporter, 0.0, [], 0


def listener():
    """Who takes the reports of this thread (None: nobody)."""
    return _here.reporter


def plan(*steps: tuple[str, float]) -> None:
    """The work is made of STEPS, (name, weight) each, the weight how long it takes against the others (a
    guess: 6 and 2, the first takes about three times longer). Each is begun with step()."""
    _here.plan, _here.step = [(name, max(0.0, float(weight))) for name, weight in steps], 0


def step(measured: bool = True) -> None:
    """The next step of the plan begins. MEASURED: its reports will say how far it is (False: it can't
    say; the window shows it is going on, not how far)."""
    if not _here.plan:
        return
    _here.step = min(_here.step + 1, len(_here.plan))
    _send(Report(0, 0, "", 0.0 if measured else -1.0), force=True)


def report(done: int, total: int, what: str = "", amount: tuple[float, float] | None = None) -> None:
    """DONE of TOTAL done (WHAT: the part being done, a file's name, for example). AMOUNT: (done, total) of what
    the time goes by, when it is not the count (the pixels of the pictures, of which some take seconds and
    others nothing); the bar and the time left follow it, the text follows the count."""
    if _here.reporter is None:
        return
    if amount is not None and amount[1] > 0:
        share = amount[0] / amount[1]
    else:
        share = done / total if total > 0 else -1.0
    _send(Report(done, total, what, max(-1.0, min(1.0, share))), force=done >= total > 0)


def _send(news: Report, force: bool = False) -> None:
    """NEWS, with its step, to whoever listens (not more often than EVERY, but when FORCE)."""
    if _here.reporter is None:
        return
    now = time.monotonic()
    if not force and now - _here.last < EVERY:
        return
    _here.last = now
    steps, current = _here.plan, _here.step
    if steps and current:
        weights = [w for _, w in steps]
        whole = sum(weights) or 1.0
        before = sum(weights[:current - 1])
        news = news._replace(step=current, steps=len(steps), name=steps[current - 1][0], start=before / whole,
                             end=(before + weights[current - 1]) / whole)
    try:
        _here.reporter(news)
    except (OSError, ValueError, BrokenPipeError):  # (the window stopped listening: the work goes on)
        pass


# ----------------------------------------------------------------- what writing a file should take

# Medido con el manual (1636 objetos, 7 MB), un libro escaneado (485 objetos, 84 MB) y unas fotografías sin comprimir:
# guardar con MuPDF va sobre todo por los objetos (con garbage=4 compara cada uno con los demás), algo por los bytes,
# y por lo que haya que comprimir
THOROUGH = (5.4e-4, 2.3e-10)  # seconds an object, a byte: garbage=4
PLAIN = (2.6e-4, 1.8e-9)  # garbage=3 or less
RAW_BYTE = 3e-9  # (a byte of a stream without compression, compressed when written)
LEAST = 0.002  # seconds: the least a step is given, so that each shows


def writing(doc, thorough: bool = True, raw: bool = True) -> float:
    """The seconds MuPDF should take to write DOC (a pymupdf.Document), with garbage=4 (THOROUGH) or less: by
    its objects and bytes, and, with RAW, the bytes of its streams without compression (read in their
    dictionaries, never decoded), which it compresses. The weight of a step "Writing the file"."""
    size, uncompressed = 0, 0
    for xref in range(1, doc.xref_length()):
        try:
            if not doc.xref_is_stream(xref):
                continue
            length = doc.xref_get_key(xref, "Length")[1]
            length = int(length) if length.isdigit() else 0
            size += length
            if doc.xref_get_key(xref, "Filter")[0] == "null":
                uncompressed += length
        except (RuntimeError, ValueError):
            continue
    per_object, per_byte = THOROUGH if thorough else PLAIN
    return LEAST + doc.xref_length() * per_object + size * per_byte + (uncompressed * RAW_BYTE if raw else 0)
