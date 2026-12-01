"""El trabajo de las pruebas de tests/test_progress.py que corre en un proceso aparte: en un módulo propio, que el
proceso nuevo importa por su nombre (pytest importa los archivos de pruebas como tests.test_..., que fuera de
pytest no se halla)."""

from __future__ import annotations

import time

from py_pdftools.core import progress


def counting(n):
    """(in a process of its own: it reports each step)"""
    for i in range(n):
        progress.report(i + 1, n, f"part {i + 1}")
        time.sleep(0.06)
    return n
