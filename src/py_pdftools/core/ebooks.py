"""Abrir libros electrónicos y otros documentos que no son PDF: EPUB, MOBI, FB2, CBZ, XPS (MuPDF los lee) y
DjVu (con ddjvu, de DjVuLibre, si está instalado). Cada uno se convierte primero en un PDF nuevo, que es el que
se abre: así se anota, se busca y se guarda como cualquier otro. Los libros que se reacomodan (EPUB, MOBI, FB2)
se componen antes en páginas de un tamaño dado, como hace MuPDF al leerlos; se conservan sus marcadores. La
idea es de MuPDF y de calibre."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .interface import tr

# the extensions that can be opened so, and whether their text flows into pages of a size chosen
KINDS = {".epub": True, ".mobi": True, ".fb2": True, ".fbz": True, ".cbz": False, ".xps": False,
         ".oxps": False, ".djvu": False, ".djv": False}
PAGE = (420.0, 595.0)  # (A5, in points: the size of a book's page, for the text that flows)
FONT_SIZE = 11.0
DDJVU = "ddjvu"  # (DjVuLibre's converter)


class EbookError(Exception):
    pass


def convertible(path: Path) -> bool:
    return Path(path).suffix.lower() in KINDS


def filter_pattern() -> str:
    """The patterns of the file dialog: *.epub *.mobi..."""
    return " ".join(f"*{ext}" for ext in KINDS)


def to_pdf(source: Path, target: Path, size: tuple[float, float] = PAGE, font_size: float = FONT_SIZE) -> int:
    """SOURCE (one of KINDS) written as the PDF TARGET; its text laid out in pages of SIZE (points) at FONT_SIZE,
    if it flows. How many pages it has."""
    ext = Path(source).suffix.lower()
    if ext not in KINDS:
        raise EbookError(tr("{path} is not a kind of document that can be opened", path=source))
    if ext in (".djvu", ".djv"):
        return _djvu(Path(source), Path(target))
    # (PyMuPDF aquí, no arriba: el arranque mira solo las extensiones, sin cargarlo)
    import pymupdf

    try:
        doc = pymupdf.open(source)
    except (pymupdf.FileNotFoundError, pymupdf.FileDataError, RuntimeError) as e:
        raise EbookError(tr("{path} cannot be read: {error}", path=source, error=e)) from None
    with doc:
        if KINDS[ext] and doc.is_reflowable:
            # (el texto que se reacomoda, compuesto en páginas como las de un libro)
            doc.layout(width=size[0], height=size[1], fontsize=font_size)
        try:
            pdf = pymupdf.open("pdf", doc.convert_to_pdf())
        except (RuntimeError, ValueError) as e:
            raise EbookError(tr("{path} cannot be made a PDF: {error}", path=source, error=e)) from None
        toc = doc.get_toc(simple=False)
        meta = {k: v for k, v in (doc.metadata or {}).items() if k in ("title", "author", "subject", "keywords")
                and v}
    with pdf:
        # Los marcadores del libro, que la conversión pierde
        if toc:
            try:
                pdf.set_toc([entry[:3] for entry in toc if 1 <= entry[2] <= pdf.page_count])
            except (RuntimeError, ValueError):
                pass
        if meta:
            pdf.set_metadata({**pdf.metadata, **meta})
        try:
            pdf.save(target, garbage=3, deflate=True)
        except (RuntimeError, OSError) as e:
            raise EbookError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
        return pdf.page_count


def _djvu(source: Path, target: Path) -> int:
    from .programs import find

    program = find("ddjvu")
    if program is None:
        raise EbookError(tr("A DjVu file needs ddjvu, of DjVuLibre (the package djvulibre), to be opened"))
    try:
        subprocess.run([program, "-format=pdf", str(source), str(target)], check=True, capture_output=True,
                       timeout=600)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        raise EbookError(tr("{path} cannot be made a PDF: {error}", path=source, error=e)) from None
    import pymupdf

    with pymupdf.open(target) as pdf:
        return pdf.page_count
