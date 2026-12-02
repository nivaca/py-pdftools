"""Los procesos que dibujan se preparan antes de la primera página (core/rendering.py, gui/renderer.py): ready
importa lo que dibujar usa además de PyMuPDF, y prepare abre el documento y deja lista la página que se va a
pedir, mientras la ventana termina de abrirlo; la página que luego se dibuja es la misma."""

from __future__ import annotations

import sys

import pymupdf

from py_pdftools.core import rendering


def sample(path, pages=3):
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=200, height=200)
        page.insert_text((20, 100), f"Page {n + 1}", fontsize=24)
        page.add_highlight_annot(pymupdf.Rect(20, 80, 120, 105))
    doc.save(path)
    return path


def test_ready_imports_what_the_first_page_uses(monkeypatch):
    from py_pdftools import core

    # (fuera de sys.modules y del paquete: con todas las pruebas en un proceso, «from . import» tomaba el atributo
    # del paquete, ya cargado, sin volver a ponerlo en sys.modules)
    for name in ("backends", "pageprint"):
        monkeypatch.delitem(sys.modules, f"py_pdftools.core.{name}", raising=False)
        monkeypatch.delattr(core, name, raising=False)
    assert rendering.ready()
    assert "py_pdftools.core.backends" in sys.modules and "py_pdftools.core.pageprint" in sys.modules


def test_prepared_the_page_is_the_same(tmp_path):
    path = sample(tmp_path / "p.pdf")
    st = path.stat()
    stamp = (st.st_mtime_ns, st.st_size)
    plain = rendering.render(str(path), "", stamp, 1, 1.0, bare=True)
    rendering._docs.clear()
    rendering._bare.clear()
    rendering.prepare(str(path), "", stamp, 1, bare=True)
    assert (str(path), True) in rendering._docs and 1 in rendering._bare[str(path)]
    assert rendering.render(str(path), "", stamp, 1, 1.0, bare=True) == plain
    # A file that isn't there: nothing said (the page will say it)
    rendering.prepare(str(tmp_path / "gone.pdf"), "", stamp, 0)
