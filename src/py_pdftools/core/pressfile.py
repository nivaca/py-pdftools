"""Los archivos para imprenta. Unos lo dicen sin duda: los que dicen ser PDF/X o tienen un perfil de salida de
PDF/X (strong, que lee solo el catálogo y los metadatos: es inmediato). Otros solo se parecen: tintas planas
(espacios de color Separation o DeviceN) o páginas con sangrado (una TrimBox o una BleedBox menor que la
página); muchos libros de editorial los tienen, y buscarlos recorre los objetos del archivo, hasta medio
segundo en uno grande (weak, que la ventana hace en otro hilo, con el archivo abierto aparte). En ellos la
ventana guarda las anotaciones aparte, para no tocar el PDF, y pregunta antes de lo que cambia el contenido
de sus páginas (véase gui/pressing.py). Se mira lo que el archivo dice y lo que tiene, sin comprobar que
cumpla nada."""

from __future__ import annotations

import re

import pymupdf

from .interface import N_, tr

# (what a file for print may show, as the notice names it)
SIGNS = {"pdfx": N_("it says it is PDF/X"), "intent": N_("a PDF/X output intent"),
         "spot": N_("spot colours"), "bleed": N_("bleed and trim boxes")}
MAX_OBJECTS = 60_000  # (the objects looked through for spot colours and output intents, at most)
MAX_PAGES = 30  # (the pages whose boxes are looked at, at most: the first ones)


def _smaller(doc: pymupdf.Document, xref: int, key: str, media: pymupdf.Rect) -> bool:
    """Whether the page XREF has the box KEY, smaller than its MEDIA box (by more than half a point)."""
    try:
        kind, value = doc.xref_get_key(xref, key)
    except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        return False
    if kind != "array":
        return False
    try:
        box = pymupdf.Rect([float(v) for v in value.strip("[]").split()]).normalize()
    except ValueError:
        return False
    return box.width < media.width - 0.5 or box.height < media.height - 0.5


def strong(doc: pymupdf.Document) -> list[str]:
    """What says, without doubt, that DOC is a file for print ("pdfx", "intent"): read at once."""
    if not doc.is_pdf or doc.is_closed:
        return []
    from .docinfo import standards

    if any(s.startswith("PDF/X") for s in standards(doc)):
        return ["pdfx"]
    # Los perfiles de salida del catálogo: uno de PDF/X (/S /GTS_PDFX), en el arreglo o en sus objetos
    try:
        kind, value = doc.xref_get_key(doc.pdf_catalog(), "OutputIntents")
        if kind == "xref":  # (the array itself in an object of its own)
            value = doc.xref_object(int(value.split()[0]), compressed=True)
        if "/GTS_PDFX" in value:
            return ["intent"]
        for number in re.findall(r"(\d+) 0 R", value)[:20]:
            if "/GTS_PDFX" in doc.xref_object(int(number), compressed=True):
                return ["intent"]
    except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        pass
    return []


def weak(doc: pymupdf.Document) -> list[str]:
    """What makes DOC look like a file for print ("spot", "bleed"): slower, see the module."""
    if not doc.is_pdf or doc.is_closed:
        return []
    found = []
    # Los objetos del archivo, por sus diccionarios (no sus flujos): tintas planas
    try:
        count = min(doc.xref_length(), MAX_OBJECTS)
    except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        count = 0
    for xref in range(1, count):
        try:
            text = doc.xref_object(xref, compressed=True)
        except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
            continue
        if "/Separation" in text or "/DeviceN" in text:
            found.append("spot")
            break
    # Una TrimBox o una BleedBox menor que la página: el sangrado de lo que se va a cortar
    for number in range(min(doc.page_count, MAX_PAGES)):
        try:
            page = doc[number]
            media = page.mediabox
        except (RuntimeError, ValueError, IndexError, pymupdf.mupdf.FzErrorBase):
            continue
        if _smaller(doc, page.xref, "TrimBox", media) or _smaller(doc, page.xref, "BleedBox", media):
            found.append("bleed")
            break
    return found


def weak_of(path: str, password: str = "") -> list[str]:
    """weak() of the PDF at PATH, opened apart (for another thread: a document of PyMuPDF is not shared)."""
    try:
        doc = pymupdf.open(path)
    except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        return []
    try:
        if doc.needs_pass and not doc.authenticate(password):
            return []
        return weak(doc)
    finally:
        doc.close()


def signs(doc: pymupdf.Document) -> list[str]:
    """Every sign of print in DOC (strong and weak), as keys of SIGNS."""
    return strong(doc) + weak(doc)


def describe(found: list[str]) -> str:
    """FOUND (keys of SIGNS) as words, for a notice: "spot colours, bleed and trim boxes"."""
    return ", ".join(tr(SIGNS[k]) for k in found if k in SIGNS)
