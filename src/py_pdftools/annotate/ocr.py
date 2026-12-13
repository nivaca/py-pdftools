"""A searchable copy of the document (File > Save a copy > Searchable): each scanned page with its
text, read by tesseract (see core/ocr.py), invisible, under its image, where the image shows it; so
that it can be found, copied, and marked with the tools that mark text. The annotations go into the
copy too. (Edit > Recognise text writes the text into the document itself: see gui/ocring.py.)

Tesseract is not needed otherwise: without it, there is no OCR (see available).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import annots
from .annots import AnnotateError, Annotation
from ..core import ocr
from ..core import progress as steps  # (cuánto lleva: ver core/progress.py)
from ..core.interface import tr
from ..core.ocr import available, languages, scanned  # noqa: F401  (as before, for the window and the tests)


# Lo que tarda una página, en segundos (medido con páginas del manual escaneadas a 300 ppp, de 12 y de 40
# páginas): leerla con tesseract, en un proceso, y escribir en ella las palabras leídas
OCR_PAGE = 1.65
WRITE_PAGE = 0.005


def save_searchable(source: Path, annotations: list[Annotation], target: Path, password: str, language: str,
                    progress: Callable[[int, int], bool] | None = None, rotate: bool = False) -> tuple[int, int]:
    """SOURCE with ANNOTATIONS, saved as TARGET with the text of its scanned pages read (turned first, if
    ROTATE and they lie sideways). PROGRESS(done, of), if given, is told how far it has got, and stops it
    by returning False. Returns how many pages were read, and how many words they had."""
    doc = annots.open_pdf(source, password)
    try:
        # Solo se leen las páginas sin texto: una página que ya tiene texto no se toca.
        pages = [page.number for page in doc if scanned(page)]
        # Tres pasos, cada uno con lo que se calcula que tardará: leer las páginas (varias a la vez, en procesos
        # propios: tantas vueltas como hagan falta), escribir lo leído en ellas, escribir el archivo
        steps.plan((tr("Reading the pages"), steps.LEAST + OCR_PAGE * -(-len(pages) // ocr.processes(len(pages)))),
                   (tr("Writing the text read"), steps.LEAST + len(pages) * WRITE_PAGE),
                   (tr("Writing the file"), steps.writing(doc, thorough=False, raw=False)))
        steps.step()
        try:
            results = ocr.run(source, password, pages, language, rotate=rotate, progress=progress)
        except ocr.OcrError as e:
            raise AnnotateError(tr("The copy was not made: {error}", error=e)) from None
        steps.step()
        # The annotations are applied first, so that the searchable copy keeps them too.
        annots.apply(doc, annotations)
        words = 0
        for k, r in enumerate(results):
            steps.report(k, len(results), tr("page {number}", number=r.number + 1))
            words += ocr.write_words(doc[r.number], r)
        steps.step(measured=False)  # (MuPDF guarda sin decir cuánto lleva)
        annots.save_doc(doc, target)
    except (RuntimeError, ValueError, OSError) as e:
        raise AnnotateError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    finally:
        if not doc.is_closed:
            doc.close()
    return len(pages), words
