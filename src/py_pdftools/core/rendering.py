"""Rendering pages in a process of its own (see gui/renderer.py): MuPDF keeps
Python's lock while it renders, and a scanned page can take a fifth of a
second, so rendering in the window's process would stop the window meanwhile.

The pages are rendered from the document itself; when the window draws the
annotations of the document itself (those it can edit), the process takes them
out of each page before rendering it (in its own copy, in memory: the file
is never changed).

Nothing here uses Qt (but Qt PDF, when it is the engine that draws: see backends.py): the process imports
only this, annotate/annots.py and PyMuPDF.
"""

from __future__ import annotations

import math
import os
import sys

import pymupdf

from . import lazyoutline  # noqa: F401 (los procesos que dibujan tampoco leen el índice al abrir)

KEPT = 3  # documents kept open (one per window, usually)
# (path, bare) -> (stamp, the document): a document whose pages are drawn without their annotations (bare)
# is a copy of its own, apart from the one drawn whole, since taking them out of a page is for good
_docs: dict[tuple[str, bool], tuple[tuple, pymupdf.Document]] = {}
_bare: dict[str, set[int]] = {}  # path -> the pages of its bare copy taken out of their annotations
_prints: dict[tuple, object] = {}
_emptied: dict[tuple, set[int]] = {}  # (the key of a copy without pictures) -> its pages already emptied  # (path, stamp) -> the fingerprints of its pages (core/pageprint.Prints)


def _document(path: str, password: str, stamp: tuple, bare: bool = False, pictures: bool = True) -> pymupdf.Document:
    """The document at PATH (BARE: the copy whose pages are drawn without their annotations; without PICTURES,
    the copy whose pictures are emptied: see hide_pictures), opened again if it changed (another STAMP)."""
    key = (path, bare) if pictures else (path, bare, "no pictures")
    # A dict keeps the order of insertion: taking a document out and putting it back marks it as the last used.
    held = _docs.pop(key, None)
    if held is not None and held[0] == stamp:
        _docs[key] = held  # (the last used, last)
        return held[1]
    if held is not None:
        held[1].close()
    # Otro sello (fecha, tamaño) quiere decir que el archivo cambió: las páginas despojadas ya no valen.
    if bare:
        _bare.pop(path, None)
    _emptied.pop(key, None)
    # On Windows a file held open can't be replaced, and these processes keep documents open (KEPT): saving the
    # document, or protecting it, would fail. There they are read into memory, and the file is let go at once.
    if sys.platform == "win32":
        with open(path, "rb") as f:
            doc = pymupdf.open(stream=f.read(), filetype="pdf")
    else:
        doc = pymupdf.open(path)
    if doc.needs_pass:
        doc.authenticate(password)
    _docs[key] = (stamp, doc)
    # Se cierra el documento usado hace más tiempo, el primero del diccionario.
    while len(_docs) > KEPT:
        _docs.pop(next(iter(_docs)))[1].close()
    return doc


def hide_pictures(page: pymupdf.Page) -> None:
    """The pictures of PAGE emptied (in a copy of the document, never the file: see render): the text and the
    drawings are drawn alone, as SumatraPDF's view without images. Inline pictures stay."""
    for xref in {info[0] for info in page.get_images(full=True)}:
        try:
            page.delete_image(xref)
        except (RuntimeError, ValueError):
            pass


def apply_layers(doc: pymupdf.Document, layers: tuple = ()) -> None:
    """The layers (optional content) of DOC shown or hidden as LAYERS says, ((number of its list of layers,
    shown), ...), those not named as the file has them: only in DOC, in memory, never in the file (the
    panel Layers: see gui/layers.py)."""
    base = getattr(doc, "_pdftools_layers", None)
    if base is None:
        if not layers:
            return  # (nada cambiado nunca: como viene el archivo)
        try:
            base = {c["number"]: bool(c["on"]) for c in doc.layer_ui_configs() if c.get("type") != "label"}
        except (RuntimeError, ValueError):
            return
        doc._pdftools_layers = base  # (cómo los tiene el archivo, para volver a ello)
    want = {**base, **dict(layers)}
    try:
        for c in doc.layer_ui_configs():
            n = c["number"]
            if n in want and bool(c["on"]) != want[n]:
                # 0 lo muestra, 2 lo oculta (y MuPDF ajusta los grupos de botones de radio)
                doc.set_layer_ui_config(n, 0 if want[n] else 2)
    except (RuntimeError, ValueError):
        pass


def ready() -> bool:
    """What a new process runs first, so that the time it takes to start (and to import PyMuPDF) is not
    counted against the first page it renders (see renderer.py, LIMIT): it also imports what drawing a page
    uses besides (the engines, the fingerprints, taking the annotations out), which the first page waited for."""
    # (unos 9 ms que el proceso, todavía ocioso, pasa aquí y no con la primera página)
    from ..annotate import annots  # noqa: F401
    from . import backends, pageprint  # noqa: F401

    try:  # Pillow, para afilar el texto (sharpen): importarlo costaba otros 11 ms a la primera página
        from PIL import Image, ImageFilter  # noqa: F401
    except ImportError:
        pass
    return True


def prepare(path: str, password: str, stamp: tuple, number: int, bare: bool = False, pictures: bool = True) -> None:
    """Open the document at PATH and get page NUMBER ready (without its annotations, if BARE), before it is
    asked for: sent while the window is still opening the document (see Renderer.prepare), it saves the first
    page the time of opening it here. Nothing is said if it fails: the page itself will say it."""
    try:
        doc = _document(path, password, stamp, bare, pictures)
        if bare and number not in _bare.setdefault(path, set()):
            from ..annotate.annots import remove_editable

            remove_editable(doc, [number])
            _bare[path].add(number)
        doc.load_page(number)
    except Exception:  # (el error, si lo hay, lo dirá la página al pedirse)
        pass


LOW_NICE = 10  # (how much lower the processes of the thumbnails run, on Linux and macOS)


def lower_priority() -> None:
    """Run this process below the others (the thumbnails' processes): when the computer is busy, the pages
    in view and the window get the processor first. On an idle computer it changes nothing."""
    try:
        if sys.platform == "win32":
            import ctypes

            # BELOW_NORMAL_PRIORITY_CLASS, no IDLE: con IDLE, un equipo ocupado podría no hacer nunca las miniaturas.
            kernel = ctypes.windll.kernel32
            kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x00004000)
        else:
            os.nice(LOW_NICE)
    except (OSError, AttributeError):  # (a system that doesn't allow it: the process runs as it is)
        pass


AS_DRAWN = (1.0, 0.0, 0)  # (gamma, radius and percent of the unsharp mask): the text as MuPDF draws it


def sharpen(pix: pymupdf.Pixmap, sharpness: tuple = AS_DRAWN) -> tuple[int, bytes]:
    """The RGB pixels of PIX with the sharpness of the text SHARPNESS, (gamma, radius, percent): the gamma
    darkens the soft grey edges of letters and lines (MuPDF doesn't snap them to the pixels, as the desktop's
    fonts are), and an unsharp mask of that radius and strength makes those edges steeper. Its stride (bytes
    per line) and its bytes."""
    gamma, radius, percent = sharpness
    if gamma != 1.0:
        pix.gamma_with(gamma)
    if not percent:
        return pix.stride, bytes(pix.samples)
    try:
        from PIL import Image, ImageFilter
    except ImportError:  # (sin Pillow, solo la gamma)
        return pix.stride, bytes(pix.samples)
    # Sin umbral: la máscara afila todos los bordes, también los suaves de las letras pequeñas
    img = Image.frombuffer("RGB", (pix.width, pix.height), pix.samples, "raw", "RGB", pix.stride, 1)
    img = img.filter(ImageFilter.UnsharpMask(radius=radius, percent=percent, threshold=0))
    return pix.width * 3, img.tobytes()


HUES = -1  # (as the colour of the text of a tint: the lightness turned over, the hues kept: see tinted)


def picture_boxes(page: pymupdf.Page, scale: float, clip: tuple | None = None) -> list[tuple[int, int, int, int]]:
    """The pictures of PAGE, as rectangles of pixels of its drawing at SCALE (of CLIP, if given)."""
    try:
        infos = page.get_image_info()
    except (RuntimeError, ValueError):
        return []
    x, y = (clip[0], clip[1]) if clip else (0.0, 0.0)
    out = []
    for info in infos:
        # (la caja, como se muestra la página; luego en los píxeles del dibujo)
        r = (pymupdf.Rect(info["bbox"]) * page.rotation_matrix).normalize()
        out.append((int((r.x0 - x) * scale), int((r.y0 - y) * scale), int(math.ceil((r.x1 - x) * scale)),
                    int(math.ceil((r.y1 - y) * scale))))
    return out


def tinted(width: int, height: int, stride: int, data: bytes, tint: tuple, boxes=()) -> bytes:
    """DATA (RGB) in the colours TINT (see gui/reading.py): black and white become its two colours (through a
    pixmap of PyMuPDF), or, with HUES, the lightness of each pixel is turned over and its hue kept, so that a
    yellow highlight or red ink stay yellow and red on a dark page (as Okular's Invert lightness). BOXES (see
    picture_boxes) keep their colours."""
    plain = data[: stride * height] if stride == width * 3 else \
        b"".join(data[r * stride: r * stride + width * 3] for r in range(height))
    if tint[0] == HUES:
        out = _lightness_turned(width, height, plain)
    else:
        pix = pymupdf.Pixmap(pymupdf.csRGB, width, height, plain, False)
        pix.tint_with(tint[0], tint[1])
        out = bytes(pix.samples)
    if not boxes:
        return out
    # Las imágenes, como estaban: cada fila de cada caja se copia del dibujo sin teñir
    result = bytearray(out)
    line = width * 3
    for x0, y0, x1, y1 in boxes:
        x0, x1 = max(0, x0), min(width, x1)
        y0, y1 = max(0, y0), min(height, y1)
        if x1 <= x0 or y1 <= y0:
            continue
        for row in range(y0, y1):
            at = row * line
            result[at + x0 * 3: at + x1 * 3] = plain[at + x0 * 3: at + x1 * 3]
    return bytes(result)


def _lightness_turned(width: int, height: int, plain: bytes) -> bytes:
    """PLAIN (RGB) with each pixel's lightness turned over and its hue kept: inverted, then its hue turned half
    round (a hue turned keeps the greatest and the least of R, G and B, so their mean, the lightness, too)."""
    try:
        from PIL import Image, ImageOps
    except ImportError:  # (sin Pillow: invertido, sin guardar los tonos)
        pix = pymupdf.Pixmap(pymupdf.csRGB, width, height, plain, False)
        pix.invert_irect()
        return bytes(pix.samples)
    img = ImageOps.invert(Image.frombytes("RGB", (width, height), plain)).convert("HSV")
    h, s, v = img.split()
    h = h.point(lambda value: (value + 128) % 256)
    return Image.merge("HSV", (h, s, v)).convert("RGB").tobytes()


def levelled(width: int, height: int, stride: int, data: bytes, levels: tuple) -> bytes:
    """DATA (RGB) with LEVELS (brightness and contrast from -100 to 100, gamma from 0.4 to 2.5): the gamma first
    (more than 1 darkens the greys, as of faded letters), then the contrast about the middle grey, then the
    brightness; one table of 256 values, through Pillow."""
    brightness, contrast, gamma = levels
    table = []
    for v in range(256):
        x = (v / 255) ** gamma
        x = (x - 0.5) * (1 + contrast / 100) + 0.5 + brightness / 200
        table.append(min(255, max(0, round(x * 255))))
    try:
        from PIL import Image
    except ImportError:  # (sin Pillow: como estaba)
        return data if stride == width * 3 else b"".join(data[r * stride: r * stride + width * 3]
                                                         for r in range(height))
    img = Image.frombuffer("RGB", (width, height), data, "raw", "RGB", stride, 1)
    return img.point(table * 3).tobytes()


def colour(pix: pymupdf.Pixmap, tint: tuple | None, page: pymupdf.Page, scale: float, clip: tuple | None,
           sharpness: tuple = AS_DRAWN) -> tuple[int, bytes] | None:
    """PIX made SHARPNESS sharper and in the colours TINT (with a third element true, its pictures kept as they
    are): (stride, pixels); None if nothing is to be done (PIX as it is). SHARPNESS may carry three more values,
    the levels of brightness, contrast and gamma (see gui/reading.view_sharpness), applied last."""
    levels, sharpness = tuple(sharpness[3:]), tuple(sharpness[:3])
    done = _coloured(pix, tint, page, scale, clip, sharpness)
    if not levels:
        return done
    stride, data = done if done is not None else (pix.stride, bytes(pix.samples))
    return pix.width * 3, levelled(pix.width, pix.height, stride, data, levels)


def _coloured(pix: pymupdf.Pixmap, tint: tuple | None, page: pymupdf.Page, scale: float, clip: tuple | None,
              sharpness: tuple = AS_DRAWN) -> tuple[int, bytes] | None:
    boxes = picture_boxes(page, scale, clip) if tint is not None and len(tint) > 2 and tint[2] else ()
    if sharpness == AS_DRAWN:
        if tint is None:
            return None
        if tint[0] != HUES and not boxes:
            pix.tint_with(tint[0], tint[1])
            return None
        return pix.width * 3, tinted(pix.width, pix.height, pix.stride, bytes(pix.samples), tint, boxes)
    stride, data = sharpen(pix, sharpness)
    if tint is not None:
        data, stride = tinted(pix.width, pix.height, stride, data, tint, boxes), pix.width * 3
    return stride, data


def render(path: str, password: str, stamp: tuple, number: int, scale: float,
           bare: bool = False, clip: tuple | None = None,
           antialias: tuple[int, int] | None = None,
           tint: tuple[int, int] | None = None, sharpness: tuple = AS_DRAWN,
           words: bool = False, backend: str = "mupdf", layers: tuple = (), prints: bool = False,
           pictures: bool = True) -> tuple:
    """Page NUMBER of the document at PATH rendered at SCALE (BARE: without the annotations that
    the window draws itself): its width, height, bytes per line and RGB pixels. CLIP: only that
    part of the page (x0, y0, x1, y1, in points of the page as shown), for a tile of a deep zoom.
    ANTIALIAS: MuPDF's levels of antialiasing of (text, graphics), as the settings say. TINT: (the colour black
    becomes, the colour white becomes), for reading colours (see gui/reading.py). SHARPNESS: the text made sharper
    (see sharpen; Settings > Appearance). WORDS: also the words of the page, as get_text('words') gives them,
    after the pixels (read here, the window needn't read them itself: see PageCanvas.take_words). BACKEND: the
    engine that draws the page (see backends.py; the words are always MuPDF's). LAYERS: those shown or hidden
    in the window (see apply_layers). PRINTS: also the fingerprint of the page (core/pageprint.py), worked out
    here on the file as it is, not in the window, where a page with large pictures held it 20 ms.

    The extras asked for (words, fingerprint) come after the pixels, as a dict."""
    if antialias is not None:
        pymupdf.mupdf.fz_set_text_aa_level(antialias[0])
        pymupdf.mupdf.fz_set_graphics_aa_level(antialias[1])
        # (las líneas más finas que un píxel, de un píxel: las rayas de las tablas y los planos no desaparecen)
        pymupdf.mupdf.fz_set_graphics_min_line_width(float(antialias[2]) if len(antialias) > 2 else 0.0)
    doc = _document(path, password, stamp, bare, pictures)
    if bare and number not in _bare.setdefault(path, set()):
        from ..annotate.annots import remove_editable

        remove_editable(doc, [number])
        _bare[path].add(number)
    if not pictures:  # (View > Hide the pictures: those of this page emptied in the copy, once)
        done = _emptied.setdefault((path, bare, "no pictures"), set())
        if number not in done:
            hide_pictures(doc[number])
            done.add(number)
    apply_layers(doc, layers)
    from .backends import draw

    # Plain RGB, without alpha; the stride (bytes per line) may be more than width * 3.
    pix = draw(doc[number], scale, clip, backend)
    extras = {}
    if words:
        extras["words"] = doc[number].get_text("words", sort=False)
    if prints:
        extras["print"] = _print_of(path, password, stamp, number)
    # Antes del tinte se afila el texto en sus colores, que luego el tinte cambia (colour hace las dos cosas)
    done = colour(pix, tint, doc[number], scale, clip, sharpness)
    more = (extras,) if extras else ()  # (nothing more asked for: the four values alone)
    if done is None:
        return (pix.width, pix.height, pix.stride, bytes(pix.samples), *more)
    stride, data = done
    return (pix.width, pix.height, stride, data, *more)


def _print_of(path: str, password: str, stamp: tuple, number: int) -> bytes | None:
    """The fingerprint of page NUMBER of the file at PATH as it is (not the copy drawn without annotations, nor
    with the window's layers: the same the window would work out)."""
    from .pageprint import Prints

    key = (path, stamp)
    prints = _prints.get(key)
    if prints is None:
        for old in [k for k in _prints if k[0] == path]:
            del _prints[old]  # (an older state of the file)
        prints = _prints[key] = Prints(pymupdf.open(path) if not password else _opened(path, password))
    try:
        return prints.page(number)
    except (RuntimeError, ValueError, IndexError):
        return None


def _opened(path: str, password: str) -> pymupdf.Document:
    doc = pymupdf.open(path)
    doc.authenticate(password)
    return doc
