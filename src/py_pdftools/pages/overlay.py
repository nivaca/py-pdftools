"""Las páginas de otro PDF encima o debajo de las de este, página por página, como «qpdf --overlay» y
«--underlay»: un membrete (su primera página en la primera, la segunda en las demás), un fondo, un formulario
impreso sobre el que va el texto. Cada página del otro se pone como un objeto de formulario, a escala para
caber en la página (sin deformarla) y centrada, o a su tamaño, desde la esquina de arriba a la izquierda."""

from __future__ import annotations

from pathlib import Path

import pikepdf

from ..core.interface import N_, tr

# how the pages of the other PDF are given to those of this one
MAPPINGS = {"each": N_("Page by page: its first on the first, its second on the second…"),
            "first": N_("Its first page on every page"),
            "letterhead": N_("Its first page on the first, its second on all the others (a letterhead)"),
            "repeat": N_("Its pages over and over: the first, the second… and again")}


class OverlayError(ValueError):
    # (un ValueError: el historial de la ventana lo muestra en la barra de estado, sin cambiar nada)
    pass


def source_for(mapping: str, page: int, count: int) -> int | None:
    """The page of the other PDF (of COUNT pages) for page PAGE of this one (0-based), as MAPPING says; None if
    none."""
    if count <= 0:
        return None
    if mapping == "first":
        return 0
    if mapping == "letterhead":
        return 0 if page == 0 else (1 if count > 1 else 0)
    if mapping == "repeat":
        return page % count
    return page if page < count else None  # ("each": the pages it has, and no more)


def stick(pdf: pikepdf.Pdf, other: Path, under: bool = False, mapping: str = "each",
          pages: list[int] | None = None, fit: bool = True, password: str = "") -> int:
    """The pages of the PDF OTHER over (or UNDER) PAGES of PDF (0-based; all if None), as MAPPING says (see
    MAPPINGS); FIT: scaled to fit the page and centred, else at its own size, from the top left. How many pages
    got one."""
    if mapping not in MAPPINGS:
        raise OverlayError(tr("Unknown way of giving the pages: {mapping}", mapping=mapping))
    try:
        source = pikepdf.open(other, password=password)
    except pikepdf.PasswordError:
        raise OverlayError(tr("{path} is protected by a password", path=other)) from None
    except (pikepdf.PdfError, OSError) as e:
        raise OverlayError(tr("{path} cannot be read as a PDF: {error}", path=other, error=e)) from None
    done = 0
    with source:
        count = len(source.pages)
        numbers = range(len(pdf.pages)) if pages is None else [n for n in pages if 0 <= n < len(pdf.pages)]
        # (una sola copia de cada página del otro, aunque vaya en muchas: un objeto de formulario cada una)
        forms: dict[int, pikepdf.Object] = {}
        for n in numbers:
            j = source_for(mapping, n, count)
            if j is None:
                continue
            if j not in forms:
                forms[j] = pdf.copy_foreign(source.pages[j].as_form_xobject())
            target = pdf.pages[n]
            page_box = pikepdf.Rectangle(target.trimbox)
            if fit:
                box = page_box  # (a escala, centrada: qpdf no la deforma)
            else:
                # A su tamaño: el rectángulo de la página del otro, puesto arriba a la izquierda de esta
                own = pikepdf.Rectangle(source.pages[j].trimbox)
                box = pikepdf.Rectangle(page_box.llx, page_box.ury - own.height, page_box.llx + own.width,
                                        page_box.ury)
            (target.add_underlay if under else target.add_overlay)(forms[j], box)
            done += 1
    return done
