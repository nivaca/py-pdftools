"""Recortar las páginas en el archivo (su /CropBox): cada una a lo que tiene impreso, todas a una misma caja
alrededor de lo impreso (para que el texto no salte de una página a otra, como Auto Crop Combined de Skim), a
unos márgenes dados, o a una zona enmarcada en la vista (como Recortar a la selección de Okular); y las páginas
enteras otra vez. Lo impreso se busca en un dibujo pequeño de la página, sin sus anotaciones, como hace PDF
Arranger con sus bordes blancos. Recortar solo esconde lo de fuera: sigue en el archivo, y su texto puede
copiarse; con remove_outside, como «mutool trim», lo de fuera se quita del contenido de la página
(pdf_clip_page de MuPDF), y ya no está."""

from __future__ import annotations

import pikepdf
import pymupdf

MM = 72 / 25.4  # points in a millimetre
WHITE = 235  # (lighter than this, on a grey rendering, is paper)
SCALE = 0.5  # (the rendering where the ink is looked for: a point every two)

Box = tuple[float, float, float, float]  # x0, y0, x1, y1, in points of the page as it is shown


def ink_box(page: pymupdf.Page) -> Box | None:
    """The part of PAGE that has ink, as the page is shown, without its annotations; None if it is blank."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(SCALE, SCALE), alpha=False, colorspace=pymupdf.csGRAY,
                          annots=False)
    found = ink_bbox(pix, WHITE)
    if found is None:
        return None
    x0, y0, x1, y1 = found
    r = page.rect
    return (max(r.x0, x0 / SCALE), max(r.y0, y0 / SCALE), min(r.x1, x1 / SCALE), min(r.y1, y1 / SCALE))


def ink_bbox(pix: pymupdf.Pixmap, white: int) -> tuple[int, int, int, int] | None:
    """The pixels of PIX (grey) darker than WHITE, as the box around them (x1, y1 past the last); None if there are
    none. Pillow finds it in C: the loop of Python over the pixels took twice as long as drawing the page."""
    from PIL import Image

    img = Image.frombuffer("L", (pix.width, pix.height), pix.samples, "raw", "L", pix.stride, 1)
    return img.point([255 if v < white else 0 for v in range(256)]).getbbox()


def grown(box: Box, margin: float, page: pymupdf.Page) -> Box:
    """BOX with MARGIN points more on each side, inside the page."""
    r = page.rect
    return (max(r.x0, box[0] - margin), max(r.y0, box[1] - margin), min(r.x1, box[2] + margin),
            min(r.y1, box[3] + margin))


def content_boxes(doc: pymupdf.Document, pages: list[int], margin: float = 0.0,
                  combined: bool = False) -> dict[int, Box | None]:
    """The box of the content of each of PAGES of DOC, with MARGIN points around it; COMBINED: one box for all
    the pages of each size, put together from theirs. None for a blank page (it stays as it is)."""
    found = {n: ink_box(doc[n]) for n in pages}
    if combined:
        # Una caja por tamaño de página: la que abarca lo impreso de todas las de ese tamaño
        sizes: dict[tuple, Box] = {}
        for n, box in found.items():
            if box is None:
                continue
            key = (round(doc[n].rect.width), round(doc[n].rect.height))
            have = sizes.get(key)
            sizes[key] = box if have is None else (min(have[0], box[0]), min(have[1], box[1]),
                                                   max(have[2], box[2]), max(have[3], box[3]))
        found = {n: sizes.get((round(doc[n].rect.width), round(doc[n].rect.height))) for n in pages}
    return {n: grown(box, margin, doc[n]) if box is not None else None for n, box in found.items()}


def margin_boxes(doc: pymupdf.Document, pages: list[int], top: float, bottom: float, left: float,
                 right: float) -> dict[int, Box | None]:
    """Each of PAGES less the margins given (points), as it is shown; None if nothing would be left."""
    out = {}
    for n in pages:
        r = doc[n].rect
        box = (r.x0 + left, r.y0 + top, r.x1 - right, r.y1 - bottom)
        out[n] = box if box[2] - box[0] > 1 and box[3] - box[1] > 1 else None
    return out


def pdf_box(page: pymupdf.Page, box: Box) -> Box:
    """BOX (as the page is shown) in the coordinates of the PDF, as /CropBox takes it."""
    # Sin girar, desde la esquina de arriba a la izquierda de la caja visible; luego a las del PDF, con la y hacia
    # arriba (transformation_matrix olvida el desplazamiento de la caja en una página girada: se hace a mano)
    r = (pymupdf.Rect(box) * page.derotation_matrix).normalize()
    at, media = page.cropbox_position, page.mediabox
    x0, x1 = media.x0 + at.x + r.x0, media.x0 + at.x + r.x1
    y0, y1 = media.y1 - (at.y + r.y1), media.y1 - (at.y + r.y0)
    return (round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3))


def remove_outside(doc: pymupdf.Document, boxes: dict[int, Box | None]) -> int:
    """Each page of BOXES of DOC cropped to its box (as it is shown), and what lies outside taken out of its
    content for good (text, pictures, drawings), as mutool trim does. How many pages changed."""
    done = 0
    for n, box in boxes.items():
        if box is None or not 0 <= n < doc.page_count:
            continue
        page = doc[n]
        # (la caja del PDF antes de cortar: el corte no cambia la geometría de la página)
        x0, y0, x1, y1 = pdf_box(page, box)
        # MuPDF corta en las coordenadas de la página sin girar, desde la esquina de su caja visible
        r = (pymupdf.Rect(box) * page.derotation_matrix).normalize()
        pymupdf.mupdf.pdf_clip_page(pymupdf.mupdf.pdf_page_from_fz_page(page.this),
                                    pymupdf.mupdf.FzRect(r.x0, r.y0, r.x1, r.y1))
        doc.xref_set_key(page.xref, "CropBox", f"[{x0:g} {y0:g} {x1:g} {y1:g}]")
        done += 1
    return done


def set_crops(pdf: pikepdf.Pdf, boxes: dict[int, Box | None], reset: bool = False) -> int:
    """The /CropBox of each page of BOXES (in PDF coordinates: see pdf_box); RESET: the whole page again (no
    /CropBox: the /MediaBox). How many pages changed."""
    done = 0
    for n, box in boxes.items():
        if not 0 <= n < len(pdf.pages):
            continue
        page = pdf.pages[n].obj
        if reset:
            if "/CropBox" in page:
                del page["/CropBox"]
                done += 1
            continue
        if box is None:
            continue
        # (dentro de la hoja: una caja fuera del /MediaBox no dice nada a los lectores)
        mx0, my0, mx1, my1 = (float(v) for v in pdf.pages[n].mediabox)
        x0, y0, x1, y1 = max(box[0], mx0), max(box[1], my0), min(box[2], mx1), min(box[3], my1)
        if x1 - x0 > 1 and y1 - y0 > 1:
            page["/CropBox"] = pikepdf.Array([x0, y0, x1, y1])
            done += 1
    return done
