"""El índice (los marcadores) de un documento de PyMuPDF, leído cuando se pide y no al abrirlo.

PyMuPDF lee el índice entero cada vez que abre un documento (Document.init_doc llama a _loadOutline), lo use
quien lo abre o no: con el manual, unos 3 ms en cada apertura, y un documento se abre varias veces al
mostrarlo (la ventana, cada proceso que dibuja las páginas). Aquí _loadOutline deja una marca, y la propiedad
outline (la que usan get_toc y los demás) lee el índice la primera vez que se pide.

Solo si PyMuPDF es como se espera (_loadOutline y la propiedad outline): si no, queda como está.
"""

from __future__ import annotations

import pymupdf

_PENDING = object()  # (the outline, still to be read)


def install() -> bool:
    """Make PyMuPDF read outlines when asked for (once for the process). Whether it is so."""
    doc_class = pymupdf.Document
    if getattr(doc_class, "_outline_on_demand", False):
        return True
    load = getattr(doc_class, "_loadOutline", None)
    if not callable(load) or not isinstance(doc_class.__dict__.get("outline"), property):
        return False  # (another PyMuPDF: left as it is)

    def later(self):
        # (al abrir: nada se lee todavía)
        return _PENDING

    def outline(self):
        value = getattr(self, "_outline", None)
        if value is _PENDING:
            # Leído ahora, del documento tal como está (cerrado, no hay índice que leer)
            value = None if getattr(self, "is_closed", False) else load(self)
            self._outline = value
        return value

    doc_class._loadOutline = later
    doc_class.outline = property(outline)
    doc_class._outline_on_demand = True
    return True


install()
