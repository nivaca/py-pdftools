"""Las páginas escaneadas, limpias: enderezadas, recortadas a su texto, con los pliegos de dos páginas partidos
por el lomo (como la preparación de escaneos de PDF4QT), y con el fondo igualado y sin motas (como la limpieza de
PDFCraft).

Lo primero no vuelve a codificar ninguna imagen: cada página se dibuja pequeña (100 ppp) para medirla, y luego
se enderezan sus contenidos con una rotación alrededor del centro (q … cm … Q), se recorta con /CropBox y un
pliego se hace dos páginas que comparten su contenido, cada una con su mitad. La inclinación es la del OCR
(core/ocr.tilt). El lomo y la caja del texto se hallan por los bordes de la imagen (donde cambia el gris), no por
lo oscuro: así la sombra del lomo y los bordes negros del escáner no cuentan como texto.

Igualar el fondo sí escribe de nuevo las imágenes (en su objeto, con su misma clase de compresión): la luz del
papel se estima en una rejilla gruesa (lo más claro de cada parte, suavizado) y se divide; el gris de una
fotocopia, la sombra del lomo o de una mano quedan blancos. Las imágenes de un bit (ya en blanco y negro) quedan
como están."""

from __future__ import annotations

import dataclasses
import io

import pikepdf
import pymupdf

from ..core.interface import tr
from .crop import pdf_box

DPI = 100  # (the drawing in which each page is measured)
SPREAD = 1.1  # (a page this much wider than tall may be two pages side by side)
MM = 72 / 25.4


class ScanError(Exception):
    pass


@dataclasses.dataclass
class Options:
    straighten: bool = True  # (small tilts: up to 5°, as core/ocr.tilt looks for them)
    crop: bool = True
    margin: float = 3.0  # mm around the text
    split: bool = False
    even: bool = False  # the background made even (pictures written again)
    specks: bool = False  # and the specks taken out


@dataclasses.dataclass
class Plan:
    """What is done to one page: turned ANGLE degrees (counterclockwise, as shown), and the BOXES (as shown,
    after the turn) of the page or pages it becomes (one, or two for a spread; a box may be None: uncropped)."""
    page: int
    angle: float
    boxes: list


def _drawing(page: pymupdf.Page):
    from PIL import Image

    pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    return Image.frombytes("L", (pix.width, pix.height), pix.samples)


def _profile(edges, axis: int, window: int) -> list[float]:
    """The sums of EDGES (a Pillow picture) by column (AXIS 0) or row (1), smoothed over WINDOW pixels."""
    from PIL import Image

    w, h = edges.size
    line = edges.resize((w, 1) if axis == 0 else (1, h), Image.Resampling.BOX)
    values = list(line.tobytes())
    half = max(1, window // 2)
    out = []
    for i in range(len(values)):
        part = values[max(0, i - half):i + half + 1]
        out.append(sum(part) / len(part))
    return out


def _span(profile: list[float], least: int) -> tuple[int, int] | None:
    """From the first to the last run of PROFILE above its threshold that is LEAST long (shorter runs: the edge
    line of a dark border, a speck)."""
    if not profile:
        return None
    ordered = sorted(profile)
    high = ordered[int(len(ordered) * 0.95)]
    threshold = max(high * 0.18, 3.0)
    runs, start = [], None
    for i, v in enumerate(profile + [0.0]):
        if v > threshold and start is None:
            start = i
        elif v <= threshold and start is not None:
            if i - start >= least:
                runs.append((start, i))
            start = None
    return (runs[0][0], runs[-1][1]) if runs else None


def _edges(image):
    """The edges of IMAGE (grey), without those of large dark areas (a scanner's border, the shadow of the
    spine): where no paper is within a few pixels, it isn't text."""
    from PIL import ImageChops, ImageFilter

    flat = even(image)
    edges = flat.filter(ImageFilter.FIND_EDGES)
    # Oscuro del todo en 5 px alrededor: no es letra (las letras tienen papel cerca); y bastante más, su orilla
    dark = flat.filter(ImageFilter.MaxFilter(5)).point(lambda v: 255 if v < 110 else 0)
    dark = dark.filter(ImageFilter.MaxFilter(15))
    return ImageChops.subtract(edges, dark)


def gutter(image) -> int | None:
    """The column of IMAGE (grey) between two pages side by side: the quietest near the middle; None if the
    picture is not wider than tall."""
    w, h = image.size
    if w < h * SPREAD:
        return None
    profile = _profile(_edges(image), 0, max(3, w // 50))
    low, high = int(w * 0.35), int(w * 0.65)
    middle = profile[low:high]
    return low + min(range(len(middle)), key=middle.__getitem__) if middle else None


def text_box(image, margin_px: float = 0) -> tuple[int, int, int, int] | None:
    """The box of IMAGE (grey) that has text: by its edges, without dark borders or stray specks."""
    edges = _edges(image)
    w, h = image.size
    # (un borde de 1,5 % se ignora: la línea donde acaba el papel)
    inner = edges.crop((int(w * 0.015), int(h * 0.015), w - int(w * 0.015), h - int(h * 0.015)))
    dx, dy = int(w * 0.015), int(h * 0.015)
    cols = _span(_profile(inner, 0, max(3, w // 100)), max(2, w // 60))
    rows = _span(_profile(inner, 1, max(3, h // 100)), max(2, h // 80))
    if cols is None or rows is None:
        return None
    return (max(0, int(cols[0] + dx - margin_px)), max(0, int(rows[0] + dy - margin_px)),
            min(w, int(cols[1] + dx + margin_px)), min(h, int(rows[1] + dy + margin_px)))


def plan(page: pymupdf.Page, options: Options) -> Plan:
    """What OPTIONS would do to PAGE (see Plan)."""
    from PIL import Image

    from ..core.ocr import tilt

    image = _drawing(page)
    angle = 0.0
    if options.straighten:
        # (medida en la parte de dentro, con el fondo igualado: los bordes negros y la sombra del lomo la engañan)
        w, h = image.size
        angle = tilt(even(image).crop((int(w * 0.1), int(h * 0.1), int(w * 0.9), int(h * 0.9))))
        if angle:
            image = image.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=255)
    scale = 72 / DPI
    w, h = image.size
    parts = [(0, w)]
    if options.split:
        at = gutter(image)
        if at is not None:
            parts = [(0, at), (at, w)]
    boxes = []
    for x0, x1 in parts:
        box = (x0, 0, x1, h)
        if options.crop:
            found = text_box(image.crop((x0, 0, x1, h)), options.margin * MM / scale)
            if found is not None:
                box = (x0 + found[0], found[1], x0 + found[2], found[3])
        r = page.rect
        boxes.append((max(r.x0, box[0] * scale), max(r.y0, box[1] * scale), min(r.x1, box[2] * scale),
                      min(r.y1, box[3] * scale)))
    whole = len(parts) == 1 and not options.crop
    return Plan(page.number, angle, [None] if whole else boxes)


def _plan_file(path: str, password: str, number: int, options: Options) -> Plan:
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            doc.authenticate(password)
        return plan(doc[number], options)


def plans(path, password: str, pages: list[int], options: Options, progress=None, workers: int | None = None
          ) -> list[Plan] | None:
    """The plans of PAGES of the PDF at PATH, measured in processes of their own (each page takes a moment);
    PROGRESS(done, of) may return False to stop (then None)."""
    import concurrent.futures
    import multiprocessing
    import os

    workers = workers or max(1, min(len(pages), (os.cpu_count() or 2) // 2))
    if workers == 1 or len(pages) < 3:
        out = []
        for done, n in enumerate(pages):
            out.append(_plan_file(str(path), password, n, options))
            if progress is not None and progress(done + 1, len(pages)) is False:
                return None
        return out
    found: dict[int, Plan] = {}
    with concurrent.futures.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = {pool.submit(_plan_file, str(path), password, n, options): n for n in pages}
        for future in concurrent.futures.as_completed(futures):
            found[futures[future]] = future.result()
            if progress is not None and progress(len(found), len(pages)) is False:
                for f in futures:
                    f.cancel()
                return None
    return [found[n] for n in pages]


def turn_matrix(page: pymupdf.Page, angle: float) -> tuple:
    """The cm (in the PDF's user space) that turns PAGE's content ANGLE degrees counterclockwise, as shown, around
    the middle of the page."""
    import math

    from ..core.pageobjects import user_change

    t = math.radians(angle)
    c, s = math.cos(t), math.sin(t)
    r = page.rect
    cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
    # Girar en sentido contrario al reloj tal como se ve (la y hacia abajo), alrededor del centro
    shown = (c, -s, s, c, cx - c * cx - s * cy, cy + s * cx - c * cy)
    return user_change(page, shown)


def apply(pdf: pikepdf.Pdf, doc: pymupdf.Document, found: list[Plan]) -> int:
    """The PLANS made on PDF (pikepdf; DOC is the same document in PyMuPDF, for the geometry): the content turned,
    the pages cropped, spreads made two pages. How many pages there are afterwards more than before."""
    added = 0
    for p in sorted(found, key=lambda p: p.page, reverse=True):
        page = pdf.pages[p.page]
        mpage = doc[p.page]
        if p.angle:
            m = turn_matrix(mpage, p.angle)
            head = pdf.make_stream(b"q " + " ".join(f"{v:.6f}" for v in m).encode() + b" cm\n")
            tail = pdf.make_stream(b"\nQ\n")
            contents = page.obj.get("/Contents")
            old = list(contents) if isinstance(contents, pikepdf.Array) else ([contents] if contents is not None else [])
            page.obj.Contents = pikepdf.Array([head, *old, tail])
        boxes = [pdf_box(mpage, b) if b is not None else None for b in p.boxes]
        if boxes[0] is not None:
            page.obj.CropBox = pikepdf.Array(boxes[0])
        for extra in boxes[1:]:
            # (la otra mitad del pliego: una copia de la página, que comparte su contenido)
            pdf.pages.insert(p.page + 1, pdf.pages[p.page])
            if extra is not None:
                pdf.pages[p.page + 1].obj.CropBox = pikepdf.Array(extra)
            added += 1
    return added


# ----------------------------------------------------------------- the background made even (PDFCraft)

def even(image, specks: bool = False):
    """IMAGE (Pillow, L or RGB) with the light of its paper divided out: the paper white, the ink as dark as
    it was against its own paper; SPECKS: a 3×3 median too."""
    from PIL import Image, ImageFilter, ImageMath, ImageOps

    gray = image.convert("L")
    w, h = gray.size
    step = max(1, min(w, h) // 64)
    # La luz del papel: lo más claro de cada parte de una rejilla gruesa, suavizado
    light = gray.reduce(step).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1))
    light = light.resize((w, h), Image.Resampling.BILINEAR)

    def divided(band):
        return ImageMath.lambda_eval(lambda e: e["convert"](e["min"](e["a"] * 255 / (e["b"] + 1), 255), "L"),
                                     a=band, b=light)

    if image.mode == "L":
        out = divided(gray)
    else:
        out = Image.merge("RGB", [divided(b) for b in image.convert("RGB").split()])
    out = ImageOps.autocontrast(out, cutoff=0.5)
    if specks:
        out = out.filter(ImageFilter.MedianFilter(3))
    return out


def clean_images(doc: pymupdf.Document, pages: list[int], specks: bool = False) -> tuple[int, int]:
    """The pictures shown on PAGES of DOC made even (see even), each written again in its own object, as JPEG if
    it was one, else losslessly. Returns (pictures cleaned, pictures left as they were)."""
    from PIL import Image

    from .reduce import _flate, _kept_keys, _key, _write

    done = left = 0
    seen: set[int] = set()
    for n in pages:
        for info in doc[n].get_images(full=True):
            xref = info[0]
            if xref in seen:
                continue
            seen.add(xref)
            if _key(doc, xref, "BitsPerComponent")[1] == "1" or _key(doc, xref, "ImageMask")[1] == "true":
                left += 1
                continue
            try:
                pix = pymupdf.Pixmap(doc, xref)
                if pix.alpha:
                    pix = pymupdf.Pixmap(pix, 0)
                if pix.n not in (1, 3):
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            except (RuntimeError, ValueError):
                left += 1
                continue
            mode = "L" if pix.n == 1 else "RGB"
            image = even(Image.frombytes(mode, (pix.width, pix.height), pix.samples), specks)
            if "DCT" in _key(doc, xref, "Filter")[1]:
                out = io.BytesIO()
                image.save(out, "JPEG", quality=85)
                data, filter_, parms = out.getvalue(), "/DCTDecode", "null"
            else:  # (sin pérdida: con Flate, y los predictores de PNG si la hacen más pequeña)
                data, parms = _flate(image.tobytes(), image.width, image.height, mode)
                filter_ = "/FlateDecode"
            _write(doc, xref, image.width, image.height, mode == "L", data, filter_, parms, _kept_keys(doc, xref))
            done += 1
    return done, left


def describe(found: list[Plan]) -> str:
    turned = sum(1 for p in found if p.angle)
    split = sum(1 for p in found if len(p.boxes) > 1)
    cropped = sum(1 for p in found if p.boxes and p.boxes[0] is not None)
    return tr("{turned} straightened, {cropped} cropped, {split} split", turned=turned, cropped=cropped, split=split)
