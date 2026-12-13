"""Making a PDF smaller: its pictures drawn again at a lower resolution (only those above a limit, measured
as they are shown on the page, not as they are stored) and compressed more; its fonts reduced to the
characters used; what nothing uses taken out; and the rest compressed, objects in streams too. The file is
not changed: a copy is written. where() says where the bytes of a file go (pictures, fonts, the pages'
content, the rest), to know what is worth reducing."""

from __future__ import annotations

import base64
import dataclasses
import io
import math
import os
import re
import tempfile
import zlib
from pathlib import Path

import pymupdf

from ..core import pdfdoc
from ..core import progress as steps  # (otro nombre: algunas funciones reciben un progress suyo)
from ..core.interface import N_, tr
from ..core.replacing import replace


class ReduceError(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Options:
    dpi: int = 150  # pictures above DPI * 1.5 are drawn again at DPI (0: pictures left as they are)
    quality: int = 75  # of the JPEG of the pictures drawn again (1-100)
    gray: bool = False  # las imágenes en color, en gris
    fonts: bool = True  # las fuentes reducidas a los caracteres usados
    bitonal: str = ""  # escaneos de texto en blanco y negro: "otsu" (un gris para todo), "adaptive" (luz desigual)


# (clave, nombre, qué hace, sus opciones)
LEVELS = [
    ("high", N_("Good quality"), N_("Pictures down to 220 dpi: as good on paper, a little smaller"),
     Options(220, 85)),
    ("medium", N_("Medium"), N_("Pictures down to 150 dpi: good on screen and on most printers"), Options(150, 75)),
    ("small", N_("Smallest"), N_("Pictures down to 96 dpi, more compressed: for the screen, and to send by mail"),
     Options(96, 60)),
    ("bitonal", N_("Text scans in black and white"),
     N_("Grey or colour scans of text made black and white (one bit, CCITT G4): far smaller and sharp; "
        "photographs are left as they are"), Options(0, 0, bitonal="otsu")),
    ("bitonal-uneven", N_("Text scans in black and white, uneven light"),
     N_("The same, with the grey that parts ink from paper found in each part of the page: for a shadow at the "
        "fold, a darker corner"), Options(0, 0, bitonal="adaptive")),
    ("lossless", N_("Without touching the pictures"), N_("Only fonts, unused objects and compression: nothing "
                                                         "changes in how it looks"), Options(0, 0)),
]
KINDS = [("images", N_("Pictures")), ("fonts", N_("Fonts")), ("content", N_("Content of the pages")),
         ("other", N_("The rest"))]


def options_of(level: str) -> Options:
    return next(o for k, _, _, o in LEVELS if k == level)


def _open(path: Path, password: str) -> pymupdf.Document:
    return pdfdoc.open_pdf(path, password, ReduceError, ReduceError)


def where(path: Path, password: str = "") -> dict[str, int]:
    """{kind of KINDS: bytes} of the PDF at PATH (its streams as stored; the rest of the file is 'other')."""
    with _open(path, password) as doc:
        contents = {x for page in doc for x in page.get_contents()}
        found = {k: 0 for k, _ in KINDS}
        for xref in range(1, doc.xref_length()):
            try:
                if not doc.xref_is_stream(xref):
                    continue
                size = len(doc.xref_stream_raw(xref))
            except (RuntimeError, ValueError):
                continue
            subtype = doc.xref_get_key(xref, "Subtype")[1]
            if subtype == "/Image":
                kind = "images"
            elif xref in contents:
                kind = "content"
            elif subtype in ("/Type1C", "/CIDFontType0C", "/OpenType") or \
                    doc.xref_get_key(xref, "Length1")[0] != "null":
                kind = "fonts"
            else:
                kind = "other"
            found[kind] += size
    total = path.stat().st_size
    found["other"] += max(0, total - sum(found.values()))
    return found


def _shown_dpi(doc: pymupdf.Document) -> dict[int, float]:
    """{xref: the lowest resolution it is shown at, in dots per inch} of the pictures drawn on the pages (also
    inside forms). A picture shown twice counts at its largest showing, so that none comes out blurred (as
    PDFCraft measures); and each showing by its coarser side, for a picture stretched more one way than the
    other. A picture never found (in a pattern, in an annotation) is not there, and is left as it is. If a
    page can't be read, nothing is: a picture could be shown larger there.

    Each showing is matched to its picture by its size among those the page lists, without decoding any:
    get_image_info(xrefs=True) decodes every picture to know which it is (half a minute for a scanned book).
    Two pictures of one size on a page both take the lower resolution of their showings: they may keep more
    pixels than they need, never fewer."""
    found: dict[int, float] = {}
    for page in doc:
        try:
            infos = page.get_image_info()
            listed = page.get_images(full=True)
        except (RuntimeError, ValueError):
            return {}
        sizes: dict[tuple[int, int], list[int]] = {}
        for item in listed:
            sizes.setdefault((item[2], item[3]), []).append(item[0])
        for info in infos:
            xrefs = sizes.get((info["width"], info["height"]))
            if not xrefs:  # (una imagen en línea, dentro del contenido de la página: no se toca)
                continue
            a, b, c, d = info["transform"][:4]
            wide, high = math.hypot(a, b) / 72, math.hypot(c, d) / 72  # (shown, in inches)
            if wide <= 0 or high <= 0:
                continue
            dpi = min(info["width"] / wide, info["height"] / high)
            for xref in xrefs:
                found[xref] = min(found.get(xref, dpi), dpi)
    return found


def _key(doc: pymupdf.Document, xref: int, name: str) -> tuple[str, str]:
    try:
        return doc.xref_get_key(xref, name)
    except (RuntimeError, ValueError):
        return "null", "null"


def _filters(doc: pymupdf.Document, xref: int) -> list[str]:
    """The filters of the stream XREF, in order ('/FlateDecode'...), with their short names made long."""
    kind, value = _key(doc, xref, "Filter")
    if kind == "name":
        names = [value]
    elif kind == "array":
        names = ["/" + n for n in value.strip("[] ").replace("/", " /").split() if n.startswith("/") and n != "/"]
        names = [n.replace("//", "/") for n in names]
    else:
        return []
    return [SHORT_FILTERS.get(n, n) for n in names]


# (los nombres cortos de los filtros, que solo se permiten en las imágenes en línea pero algunos programas escriben)
SHORT_FILTERS = {"/Fl": "/FlateDecode", "/LZW": "/LZWDecode", "/A85": "/ASCII85Decode", "/AHx": "/ASCIIHexDecode",
                 "/RL": "/RunLengthDecode", "/DCT": "/DCTDecode", "/CCF": "/CCITTFaxDecode"}
TINY = 64 * 64  # pixels: a picture smaller than this is not stored again unless drawn smaller (JPEG blurs an icon)
MAX_PIXELS = 80_000_000  # (a picture larger than this is left as it is: decoding it would take too much memory)


def _picture(doc: pymupdf.Document, xref: int, gray: bool) -> pymupdf.Pixmap | None:
    """The picture XREF decoded, without alpha, in RGB or grey (grey if GRAY, or if it was grey); None if MuPDF
    can't read it, or if it is in CMYK, Lab or another space and GRAY was not asked (as PDFCraft: made RGB, its
    colours would change)."""
    try:
        pix = pymupdf.Pixmap(doc, xref)
    except (RuntimeError, ValueError):
        return None
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    if gray and pix.n != 1:
        pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
    elif pix.colorspace is None or pix.n not in (1, 3):
        return None
    return pix


def _image_of(pix: pymupdf.Pixmap):
    """PIX as a Pillow picture (grey or RGB)."""
    from PIL import Image

    return Image.frombytes("L" if pix.n == 1 else "RGB", (pix.width, pix.height), pix.samples)


def _jpeg(image, quality: int) -> bytes:
    """IMAGE (Pillow) as a JPEG of QUALITY, its Huffman tables made for it (a few per cent smaller), without
    profile or metadata."""
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()


def _flate(samples: bytes, width: int, height: int, mode: str) -> tuple[bytes, str]:
    """SAMPLES (rows of a picture of Pillow's MODE: 'L', 'RGB' or '1') compressed with Flate, plain or with the
    PNG predictors, whichever is smaller (as PDFCraft's predict.rs in its Auto mode): (the data, its
    /DecodeParms, or 'null')."""
    from PIL import Image

    plain = zlib.compress(samples, 9)
    try:
        out = io.BytesIO()
        Image.frombytes(mode, (width, height), samples).save(out, "PNG", compress_level=9)
    except (ValueError, OSError):
        return plain, "null"
    # (los trozos IDAT de un PNG, juntos, son un flujo de zlib con un byte de predictor delante de cada fila: lo
    # mismo que un flujo de PDF con /Predictor 15)
    png, at, chunks = out.getvalue(), 8, []
    while at + 8 <= len(png):
        size = int.from_bytes(png[at:at + 4], "big")
        if png[at + 4:at + 8] == b"IDAT":
            chunks.append(png[at + 8:at + 8 + size])
        at += 12 + size
    predicted = b"".join(chunks)
    if not predicted or len(predicted) >= len(plain):
        return plain, "null"
    colors, bits = {"L": (1, 8), "RGB": (3, 8), "1": (1, 1)}[mode]
    return predicted, f"<</Predictor 15/Colors {colors}/BitsPerComponent {bits}/Columns {width}>>"


def _write(doc: pymupdf.Document, xref: int, width: int, height: int, gray: bool, data: bytes, filter_: str,
           parms: str, keep: str, bits: int = 8) -> None:
    """Replace the picture XREF by one of WIDTH × HEIGHT, grey or RGB, of BITS per sample, stored as DATA with
    FILTER_ and its PARMS, keeping the keys in KEEP ('/SMask 12 0 R/Interpolate true...')."""
    space = "/DeviceGray" if gray else "/DeviceRGB"
    doc.update_object(xref, f"<</Type/XObject/Subtype/Image/Width {width}/Height {height}"
                            f"/ColorSpace{space}/BitsPerComponent {bits}{keep}>>")
    # update_stream quita /Filter al no comprimir: el filtro se pone después.
    doc.update_stream(xref, data, compress=False)
    doc.xref_set_key(xref, "Filter", filter_)
    doc.xref_set_key(xref, "DecodeParms", parms)


def _kept_keys(doc: pymupdf.Document, xref: int) -> str:
    """The keys of the picture XREF that its new version keeps: its soft mask (a picture of its own, which may
    have other dimensions), a stencil mask, how it is smoothed and its rendering intent."""
    out = ""
    for name in ("SMask", "Mask", "Interpolate", "Intent"):
        kind, value = _key(doc, xref, name)
        if kind != "null" and not (name == "Mask" and kind == "array"):
            out += f"/{name} {value}"
    return out


def _pixels(doc: pymupdf.Document, xrefs) -> dict[int, int]:
    """The pixels of each picture XREFS (at least 1): what the time of drawing it again goes by."""
    out = {}
    for xref in xrefs:
        try:
            out[xref] = max(1, int(_key(doc, xref, "Width")[1]) * int(_key(doc, xref, "Height")[1]))
        except (ValueError, TypeError):  # (un tamaño que no es un número: cuenta como una imagen pequeña)
            out[xref] = 1
    return out


def _report_picture(i: int, count: int, xref: int, pixels: dict[int, int], done: list[int]) -> None:
    """Picture I + 1 of COUNT begins: the count for the text, the pixels done for the bar. DONE, kept by the
    caller: [the pixels done so far, those of all the pictures]."""
    if len(done) == 1:
        done.append(sum(pixels.values()))
    steps.report(i, count, tr("picture {number}", number=i + 1), amount=(done[0], done[1]))
    done[0] += pixels[xref]


def _only_black_and_white(image) -> bool:
    """Whether IMAGE (Pillow, grey or RGB) has only black and white pixels: then one bit says it all."""
    colours = image.getcolors(2)
    if colours is None:
        return False
    allowed = {0, 255} if image.mode == "L" else {(0, 0, 0), (255, 255, 255)}
    return all(c in allowed for _, c in colours)


def _one_bit(image):
    """IMAGE (Pillow, of only black and white) in one bit, without dithering."""
    from PIL import Image

    return image.convert("L").point(lambda v: 255 if v else 0).convert("1", dither=Image.Dither.NONE)


def _store_one_bit(doc: pymupdf.Document, xref: int, image, before: int, keep: str, packed: bool) -> bool:
    """IMAGE (Pillow, mode '1') stored as the picture XREF, in grey of one bit, as CCITT G4, or, if PACKED (made
    from a picture of more bits) or drawn smaller, as one bit with Flate, whichever is smaller; only if smaller
    than BEFORE, the bytes it had. Whether it was."""
    coded = g4(image)
    flate, parms = _flate(image.tobytes(), image.width, image.height, "1") if packed else (b"", "null")
    if packed and len(flate) < len(coded):
        data, filter_ = flate, "/FlateDecode"
    else:
        data, filter_ = coded, "/CCITTFaxDecode"
        parms = f"<</K -1/Columns {image.width}/Rows {image.height}/BlackIs1 true>>"
    if len(data) >= before:
        return False
    _write(doc, xref, image.width, image.height, True, data, filter_, parms, keep, bits=1)
    return True


def _rewrite_pictures(doc: pymupdf.Document, options: Options, shown: dict[int, float]) -> int:
    """The pictures shown above 1.5 times OPTIONS.dpi drawn again at that resolution (bicubic), as JPEG; the
    others stored as JPEG too, only when that is smaller (none of that with dpi 0); all in grey if
    OPTIONS.gray (without dpi, kept lossless, with Flate). A picture of only black and white pixels is stored
    in one bit, without loss (see _black_and_white). Returns how many were stored again.

    Only the objects of the pictures are written: the pages' content is never touched. (MuPDF's own
    rewrite_images, used before, passes every content stream through its filter, which lost fill colours
    that a 'Q' restored: a white box behind a logo came out black.) Left as they are, as PDFCraft leaves them:
    pictures in black and white (one bit: see _black_and_white), stencil masks, pictures with colour-key
    masking or a decode array, those used only as the soft mask of another, those of more or less than eight
    bits a sample, CMYK and Lab ones (unless made grey), JPEG 2000 and JBIG2, tiny ones that are not drawn
    smaller, huge ones, and those MuPDF can't read."""
    masks = {int(v.split()[0]) for x in shown for k, v in [_key(doc, x, "SMask")] if k == "xref"}
    threshold = options.dpi * 1.5
    made = 0
    # (la barra avanza por los píxeles: unas imágenes toman segundos y otras nada)
    pixels, done = _pixels(doc, shown), [0]
    for i, (xref, dpi) in enumerate(shown.items()):
        _report_picture(i, len(shown), xref, pixels, done)
        if xref in masks or _key(doc, xref, "ImageMask")[1] == "true" or _key(doc, xref, "Mask")[0] == "array":
            continue
        if _key(doc, xref, "Subtype")[1] != "/Image" or _key(doc, xref, "BitsPerComponent")[1] != "8":
            continue
        if _key(doc, xref, "Decode")[0] != "null" or pixels[xref] > MAX_PIXELS:
            continue
        if {"/JPXDecode", "/JBIG2Decode"} & set(_filters(doc, xref)):
            continue
        jpeg = "/DCTDecode" in _filters(doc, xref)
        if not options.dpi and not options.gray and jpeg:
            continue  # (un JPEG nunca es solo blanco y negro: sus bordes dejan grises; no se decodifica en balde)
        try:
            before = len(doc.xref_stream_raw(xref))
        except (RuntimeError, ValueError):
            continue
        pix = _picture(doc, xref, options.gray)
        if pix is None:
            continue
        image = _image_of(pix)
        # Solo blanco y negro (un escaneo de texto ya limpio, un dibujo de líneas): un bit, sin pérdida
        if not jpeg and _only_black_and_white(image):
            made += _store_one_bit(doc, xref, _one_bit(image), before, _kept_keys(doc, xref), packed=True)
            continue
        if not options.dpi and not options.gray:
            continue
        smaller = bool(options.dpi) and dpi > threshold
        if smaller:
            width = max(1, round(pix.width * options.dpi / dpi))
            height = max(1, round(pix.height * options.dpi / dpi))
            smaller = (width, height) != (pix.width, pix.height)
        if not smaller and pixels[xref] < TINY:
            continue  # (un icono, una raya: no gana nada, y el JPEG lo emborronaría)
        if smaller:
            from PIL import Image

            image = image.resize((width, height), Image.Resampling.BICUBIC)
        was_gray = pix.n == 1 and not options.gray
        keep = _kept_keys(doc, xref)
        if options.dpi:
            data = _jpeg(image, options.quality)
            # (una imagen que crecería se deja como está; la que se redujo, también si no ganó nada)
            if len(data) >= before:
                continue
            mask = _key(doc, xref, "SMask")
            _write(doc, xref, image.width, image.height, image.mode == "L", data, "/DCTDecode", "null", keep)
            if smaller and mask[0] == "xref":
                _shrink_mask(doc, int(mask[1].split()[0]), image.width, image.height)
            made += 1
        elif not was_gray and image.mode == "L":  # (solo gris, sin pérdida)
            data, parms = _flate(image.tobytes(), image.width, image.height, "L")
            if len(data) < before:
                _write(doc, xref, image.width, image.height, True, data, "/FlateDecode", parms, keep)
                made += 1
    return made


# ----------------------------------------------------------------- black and white, without loss (PDFCraft)

MONO_DPI = 300  # a black-and-white picture shown above MONO_ABOVE is drawn again at this resolution...
MONO_ABOVE = 450  # ...(text in a scan stays sharp at 300)
MONO_SKIPPED = {"/JBIG2Decode", "/JPXDecode", "/DCTDecode"}


def _dark_is_one(doc: pymupdf.Document, xref: int) -> bool | None:
    """Whether the sample 1 is the dark one (ink) in the black-and-white picture XREF: in grey (or a stencil
    mask, whose 0 paints) with its decode array; None if that can't be known (another colour space)."""
    stencil = _key(doc, xref, "ImageMask")[1] == "true"
    space = _key(doc, xref, "ColorSpace")[1]
    if not stencil and space not in ("/DeviceGray", "/CalGray", "/G"):
        return None
    decode = _key(doc, xref, "Decode")[1].strip("[] ").split()
    return decode[:2] == ["1", "0"]


def _downsampled_bits(image, width: int, height: int, dark_is_one: bool):
    """IMAGE (Pillow, mode '1') at WIDTH × HEIGHT, each new pixel the sample that covers more of it (on a tie,
    the dark one), as PDFCraft's downsample_bits; None if it is a halftone or a dither, which that would turn
    solid: more than half of the new pixels cover both samples, or a square of four of them does."""
    from PIL import Image, ImageChops

    mean = image.convert("L").resize((width, height), Image.Resampling.BOX)
    # (mezclado: ni todo 0 ni todo 1)
    mixed = mean.point(lambda v: 255 if 0 < v < 255 else 0).convert("1", dither=Image.Dither.NONE)
    histogram = mixed.histogram()
    if histogram[-1] * 2 > width * height:
        return None
    if width > 1 and height > 1:
        # (un cuadrado de cuatro mezclados: el y sus vecinos de la derecha, de abajo y de la diagonal)
        square = ImageChops.logical_and(
            ImageChops.logical_and(mixed.crop((0, 0, width - 1, height - 1)), mixed.crop((1, 0, width, height - 1))),
            ImageChops.logical_and(mixed.crop((0, 1, width - 1, height)), mixed.crop((1, 1, width, height))))
        if square.getbbox() is not None:
            return None
    # El 1 cuando cubre más que el 0 (la mitad, 127,5 de 255, redondeada: un empate va al oscuro)
    limit = 127 if dark_is_one else 129
    return mean.point(lambda v: 255 if v >= limit else 0).convert("1", dither=Image.Dither.NONE)


def _black_and_white(doc: pymupdf.Document, options: Options, shown: dict[int, float]) -> int:
    """Every picture of one bit (stencil masks, and the masks of pictures, too) stored again as CCITT G4 when that
    is smaller, without loss: as fax, Flate, LZW or with nothing it is often several times larger. Those shown
    above MONO_ABOVE are drawn at MONO_DPI first (not with dpi 0, nor those with a soft mask, nor halftones),
    when it is known which sample is ink. JBIG2 and G4 pictures that are not drawn smaller are left as they are.
    Returns how many were stored again."""
    found = []
    for xref in range(1, doc.xref_length()):
        try:
            if _key(doc, xref, "Subtype")[1] != "/Image" or not doc.xref_is_stream(xref):
                continue
        except (RuntimeError, ValueError):
            continue
        if _key(doc, xref, "BitsPerComponent")[1] == "1" or _key(doc, xref, "ImageMask")[1] == "true":
            found.append(xref)
    from PIL import Image

    made = 0
    pixels, done = _pixels(doc, found), [0]
    for i, xref in enumerate(found):
        _report_picture(i, len(found), xref, pixels, done)
        filters = _filters(doc, xref)
        if MONO_SKIPPED & set(filters) or pixels[xref] > MAX_PIXELS * 8:
            continue
        dpi = shown.get(xref, 0)
        dark = _dark_is_one(doc, xref)
        smaller = bool(options.dpi) and dpi > MONO_ABOVE and dark is not None and _key(doc, xref, "SMask")[0] == "null"
        fax = filters == ["/CCITTFaxDecode"]
        k = re.search(r"/K\s*(-?\d+)", _key(doc, xref, "DecodeParms")[1])
        if fax and not smaller and k is not None and int(k.group(1)) < 0:
            continue  # (ya es G4: solo se decodifica para dibujarla más pequeña)
        try:
            width, height = int(_key(doc, xref, "Width")[1]), int(_key(doc, xref, "Height")[1])
            before = len(doc.xref_stream_raw(xref))
            samples = doc.xref_stream(xref)
        except (RuntimeError, ValueError):
            continue
        stride = (width + 7) // 8
        if width <= 0 or height <= 0 or len(samples) < stride * height:
            continue
        image = Image.frombytes("1", (width, height), samples[:stride * height])
        if smaller:
            new = _downsampled_bits(image, max(1, round(width * MONO_DPI / dpi)), max(1, round(height * MONO_DPI / dpi)),
                                    dark)
            smaller = new is not None
            if smaller:
                image = new
        coded = g4(image)
        if smaller:  # (dibujada más pequeña, también con Flate, si es menor)
            flate, parms = _flate(image.tobytes(), image.width, image.height, "1")
        if smaller and len(flate) < len(coded):
            data, filter_ = flate, "/FlateDecode"
        else:
            data, filter_ = coded, "/CCITTFaxDecode"
            parms = f"<</K -1/Columns {image.width}/Rows {image.height}/BlackIs1 true>>"
        if len(data) >= before:
            continue
        # Las demás claves se quedan (su espacio de color, su decode, si es una máscara): las muestras significan lo
        # mismo
        doc.update_stream(xref, data, compress=False)
        doc.xref_set_key(xref, "Filter", filter_)
        doc.xref_set_key(xref, "DecodeParms", parms)
        if smaller:
            doc.xref_set_key(xref, "Width", str(image.width))
            doc.xref_set_key(xref, "Height", str(image.height))
        made += 1
    return made


# ----------------------------------------------------------------- text scans in black and white (PDF4QT)

BITONAL_DPI = 150  # (a picture shown at less than this is not made black and white: letters would break up)
MIDTONES = 0.3  # (a picture with more than this share of mid greys is a photograph: left as it is)
WINDOW = 31  # pixels: the side of the square whose mean grey decides each pixel, with uneven light
OFFSET = 12  # (how much darker than its surroundings a pixel must be, with uneven light, to be ink)


def photograph(image) -> bool:
    """Whether IMAGE (Pillow, grey) looks like a photograph rather than a page of text: many greys halfway
    between ink and the paper around them. (Against the paper of each part, not against white: a page in uneven
    light, its paper grey at the fold, is still text.)"""
    from PIL import ImageFilter

    small = image.reduce(4) if min(image.size) >= 64 else image
    # El papel de cada parte: lo más claro de su entorno, suavizado
    paper = small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.BoxBlur(4))
    half = 0
    for v, p in zip(small.tobytes(), paper.tobytes()):
        if p and 0.3 < v / p < 0.8:  # (ni papel ni tinta)
            half += 1
    return half / max(1, small.width * small.height) > MIDTONES


def bitonal(image, how: str = "otsu"):
    """IMAGE (Pillow, grey) in black and white (mode '1'): with one grey for all (Otsu), or, HOW 'adaptive',
    each pixel against the mean of its surroundings (and never ink if it is nearly white)."""
    from PIL import Image, ImageChops, ImageFilter

    from ..core.ocr import otsu

    if how == "adaptive":
        # (negro donde el píxel es más oscuro que su entorno en OFFSET, y no casi blanco)
        mean = image.filter(ImageFilter.BoxBlur(WINDOW // 2))
        darker = ImageChops.subtract(mean, image)  # (cuánto más oscuro que su entorno; 0 si más claro)
        ink = darker.point(lambda v: 255 if v > OFFSET else 0)
        light = image.point(lambda v: 255 if v > 235 else 0)
        black = ImageChops.subtract(ink, light)
        return ImageChops.invert(black).convert("1", dither=Image.Dither.NONE)
    level = otsu(image)
    return image.point(lambda v: 255 if v > level else 0).convert("1", dither=Image.Dither.NONE)


def g4(image) -> bytes:
    """IMAGE (Pillow, mode '1') coded as CCITT group 4, as a PDF stream wants it (one strip of a TIFF)."""
    from PIL import Image

    out = io.BytesIO()
    image.save(out, "TIFF", compression="group4", tiffinfo={278: image.height})
    out.seek(0)
    tiff = Image.open(out)
    offset, length = tiff.tag_v2[273], tiff.tag_v2[279]
    offset = offset[0] if isinstance(offset, tuple) else offset
    length = length[0] if isinstance(length, tuple) else length
    return out.getvalue()[offset:offset + length]


def _make_bitonal(doc: pymupdf.Document, options: Options, shown: dict[int, float]) -> int:
    """The pictures of text scans (grey or colour, not photographs, shown at BITONAL_DPI at least) made black and
    white, each stored as CCITT G4 or as one bit compressed with Flate, whichever is smaller, and only if it is
    smaller than before. Returns how many."""
    try:
        from PIL import Image
    except ImportError:
        raise ReduceError(tr("Making scans black and white needs Pillow")) from None
    masks = {int(v.split()[0]) for x in shown for k, v in [_key(doc, x, "SMask")] if k == "xref"}
    made = 0
    pixels, done = _pixels(doc, shown), [0]
    for i, (xref, dpi) in enumerate(shown.items()):
        _report_picture(i, len(shown), xref, pixels, done)
        if dpi < BITONAL_DPI or xref in masks or _key(doc, xref, "ImageMask")[1] == "true" or \
                _key(doc, xref, "Mask")[0] == "array" or _key(doc, xref, "BitsPerComponent")[1] == "1" or \
                _key(doc, xref, "SMask")[0] == "xref":
            continue
        try:
            before = len(doc.xref_stream_raw(xref))
        except (RuntimeError, ValueError):
            continue
        pix = _picture(doc, xref, True)
        if pix is None:
            continue
        image = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        if photograph(image):
            continue
        bw = bitonal(image, options.bitonal)
        keep = "".join(f"/{n} {v}" for n in ("Interpolate", "Intent") for k, v in [_key(doc, xref, n)] if k != "null")
        # (el más pequeño de los dos: G4, o un bit por píxel con Flate, y solo si es menor que antes)
        if not _store_one_bit(doc, xref, bw, before, keep, packed=True):
            continue
        made += 1
    return made


def _shrink_mask(doc: pymupdf.Document, xref: int, width: int, height: int) -> None:
    """The soft mask XREF drawn again at WIDTH × HEIGHT (its picture's new size), if it was larger; kept
    without loss, with Flate (and the PNG predictors, when smaller)."""
    try:
        mask = pymupdf.Pixmap(doc, xref)
    except (RuntimeError, ValueError):
        return
    if mask.n != 1 or mask.alpha or mask.width <= width:
        return
    small = pymupdf.Pixmap(mask, width, height, None)
    keep = "".join(f"/{n} {v}" for n in ("Matte", "Interpolate") for k, v in [_key(doc, xref, n)] if k != "null")
    data, parms = _flate(small.samples, width, height, "L")
    doc.update_object(xref, f"<</Type/XObject/Subtype/Image/Width {width}/Height {height}"
                            f"/ColorSpace/DeviceGray/BitsPerComponent 8{keep}>>")
    doc.update_stream(xref, data, compress=False)
    doc.xref_set_key(xref, "Filter", "/FlateDecode")
    doc.xref_set_key(xref, "DecodeParms", parms)


# ----------------------------------------------------------------- what nothing needs (PDFCraft)

GENERAL = {"/FlateDecode", "/LZWDecode", "/ASCII85Decode", "/ASCIIHexDecode", "/RunLengthDecode"}
ASCII = {"/ASCII85Decode", "/ASCIIHexDecode"}
NAME = re.compile(rb"/([^\s/\[\]()<>{}%]+)")  # (un nombre de PDF, tal como está escrito)


def _ascii_decoded(data: bytes, filter_: str) -> bytes:
    """DATA undone of FILTER_, ASCII85 or ASCIIHex (as PDF writes them: ending in '~>' or '>')."""
    data = bytes(b for b in data if b not in b" \t\r\n\f\0")
    if filter_ == "/ASCIIHexDecode":
        data = data.split(b">")[0]
        if len(data) % 2:
            data += b"0"  # (una cifra sola al final vale como seguida de un 0)
        return bytes.fromhex(data.decode("ascii"))
    data = data.split(b"~>")[0]
    if data.startswith(b"<~"):
        data = data[2:]
    return base64.a85decode(data)


def _plain_streams(doc: pymupdf.Document) -> int:
    """The streams in LZW or ASCII (ASCII85, ASCIIHex: a quarter or the whole of them again in letters) stored
    with Flate instead, as PDFCraft does: those whose filters are all general ones, decoded and compressed again;
    those with an ASCII layer before a picture's own compression (JPEG, fax), without that layer. Each only if
    smaller; XMP metadata and the file's own tables are left. Returns how many."""
    made = 0
    for xref in range(1, doc.xref_length()):
        try:
            if not doc.xref_is_stream(xref):
                continue
        except (RuntimeError, ValueError):
            continue
        filters = _filters(doc, xref)
        if not ({"/LZWDecode"} | ASCII) & set(filters):
            continue
        if _key(doc, xref, "Type")[1] in ("/Metadata", "/XRef", "/ObjStm"):
            continue
        try:
            raw = doc.xref_stream_raw(xref)
            if set(filters) <= GENERAL:
                # (todo general: decodificado entero, predictores incluidos, y comprimido de nuevo)
                data, filter_, parms = zlib.compress(doc.xref_stream(xref), 9), "/FlateDecode", "null"
            else:
                # Solo las capas ASCII de delante, si después no hay otro filtro general (que no se decodifica aquí)
                leading = 0
                while leading < len(filters) and filters[leading] in ASCII:
                    leading += 1
                rest = filters[leading:]
                if not leading or set(rest) & GENERAL or _key(doc, xref, "DecodeParms")[0] == "array":
                    continue
                data = raw
                for f in filters[:leading]:
                    data = _ascii_decoded(data, f)
                filter_ = rest[0] if len(rest) == 1 else "[" + "".join(rest) + "]"
                parms = _key(doc, xref, "DecodeParms")[1] if _key(doc, xref, "DecodeParms")[0] != "null" else "null"
        except (RuntimeError, ValueError):
            continue
        if len(data) >= len(raw):
            continue
        doc.update_stream(xref, data, compress=False)
        doc.xref_set_key(xref, "Filter", filter_)
        doc.xref_set_key(xref, "DecodeParms", parms)
        made += 1
    return made


def _thumbnails_and_alternates(doc: pymupdf.Document) -> int:
    """The thumbnails of the pages (any viewer draws its own) and the alternate versions of pictures (for
    printing, which no viewer of today uses) taken out, as PDFCraft does by default. Returns how many."""
    made = 0
    for page in doc:
        if _key(doc, page.xref, "Thumb")[0] != "null":
            doc.xref_set_key(page.xref, "Thumb", "null")
            made += 1
    for xref in range(1, doc.xref_length()):
        if _key(doc, xref, "Subtype")[1] == "/Image" and _key(doc, xref, "Alternates")[0] != "null":
            doc.xref_set_key(xref, "Alternates", "null")
            made += 1
    return made


def _unused_names(doc: pymupdf.Document) -> int:
    """The pictures and forms a page lists in its own resources but nothing draws (a picture deleted from the
    page, still listed) taken out of the list, as PDFCraft's unused.rs: the file then drops them when it is
    written. A name counts as used if any stream of the file (not a picture) has it; if one can't be read,
    nothing is taken out. Only resources of a page's own are touched (in the page, or in an object only it
    names), never shared ones. Returns how many."""
    used: set[bytes] = set()
    for xref in range(1, doc.xref_length()):
        try:
            if not doc.xref_is_stream(xref) or _key(doc, xref, "Subtype")[1] == "/Image":
                continue
            data = doc.xref_stream(xref)
        except (RuntimeError, ValueError):
            return 0
        used.update(NAME.findall(data or b""))
    # Cuántas veces se nombra cada objeto: unos recursos (o su lista de imágenes) nombrados una sola vez son de su
    # página, y no de otras ni de un formulario
    named: dict[int, int] = {}
    for xref in range(1, doc.xref_length()):
        try:
            text = doc.xref_object(xref, compressed=True)
        except (RuntimeError, ValueError):
            return 0
        for found in re.findall(r"(\d+) 0 R", text):
            named[int(found)] = named.get(int(found), 0) + 1
    made = 0
    for page in doc:
        # (dónde está la lista: el objeto y la clave con que se llega a ella)
        holder, path = page.xref, "Resources"
        kind, value = _key(doc, holder, path)
        if kind == "xref":
            holder, path = int(value.split()[0]), ""
            if named.get(holder, 0) != 1:
                continue  # (recursos compartidos: no se tocan)
        elif kind != "dict":
            continue
        inner = f"{path}/XObject" if path else "XObject"
        kind, value = _key(doc, holder, inner)
        if kind == "xref":
            holder, inner = int(value.split()[0]), ""
            if named.get(holder, 0) != 1:
                continue
            listed = doc.xref_object(holder, compressed=True)
        elif kind == "dict":
            listed = value
        else:
            continue
        for name in re.findall(r"/([^\s/\[\]()<>{}%]+)\s*\d+\s+\d+\s+R", listed):
            if name.encode("latin-1") not in used:
                doc.xref_set_key(holder, f"{inner}/{name}" if inner else name, "null")
                made += 1
    return made


def _recompress_contents(doc: pymupdf.Document) -> None:
    """The content streams of the pages compressed again (as they are, byte for byte: never parsed and
    rewritten, see _rewrite_pictures), each kept only if it gets smaller."""
    done = set()
    for n, page in enumerate(doc):
        steps.report(n, doc.page_count, tr("page {number}", number=n + 1))
        for xref in page.get_contents():
            if xref in done:
                continue
            done.add(xref)
            try:
                before = len(doc.xref_stream_raw(xref))
                data = doc.xref_stream(xref)
                fresh = zlib.compress(data, 9)
            except (RuntimeError, ValueError, zlib.error):
                continue
            if len(fresh) < before:
                doc.update_stream(xref, fresh, compress=False)
                doc.xref_set_key(xref, "Filter", "/FlateDecode")
                doc.xref_set_key(xref, "DecodeParms", "null")


# Cuánto tarda cada cosa, medido en un libro escaneado, unas fotografías sin comprimir y el manual (en segundos):
# el peso de cada paso de la barra es lo que se calcula que tardará en este documento
PICTURE_SAMPLE = 3.5e-9  # (a sample, one of the three of an RGB pixel: decoded, drawn smaller, made a JPEG)
LOOKED_SAMPLE = 1.2e-9  # (a sample only decoded, to see whether the picture is black and white)
BITS_PIXEL = 3.5e-9  # (one bit decoded and coded as G4)
BITONAL_PIXEL = 1.65e-8  # (a text scan made grey, tested, made black and white)
RAW_BYTE = 3e-9  # (written with Flate when the file is saved)
FILE_BYTE = 1.5e-9  # (the rest of the file, copied as it is)
STREAM_BYTE = 2e-8  # (a content stream or a font, decoded and compressed again)
LEAST = 0.002  # seconds: the least a step is given, so that each shows


def _samples(doc: pymupdf.Document, xref: int) -> int:
    """How many samples a pixel of the picture XREF has (by its colour space: 1, 3 or 4; 3 if unknown)."""
    space = _key(doc, xref, "ColorSpace")[1]
    if space in ("/DeviceGray", "/CalGray", "/G"):
        return 1
    if space in ("/DeviceCMYK", "/CMYK"):
        return 4
    return 3


def _estimates(doc: pymupdf.Document, options: Options, shown: dict[int, float], size: int) -> dict[str, float]:
    """The seconds each step of reduce() should take with DOC (of SIZE bytes): from the sizes of its pictures and
    streams, read in their dictionaries, never decoded. Writing goes by what will be written: the pictures made
    JPEGs leave the file nearly empty of their bytes."""
    pictures = bits = raw = streams = fonts = 0.0
    written = float(size)
    changes = bool(options.dpi or options.gray or options.bitonal)
    for xref in range(1, doc.xref_length()):
        try:
            if not doc.xref_is_stream(xref):
                continue
        except (RuntimeError, ValueError):
            continue
        filters = _filters(doc, xref)
        length = _key(doc, xref, "Length")[1]
        length = int(length) if length.isdigit() else 0
        if not filters:
            raw += length
        if _key(doc, xref, "Subtype")[1] == "/Image":
            pixels = _pixels(doc, [xref])[xref]
            one_bit = _key(doc, xref, "BitsPerComponent")[1] == "1" or _key(doc, xref, "ImageMask")[1] == "true"
            if one_bit:
                if not MONO_SKIPPED & set(filters) and filters != ["/CCITTFaxDecode"]:
                    bits += pixels
            elif xref in shown and options.bitonal:
                if shown[xref] < BITONAL_DPI or _key(doc, xref, "SMask")[0] == "xref":
                    continue  # (se dejan sin decodificar: ver _make_bitonal)
                # (gris, y la prueba de si es una fotografía: lo mismo por píxel en color o en gris; una fotografía
                # se queda, y no se sabe cuáles lo son: todas cuentan como escritas enteras)
                pictures += pixels * BITONAL_PIXEL
            elif xref in shown and changes:
                pictures += pixels * _samples(doc, xref) * PICTURE_SAMPLE
                # (pasará a JPEG, o a un bit: sus bytes casi no se escriben)
                written -= length
                if not filters:
                    raw -= length
            elif xref in shown and "/DCTDecode" not in filters:
                pictures += pixels * _samples(doc, xref) * LOOKED_SAMPLE
        elif _key(doc, xref, "Length1")[0] != "null" or _key(doc, xref, "Subtype")[1] in ("/Type1C", "/CIDFontType0C",
                                                                                            "/OpenType"):
            fonts += length
        else:
            streams += length
    return {"clean": LEAST + streams * STREAM_BYTE / 4, "pictures": LEAST + pictures,
            "bits": LEAST + bits * BITS_PIXEL, "fonts": LEAST + fonts * STREAM_BYTE,
            "contents": LEAST + streams * STREAM_BYTE,
            "write": LEAST + max(0.0, raw) * RAW_BYTE + max(0.0, written) * FILE_BYTE}


def reduce(source: Path, target: Path, options: Options, password: str = "") -> tuple[int, int]:
    """SOURCE made smaller with OPTIONS, saved as TARGET (which may be SOURCE). Returns (bytes before,
    after). Its protection, if it has one, is kept."""
    doc = _open(source, password)
    before = source.stat().st_size
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
    os.close(fd)
    try:
        # Se mide la resolución con que la imagen se ve en la página (la más baja, si se ve varias veces): solo se
        # reducen las que pasan de 1,5 veces la resolución pedida (por debajo, el ahorro no compensa la pérdida).
        shown = _shown_dpi(doc)
        # Los pasos, cada uno con lo que se calcula que tardará en este documento: la barra cuenta el trabajo entero,
        # y la ventana dice en cuál va
        guess = _estimates(doc, options, shown, before)
        steps.plan((tr("Cleaning up"), guess["clean"]), (tr("Pictures"), guess["pictures"]),
                   (tr("Black and white pictures"), guess["bits"]),
                   *([(tr("Fonts"), guess["fonts"])] if options.fonts else []), (tr("Page contents"), guess["contents"]),
                   (tr("Writing the file"), guess["write"]))
        # Primero lo que nadie usa (miniaturas, imágenes que ninguna página dibuja): así no se trabaja en ello
        steps.step(measured=False)
        _thumbnails_and_alternates(doc)
        _unused_names(doc)
        _plain_streams(doc)
        steps.step()
        if options.bitonal:  # (los escaneos de texto, en blanco y negro; las demás imágenes, como estaban)
            _make_bitonal(doc, options, shown)
        else:
            _rewrite_pictures(doc, options, shown)
        steps.step()
        _black_and_white(doc, options, shown)  # (sin pérdida: G4)
        if options.fonts:
            steps.step(measured=False)  # (subset_fonts no dice cuánto lleva)
            try:
                doc.subset_fonts()
            except (RuntimeError, ValueError):  # (a font it can't read is left whole)
                pass
        steps.step()
        _recompress_contents(doc)
        keep = pdfdoc.kept_encryption(doc)
        steps.step(measured=False)  # (MuPDF guarda sin decir cuánto lleva)
        # Los flujos de objetos no se combinan bien con el cifrado de MuPDF (el archivo sale dañado): solo sin él.
        doc.save(tmp, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True,
                 use_objstms=int(keep == pymupdf.PDF_ENCRYPT_NONE), encryption=keep)
        doc.close()
        after = Path(tmp).stat().st_size
        if after >= before:
            # (nada ganado: la copia es el archivo como estaba, no uno más grande)
            Path(tmp).unlink()
            if target.resolve() != source.resolve():
                target.write_bytes(source.read_bytes())
            return before, before
        replace(tmp, target)  # (con los permisos de antes)
        return before, after
    except BaseException as e:
        if not doc.is_closed:
            doc.close()
        Path(tmp).unlink(missing_ok=True)
        if isinstance(e, (OSError, RuntimeError, ValueError)):
            raise ReduceError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
        raise


def size_text(n: int) -> str:
    """N bytes as a size to read: '820 KB', '12.4 MB'."""
    if n < 1000:
        return tr("{count} bytes", count=n)
    if n < 1000 * 1000:
        return tr("{size} KB", size=f"{n / 1000:.0f}")
    return tr("{size} MB", size=f"{n / 1e6:.1f}")
