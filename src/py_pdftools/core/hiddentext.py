"""El texto invisible del OCR, en cualquier escritura. La Helvetica del PDF (la que usaba insert_text) solo tiene las
letras de Latin-1: el griego, el cirílico o el hebreo que tesseract leía bien quedaban como «·····», sin poder
buscarse ni copiarse. Aquí el texto va con Occulta, la fuente sin dibujos de OCRmyPDF (de James R. Barlow, con
licencia Apache 2.0, copiada en fonts/): cubre todo el plano básico de Unicode y no pinta nada.

En el PDF es una fuente compuesta cuyos códigos son los mismos puntos de Unicode (dos bytes cada uno): una tabla
(CIDToGIDMap) lleva cada código a su glifo, y otra (ToUnicode) dice que cada código es ese carácter, así que el
texto se extrae tal cual con cualquier lector. Los anchos (W) salen de la propia fuente. La fuente se guarda una
vez por documento, y el catálogo la señala (FONT_KEY) para las páginas siguientes, también en otra sesión."""

from __future__ import annotations

import functools
import struct
import unicodedata
from pathlib import Path

import pymupdf

FONT_FILE = Path(__file__).parent / "fonts" / "Occulta.ttf"
FONT_KEY = "PyPdftoolsOcrFont"  # (in the catalog: the font already in the document)
NAME = "PdtOcr"  # (the font's name in the resources of a page)
DEFAULT_WIDTH = 500  # (the width of most of its glyphs, in thousandths of the size)
SURROGATES = range(0xD800, 0xE000)


@functools.cache
def _font() -> tuple[bytes, list[int], list[int]]:
    """The font: its bytes, the glyph of each code of the BMP and the width of each glyph (read from its own cmap,
    format 13, and its hmtx)."""
    data = FONT_FILE.read_bytes()
    count = struct.unpack(">H", data[4:6])[0]
    tables = {data[12 + 16 * i:16 + 16 * i].decode("latin-1"): struct.unpack(">II", data[20 + 16 * i:28 + 16 * i])
              for i in range(count)}
    # cmap: la subtabla de formato 13 (muchos a uno), en grupos de (primero, último, glifo)
    glyph_of = [0] * 0x10000
    at = tables["cmap"][0]
    for i in range(struct.unpack(">H", data[at + 2:at + 4])[0]):
        sub = at + struct.unpack(">I", data[at + 8 + 8 * i:at + 12 + 8 * i])[0]
        if struct.unpack(">H", data[sub:sub + 2])[0] != 13:
            continue
        groups = struct.unpack(">I", data[sub + 12:sub + 16])[0]
        for g in range(groups):
            first, last, glyph = struct.unpack(">III", data[sub + 16 + 12 * g:sub + 28 + 12 * g])
            for code in range(first, min(last, 0xFFFF) + 1):
                glyph_of[code] = glyph
    # The widths: hhea says how many glyphs have one of their own; those after keep the last
    metrics = struct.unpack(">H", data[tables["hhea"][0] + 34:tables["hhea"][0] + 36])[0]
    glyphs = struct.unpack(">H", data[tables["maxp"][0] + 4:tables["maxp"][0] + 6])[0]
    hmtx = tables["hmtx"][0]
    widths = [struct.unpack(">H", data[hmtx + 4 * i:hmtx + 4 * i + 2])[0] for i in range(metrics)]
    widths += [widths[-1]] * (glyphs - metrics)
    return data, glyph_of, widths


def width(text: str) -> float:
    """The width of TEXT in the font, at size 1 (in ems)."""
    _, glyph_of, widths = _font()
    return sum(widths[glyph_of[ord(c)]] for c in text if ord(c) < 0x10000) / 1000


def codes(text: str) -> str:
    """TEXT as the font's codes, in hexadecimal: its characters of the BMP (the others are left out; the
    surrogates can't be codes of their own)."""
    return "".join(f"{ord(c):04X}" for c in text if ord(c) < 0x10000 and ord(c) not in SURROGATES)


def _widths_array(glyph_of: list[int], widths: list[int]) -> str:
    """The W of the font: runs of codes whose width isn't DEFAULT_WIDTH, as 'first last width'."""
    out, start = [], None
    for code in range(0x10001):
        w = widths[glyph_of[code]] if code < 0x10000 else DEFAULT_WIDTH
        if start is not None and (code == 0x10000 or w != run_width):
            out.append(f"{start} {code - 1} {run_width}")
            start = None
        if start is None and w != DEFAULT_WIDTH and code < 0x10000:
            start, run_width = code, w
    return "[" + " ".join(out) + "]"


def _to_unicode() -> bytes:
    """Each code is the character of the same number: 248 ranges (one for each first byte, but the surrogates'),
    in blocks of at most 100, the most a CMap may have in one."""
    ranges = [f"<{hi:02X}00> <{hi:02X}FF> <{hi:02X}00>" for hi in range(256) if hi * 256 not in SURROGATES]
    blocks = []
    for i in range(0, len(ranges), 100):
        part = ranges[i:i + 100]
        blocks.append(f"{len(part)} beginbfrange\n" + "\n".join(part) + "\nendbfrange")
    return ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
            "/CMapName /PdtOcr-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
            + "\n".join(blocks) + "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n").encode()


def _stream(doc: pymupdf.Document, data: bytes, keys: str = "") -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<<{keys}>>")
    doc.update_stream(xref, data, compress=True)
    return xref


def font_xref(doc: pymupdf.Document) -> int:
    """The font in DOC (put in it the first time, and named in its catalog)."""
    cat = doc.pdf_catalog()
    kind, value = doc.xref_get_key(cat, FONT_KEY)
    if kind == "xref":
        xref = int(value.split()[0])
        if doc.xref_get_key(xref, "Subtype")[1] == "/Type0":  # (still the font: not something else since)
            return xref
    data, glyph_of, widths = _font()
    file_ = _stream(doc, data, f"/Length1 {len(data)}")
    descriptor = doc.get_new_xref()
    doc.update_object(descriptor, f"<</Type/FontDescriptor/FontName/Occulta/Flags 4/FontBBox[0 -200 1000 800]"
                                  f"/ItalicAngle 0/Ascent 800/Descent -200/CapHeight 800/StemV 80/FontFile2 {file_} 0 R>>")
    # Cada código, a su glifo: dos bytes por código, los 65.536 (comprimidos, ocupan poco)
    gid_map = _stream(doc, b"".join(struct.pack(">H", g) for g in glyph_of))
    cid = doc.get_new_xref()
    doc.update_object(cid, f"<</Type/Font/Subtype/CIDFontType2/BaseFont/Occulta"
                           f"/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
                           f"/FontDescriptor {descriptor} 0 R/DW {DEFAULT_WIDTH}/W {_widths_array(glyph_of, widths)}"
                           f"/CIDToGIDMap {gid_map} 0 R>>")
    unicode_ = _stream(doc, _to_unicode())
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<</Type/Font/Subtype/Type0/BaseFont/Occulta/Encoding/Identity-H"
                            f"/DescendantFonts[{cid} 0 R]/ToUnicode {unicode_} 0 R>>")
    doc.xref_set_key(cat, FONT_KEY, f"{xref} 0 R")
    return xref


def _resources(doc: pymupdf.Document, page: pymupdf.Page) -> tuple[int, str]:
    """Where the page's resources are: (the object that holds them, the path to them in it). Resources inherited
    from the tree of pages are first given to the page itself."""
    kind, value = doc.xref_get_key(page.xref, "Resources")
    if kind == "xref":
        return int(value.split()[0]), ""
    if kind == "null":
        # (heredados: se copian a la página, para no tocar los de las demás)
        node, found = page.xref, "<<>>"
        while True:
            pk, pv = doc.xref_get_key(node, "Parent")
            if pk != "xref":
                break
            node = int(pv.split()[0])
            rk, rv = doc.xref_get_key(node, "Resources")
            if rk != "null":
                found = rv
                break
        doc.xref_set_key(page.xref, "Resources", found)
        return _resources(doc, page)
    return page.xref, "Resources/"


def _add_font(doc: pymupdf.Document, page: pymupdf.Page, font: int) -> None:
    holder, path = _resources(doc, page)
    kind, value = doc.xref_get_key(holder, path + "Font")
    if kind == "xref":  # (a dictionary of fonts of its own)
        doc.xref_set_key(int(value.split()[0]), NAME, f"{font} 0 R")
    else:
        doc.xref_set_key(holder, path + "Font/" + NAME, f"{font} 0 R")


def write(page: pymupdf.Page, words: list[tuple[str, tuple[float, float, float, float], float]]) -> int:
    """Write WORDS on PAGE, invisible: (text, its box on the page as shown, the size of its letters). Each word
    as wide as its box, on a baseline a fifth of the way up from its bottom. Returns how many were written."""
    doc = page.parent
    # (from the page as shown to the PDF's own space: the inverse of MuPDF's matrix of the page)
    from pymupdf import mupdf

    pdf_page = page.this if isinstance(page.this, mupdf.PdfPage) else mupdf.pdf_page_from_fz_page(page.this)
    m, box = mupdf.FzMatrix(), mupdf.FzRect()
    mupdf.pdf_page_transform(pdf_page, box, m)
    back = ~pymupdf.Matrix(m.a, m.b, m.c, m.d, m.e, m.f)
    zero = pymupdf.Point(0, 0) * back
    across = pymupdf.Point(1, 0) * back - zero  # (the direction of the text, in the PDF's space)
    up = pymupdf.Point(0, -1) * back - zero
    parts = []
    for text, (x0, y0, x1, y1), size in words:
        # Una palabra de derecha a izquierda (hebreo, árabe) se escribe en el orden en que se ve: los lectores de
        # PDF la devuelven luego al orden lógico, el de tesseract
        if any(unicodedata.bidirectional(c) in ("R", "AL") for c in text):
            text = text[::-1]
        hexa, em = codes(text), width(text)
        if not hexa or em <= 0 or x1 <= x0:
            continue
        stretch = (x1 - x0) / em  # (the width of the box, for the width of the text at size 1)
        start = pymupdf.Point(x0, y1 - (y1 - y0) * 0.2) * back
        tm = (across.x * stretch, across.y * stretch, up.x * size, up.y * size, start.x, start.y)
        parts.append("BT 3 Tr /%s 1 Tf %s Tm <%s> Tj ET" % (NAME, " ".join(f"{v:.4f}" for v in tm), hexa))
    if not parts:
        return 0
    _add_font(doc, page, font_xref(doc))
    # (lo que la página ya tenía, entre q y Q, para que su estado no alcance al texto nuevo)
    page.wrap_contents()
    contents = page.get_contents()
    new = _stream(doc, ("q\n" + "\n".join(parts) + "\nQ\n").encode())
    doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in [*contents, new]) + "]")
    return len(parts)
