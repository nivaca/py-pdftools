"""Cuánto lleva un trabajo largo (combinar, reducir, rasterizar, exportar...): el trabajo llama a report(hechos,
total, qué) en su bucle, sin cambiar lo que recibe; en el proceso aparte donde lo corre la ventana (ver
gui/redact/background.py), cada aviso sube a ella, que muestra «3 de 40» y una barra. En otro sitio (la línea de
comandos, las pruebas) no hace nada."""

from __future__ import annotations

import time

EVERY = 0.05  # seconds: the reports sent at most this often (the last one always)

_reporter = None  # (the function that takes them, where someone listens)
_last = 0.0


def listen(reporter) -> None:
    """REPORTER(done, total, what) takes the reports from now on (None: nobody)."""
    global _reporter, _last
    _reporter, _last = reporter, 0.0


def report(done: int, total: int, what: str = "") -> None:
    """DONE of TOTAL done (WHAT: the part being done, a file's name, for example)."""
    global _last
    if _reporter is None:
        return
    now = time.monotonic()
    # (no se manda cada uno: con miles de páginas, la tubería se llenaría de avisos)
    if done < total and now - _last < EVERY:
        return
    _last = now
    try:
        _reporter(done, total, what)
    except (OSError, ValueError, BrokenPipeError):  # (the window stopped listening: the work goes on)
        pass
