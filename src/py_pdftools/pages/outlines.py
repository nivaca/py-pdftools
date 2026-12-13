"""Una copia del documento con el texto de sus páginas hecho contornos: cada letra, un trazado, como hace
«mutool clean -v» (pdf_vectorize_page de MuPDF). Se ve igual y sigue nítido a cualquier tamaño, pero ya no
necesita sus fuentes (para una imprenta, o una fuente cuya licencia no deja incrustarla); a cambio, su texto
no se puede buscar, copiar ni extraer. Las anotaciones quedan como están."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pymupdf

from ..core import progress as steps  # (otro nombre: algunas funciones reciben un progress suyo)
from ..core.interface import tr
from ..core.pdfdoc import kept_encryption, open_pdf
from ..core.replacing import replace


class OutlinesError(Exception):
    pass


def outline_text(source: Path, target: Path, password: str = "", pages: list[int] | None = None) -> int:
    """SOURCE saved as TARGET (which may be SOURCE) with the text of PAGES (0-based; all if None) made outlines;
    its protection kept. How many pages were changed."""
    doc = open_pdf(source, password, OutlinesError, OutlinesError)
    with doc:
        encryption = kept_encryption(doc)
        numbers = list(range(doc.page_count)) if pages is None else [n for n in pages if 0 <= n < doc.page_count]
        # (las páginas, medidas; guardar, no)
        steps.plan((tr("Pages"), 4), (tr("Writing the file"), 1))
        steps.step()
        try:
            for i, n in enumerate(numbers):
                steps.report(i, len(numbers), tr("page {number}", number=n + 1))
                # (la página de PDF bajo la de MuPDF: vectorize trabaja sobre ella, y escribe su contenido nuevo)
                pymupdf.mupdf.pdf_vectorize_page(pymupdf.mupdf.pdf_page_from_fz_page(doc[n].this))
        except (RuntimeError, ValueError) as e:
            raise OutlinesError(tr("The text could not be made outlines: {error}", error=e)) from None
        steps.step(measured=False)
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=Path(target).parent)
        os.close(fd)
        try:
            # (garbage: las fuentes, ya sin usar, se quitan)
            doc.save(tmp, garbage=3, deflate=True, encryption=encryption)
        except (RuntimeError, OSError) as e:
            Path(tmp).unlink(missing_ok=True)
            raise OutlinesError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    replace(tmp, target)
    return len(numbers)
