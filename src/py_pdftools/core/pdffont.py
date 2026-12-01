"""Las fuentes de un PDF tal como las usa el texto de una página: cómo se parten sus cadenas en códigos, cuánto
avanza cada código, qué letra muestra (por su ToUnicode, o por su codificación) y, al revés, qué códigos escriben un
texto nuevo en la misma fuente, solo con glifos que la fuente tiene de verdad (un subconjunto guarda únicamente los
que el documento usa). Es lo que permite editar el texto de una página sin cambiarle la fuente, como lo hace
PDFCraft (crates/fonts/src/pdf.rs, leído y portado aquí): las letras que la fuente no tiene van en una de las 14
estándar, de la misma familia."""

from __future__ import annotations

import re
from functools import lru_cache

import pikepdf
import pymupdf

# (los nombres de las 14 fuentes estándar en MuPDF, por familia, negrita, cursiva)
STANDARD = {("serif", False, False): ("Times-Roman", "tiro"), ("serif", True, False): ("Times-Bold", "tibo"),
            ("serif", False, True): ("Times-Italic", "tiit"), ("serif", True, True): ("Times-BoldItalic", "tibi"),
            ("sans-serif", False, False): ("Helvetica", "helv"), ("sans-serif", True, False): ("Helvetica-Bold", "hebo"),
            ("sans-serif", False, True): ("Helvetica-Oblique", "heit"),
            ("sans-serif", True, True): ("Helvetica-BoldOblique", "hebi"),
            ("monospace", False, False): ("Courier", "cour"), ("monospace", True, False): ("Courier-Bold", "cobo"),
            ("monospace", False, True): ("Courier-Oblique", "coit"),
            ("monospace", True, True): ("Courier-BoldOblique", "cobi")}
# (las ligaduras como letras sueltas, para mostrarlas y editarlas; al escribir, la ligadura si faltan las letras)
LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st",
             "\ufb06": "st"}
SERIF_NAMES = ("times", "serif", "roman", "georgia", "garamond", "minion", "palatino", "book", "cmr", "cmbx", "cmti",
               "lmroman", "charis", "cambria", "caslon", "baskerville", "century", "bodoni", "libertin", "cmmi")
MONO_NAMES = ("courier", "mono", "consol", "cmtt", "code", "menlo", "typewriter")


def family_of(name: str, flags: int = 0) -> str:
    """The family a font's name (or its descriptor's flags) says: serif, sans-serif or monospace."""
    low = name.lower()
    if flags & 1 or any(n in low for n in MONO_NAMES):
        return "monospace"
    if any(n in low for n in SERIF_NAMES) or (flags & 2 and "sans" not in low):
        return "serif"
    return "sans-serif"


def style_of(name: str, flags: int = 0, angle: float = 0.0, weight: float = 0.0) -> tuple[bool, bool]:
    """Bold and italic, from the font's name and its descriptor."""
    low = name.lower()
    bold = "bold" in low or "black" in low or "heavy" in low or "cmbx" in low or bool(flags & 262144) or weight >= 600
    italic = "italic" in low or "oblique" in low or "cmti" in low or bool(flags & 64) or abs(angle) > 0.1
    return bold, italic


@lru_cache(maxsize=32)
def _mupdf_font(code: str) -> pymupdf.Font:
    return pymupdf.Font(code)


def standard_width(code: str, ch: str) -> float:
    """The advance of CH in the standard font CODE (MuPDF's short name), per unit of size."""
    return _mupdf_font(code).glyph_advance(ord(ch))


def win_ansi(text: str) -> bytes | None:
    """TEXT in WinAnsiEncoding (the standard fonts' encoding here), or None if a letter isn't in it."""
    try:
        return text.encode("cp1252")
    except UnicodeEncodeError:
        return None


def _hex(s: str) -> bytes:
    s = re.sub(r"\s", "", s)
    return bytes.fromhex(s + "0" * (len(s) % 2))


def _utf16(b: bytes) -> str:
    try:
        return b.decode("utf-16-be")
    except UnicodeDecodeError:
        return ""


def parse_cmap(data: bytes) -> tuple[list[tuple[int, int, int]], dict[int, str], list[tuple[int, int, int]]]:
    """A CMap: its code space ranges (length, low, high), its codes to text (ToUnicode's bfchar and bfrange) and
    its code ranges to CIDs (an encoding's cidrange and cidchar, as (low, high, first CID))."""
    text = data.decode("latin-1")
    spaces, uni, cids = [], {}, []
    for block in re.findall(r"begincodespacerange(.*?)endcodespacerange", text, re.S):
        for lo, hi in re.findall(r"<([0-9A-Fa-f\s]*)>\s*<([0-9A-Fa-f\s]*)>", block):
            lo_b, hi_b = _hex(lo), _hex(hi)
            spaces.append((len(lo_b), int.from_bytes(lo_b, "big"), int.from_bytes(hi_b, "big")))
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f\s]*)>\s*<([0-9A-Fa-f\s]*)>", block):
            uni[int.from_bytes(_hex(src), "big")] = _utf16(_hex(dst))
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, rest in re.findall(r"<([0-9A-Fa-f\s]*)>\s*<([0-9A-Fa-f\s]*)>\s*(<[0-9A-Fa-f\s]*>|\[[^\]]*\])",
                                       block):
            a, b = int.from_bytes(_hex(lo), "big"), int.from_bytes(_hex(hi), "big")
            if b - a > 65535:
                continue
            if rest.startswith("["):
                for k, dst in enumerate(re.findall(r"<([0-9A-Fa-f\s]*)>", rest)):
                    uni[a + k] = _utf16(_hex(dst))
            else:
                start = _hex(rest[1:-1])
                # (la última unidad UTF-16 sube con el código)
                for k in range(b - a + 1):
                    last = int.from_bytes(start[-2:], "big") + k if len(start) >= 2 else k
                    uni[a + k] = _utf16(start[:-2] + (last & 0xFFFF).to_bytes(2, "big"))
    for block in re.findall(r"begincidrange(.*?)endcidrange", text, re.S):
        for lo, hi, cid in re.findall(r"<([0-9A-Fa-f\s]*)>\s*<([0-9A-Fa-f\s]*)>\s*(\d+)", block):
            cids.append((int.from_bytes(_hex(lo), "big"), int.from_bytes(_hex(hi), "big"), int(cid)))
    for block in re.findall(r"begincidchar(.*?)endcidchar", text, re.S):
        for src, cid in re.findall(r"<([0-9A-Fa-f\s]*)>\s*(\d+)", block):
            c = int.from_bytes(_hex(src), "big")
            cids.append((c, c, int(cid)))
    return spaces, uni, cids


def _base_encoding(name: str) -> dict[int, str]:
    """The codes 0-255 of a simple font's base encoding, as text."""
    codec = {"/WinAnsiEncoding": "cp1252", "/MacRomanEncoding": "mac_roman"}.get(name, "cp1252")
    out = {}
    for code in range(32, 256):
        try:
            out[code] = bytes([code]).decode(codec)
        except UnicodeDecodeError:
            continue
    if name in ("", "/StandardEncoding"):
        out[0x27], out[0x60] = "’", "‘"  # (quoteright, quoteleft: the Standard encoding's own)
    return out


def _glyph_text(name: str) -> str:
    """The text a glyph's name stands for (the Adobe glyph list, uniXXXX, ligatures as letters)."""
    value = pymupdf.mupdf.fz_unicode_from_glyph_name(name)
    if value and value != 0xFFFD:
        return chr(value)
    parts = name.split(".")[0].split("_")
    if len(parts) > 1:  # (f_i: f and i)
        return "".join(_glyph_text(p) for p in parts)
    return ""


def _cff_index(data: bytes, pos: int) -> tuple[list[bytes], int]:
    """A CFF INDEX at POS: its items, and where it ends."""
    count = int.from_bytes(data[pos:pos + 2], "big")
    if count == 0:
        return [], pos + 2
    size = data[pos + 2]
    offsets = [int.from_bytes(data[pos + 3 + k * size:pos + 3 + (k + 1) * size], "big") for k in range(count + 1)]
    base = pos + 3 + (count + 1) * size - 1
    return [data[base + offsets[k]:base + offsets[k + 1]] for k in range(count)], base + offsets[-1]


def _cff_dict(data: bytes) -> dict[int, list[float]]:
    """A CFF DICT: operator (12 x as 1200 + x) to its operands."""
    out, operands, i = {}, [], 0
    while i < len(data):
        b = data[i]
        if b <= 21:
            op = b
            if b == 12:
                i += 1
                op = 1200 + data[i]
            out[op], operands = operands, []
            i += 1
        elif b == 28:
            operands.append(int.from_bytes(data[i + 1:i + 3], "big", signed=True))
            i += 3
        elif b == 29:
            operands.append(int.from_bytes(data[i + 1:i + 5], "big", signed=True))
            i += 5
        elif b == 30:  # (a real number: its nibbles, skipped)
            i += 1
            while i < len(data) and (data[i] & 0x0F) != 0x0F and (data[i] >> 4) != 0x0F:
                i += 1
            i += 1
            operands.append(0.0)
        elif 32 <= b <= 246:
            operands.append(b - 139)
            i += 1
        elif 247 <= b <= 250:
            operands.append((b - 247) * 256 + data[i + 1] + 108)
            i += 2
        elif 251 <= b <= 254:
            operands.append(-(b - 251) * 256 - data[i + 1] - 108)
            i += 2
        else:
            i += 1
    return out


def cff_cids(data: bytes) -> dict[int, int] | None:
    """The CIDs of a CID-keyed CFF font, to their glyphs (its charset); None if it isn't one."""
    try:
        if data[:4] == b"OTTO":
            return None
        pos = data[2]
        _names, pos = _cff_index(data, pos)
        tops, pos = _cff_index(data, pos)
        top = _cff_dict(tops[0])
        if 1230 not in top:  # (no ROS: not keyed by CID)
            return None
        charstrings = int(top[17][0])
        count = int.from_bytes(data[charstrings:charstrings + 2], "big")
        at = int(top.get(15, [0])[0])
        out, gid = {0: 0}, 1
        fmt = data[at]
        at += 1
        if fmt == 0:
            while gid < count:
                out[int.from_bytes(data[at:at + 2], "big")] = gid
                at, gid = at + 2, gid + 1
        else:
            n = 1 if fmt == 1 else 2
            while gid < count:
                first = int.from_bytes(data[at:at + 2], "big")
                left = int.from_bytes(data[at + 2:at + 2 + n], "big")
                for k in range(left + 1):
                    out[first + k] = gid
                    gid += 1
                at += 2 + n
        return out
    except (IndexError, KeyError, ValueError):
        return None


class PdfFont:
    """One font of a page (its dictionary in the resources): codes, widths, text, and encoding back."""

    def __init__(self, font: pikepdf.Dictionary):
        self.subtype = str(font.get("/Subtype", "/Type1"))
        self.base = str(font.get("/BaseFont", "")).lstrip("/")
        self.subset = bool(re.match(r"^[A-Z]{6}\+", self.base))
        self.name = self.base.split("+", 1)[-1]
        self.composite = self.subtype == "/Type0"
        self.vertical = False
        self.code_spaces: list[tuple[int, int, int]] = []
        self.cid_map: list[tuple[int, int, int]] = []
        self.cid_widths: dict[int, float] = {}
        self.cid_ranges: list[tuple[int, int, float]] = []
        self.explicit_default = False
        self.default = 0.0
        self.first, self.widths = 0, []
        self.scale = 0.001
        self.standard = ""  # (MuPDF's short name, for a standard font with no /Widths)
        self.unicode: dict[int, str] = {}
        self.names: dict[int, str] = {}  # (a simple font's glyph names, from its /Differences)
        self.usable = True  # (its codes can be told and written back)
        self._program = None  # (the embedded font, read when a glyph must be checked in it)
        self._program_stream: pikepdf.Stream | None = None
        self._cff: dict[int, int] | None = None
        self._gid_map: bytes | None = None
        self._outlined: dict[int, bool] = {}
        descriptor = None
        if self.composite:
            self.default = 1000.0
            enc = font.get("/Encoding")
            if isinstance(enc, pikepdf.Name):
                self.vertical = str(enc).endswith("-V")
                self.usable = str(enc) in ("/Identity-H", "/Identity-V")
            elif isinstance(enc, pikepdf.Stream):
                spaces, _uni, cids = parse_cmap(enc.read_bytes())
                self.code_spaces, self.cid_map = spaces, cids
                self.vertical = str(enc.get("/WMode", 0)) == "1"
            desc = font.get("/DescendantFonts")
            d = desc[0] if isinstance(desc, pikepdf.Array) and len(desc) else pikepdf.Dictionary()
            if "/DW" in d:
                self.default, self.explicit_default = float(d.DW), True
            w = d.get("/W")
            if isinstance(w, pikepdf.Array):
                i = 0
                while i < len(w):
                    c0 = int(w[i])
                    nxt = w[i + 1] if i + 1 < len(w) else None
                    if isinstance(nxt, pikepdf.Array):
                        for k, v in enumerate(nxt):
                            self.cid_widths[c0 + k] = float(v)
                        i += 2
                    elif nxt is not None and i + 2 < len(w):
                        self.cid_ranges.append((c0, int(nxt), float(w[i + 2])))
                        i += 3
                    else:
                        break
            descriptor = d.get("/FontDescriptor")
            gid_map = d.get("/CIDToGIDMap")
            if isinstance(gid_map, pikepdf.Stream):
                self._gid_map = gid_map.read_bytes()
            self._program_stream = self._font_file(descriptor)
        else:
            self.first = int(font.get("/FirstChar", 0))
            self.widths = [float(v) for v in font.get("/Widths", [])]
            descriptor = font.get("/FontDescriptor")
            if isinstance(descriptor, pikepdf.Dictionary):
                self.default = float(descriptor.get("/MissingWidth", 0))
            self._program_stream = self._font_file(descriptor)
            if self.subtype == "/Type3":
                matrix = font.get("/FontMatrix", [0.001, 0, 0, 0.001, 0, 0])
                self.scale = float(matrix[0])
                self.usable = False  # (its glyphs are drawings of the file: kept, never written anew)
            elif not self.widths:
                self.standard = self._standard_code()
            self.unicode = self._encoding(font)
        flags, angle, weight = 0, 0.0, 0.0
        if isinstance(descriptor, pikepdf.Dictionary):
            flags = int(descriptor.get("/Flags", 0))
            angle = float(descriptor.get("/ItalicAngle", 0))
            weight = float(descriptor.get("/FontWeight", 0))
        self.family = family_of(self.name, flags)
        self.bold, self.italic = style_of(self.name, flags, angle, weight)
        to_unicode = font.get("/ToUnicode")
        if isinstance(to_unicode, pikepdf.Stream):
            try:
                spaces, uni, _ = parse_cmap(to_unicode.read_bytes())
            except pikepdf.PdfError:
                uni = {}
            self.unicode.update(uni)
        self._reverse: dict[str, int] | None = None

    @staticmethod
    def _font_file(descriptor) -> pikepdf.Stream | None:
        if not isinstance(descriptor, pikepdf.Dictionary):
            return None
        for key in ("/FontFile2", "/FontFile3", "/FontFile"):
            if isinstance(descriptor.get(key), pikepdf.Stream):
                return descriptor[key]
        return None

    def outlined(self, cid: int) -> bool:
        """Whether the embedded program draws something for CID (a code, in a simple font: its glyph found by its
        name, or by its letter). A subset leaves out the glyphs it drops, though its widths and ToUnicode may still
        list them (pdfTeX gives every code its width). True when the program can't be read."""
        if cid in self._outlined:
            return self._outlined[cid]
        found = True
        stream = self._program_stream
        if stream is not None:
            try:
                if self._program is None:
                    data = stream.read_bytes()
                    self._program = pymupdf.Font(fontbuffer=data)
                    self._cff = cff_cids(data) if str(stream.get("/Subtype", "")) == "/CIDFontType0C" else None
                gid = cid
                m = pymupdf.mupdf
                if not self.composite:
                    # (una fuente simple: el glifo por su nombre, o por su letra)
                    name, text = self.names.get(cid, ""), self.unicode.get(cid, "")
                    gid = m.fz_encode_character_by_glyph_name(self._program.this, name) if name else 0
                    if not gid and len(text) == 1:
                        gid = m.fz_encode_character(self._program.this, ord(text))
                elif self._cff is not None:  # (a CFF keyed by CID: its charset says which glyph)
                    gid = self._cff.get(cid, 0)
                elif self._gid_map is not None:
                    gid = int.from_bytes(self._gid_map[2 * cid:2 * cid + 2], "big") if 2 * cid + 2 <= len(
                        self._gid_map) else 0
                # (su contorno: un subconjunto deja vacíos los glifos que quita)
                path = m.fz_outline_glyph(self._program.this, gid, m.FzMatrix()) if gid else None
                found = False
                if path is not None and path.m_internal is not None:
                    r = m.fz_bound_path(path, m.FzStrokeState(None), m.FzMatrix())
                    found = r.x1 > r.x0 and r.y1 > r.y0
            except (RuntimeError, ValueError, pikepdf.PdfError, TypeError):
                found = True
        self._outlined[cid] = found
        return found

    def _standard_code(self) -> str:
        low = self.name.lower().replace(",", "-")
        family = family_of(low)
        bold, italic = style_of(low)
        if "symbol" in low:
            return "symb"
        if "dingbat" in low:
            return "zadb"
        return STANDARD[(family, bold, italic)][1]

    def _encoding(self, font: pikepdf.Dictionary) -> dict[int, str]:
        enc = font.get("/Encoding")
        base = str(enc) if isinstance(enc, pikepdf.Name) else ""
        if isinstance(enc, pikepdf.Dictionary):
            base = str(enc.get("/BaseEncoding", ""))
        out = _base_encoding(base)
        if isinstance(enc, pikepdf.Dictionary) and isinstance(enc.get("/Differences"), pikepdf.Array):
            code = 0
            for item in enc.Differences:
                if isinstance(item, pikepdf.Name):
                    out[code] = _glyph_text(str(item)[1:])
                    self.names[code] = str(item)[1:]
                    code += 1
                else:
                    code = int(item)
        return out

    # ----------------------------------------------------------------- reading

    def codes(self, data: bytes) -> list[tuple[int, int]]:
        """DATA (a string shown) split into (code, its length in bytes)."""
        out, i = [], 0
        while i < len(data):
            n = 1
            if self.composite:
                n = 2
                for length, lo, hi in self.code_spaces:
                    if lo <= int.from_bytes(data[i:i + length], "big") <= hi and i + length <= len(data):
                        n = length
                        break
            n = max(1, min(n, len(data) - i))
            out.append((int.from_bytes(data[i:i + n], "big"), n))
            i += n
        return out

    def cid(self, code: int) -> int:
        if not self.cid_map:
            return code
        for lo, hi, first in self.cid_map:
            if lo <= code <= hi:
                return first + code - lo
        return 0

    def width(self, code: int) -> float:
        """The advance of CODE, per unit of font size."""
        if self.composite:
            cid = self.cid(code)
            w = self.cid_widths.get(cid)
            if w is None:
                w = next((v for lo, hi, v in self.cid_ranges if lo <= cid <= hi), self.default)
            return w * self.scale
        if 0 <= code - self.first < len(self.widths):
            return self.widths[code - self.first] * self.scale
        if self.standard:
            text = self.unicode.get(code, "")
            return standard_width(self.standard, text) if len(text) == 1 else self.default * self.scale
        return self.default * self.scale

    def text_of(self, code: int) -> str:
        text = self.unicode.get(code, "")
        return LIGATURES.get(text, text)

    def has_glyph(self, code: int) -> bool:
        """Whether the font really draws CODE (a subset keeps only the glyphs its document uses)."""
        if self.composite:
            cid = self.cid(code)
            if cid == 0:
                return False
            listed = (cid in self.cid_widths or any(lo <= cid <= hi for lo, hi, _ in self.cid_ranges)
                      or not self.subset or self.explicit_default)
            # (un espacio no tiene contorno; las demás letras de un subconjunto, sí, si siguen en él)
            return listed and (self.unicode.get(code, "").isspace() or not self.subset or self.outlined(cid))
        if 0 <= code - self.first < len(self.widths):
            w = self.widths[code - self.first]
            if code == 32 and not self.subset:  # (a full font keeps its space anyway)
                return True
            # (pdfTeX writes 0 for the codes it never uses, or a width for a glyph its subset left out)
            text = self.unicode.get(code, "")
            return w > 0 and (text.isspace() or not self.subset or self.outlined(code))
        return not self.widths and not self.subset

    # ----------------------------------------------------------------- writing

    def _reverse_map(self) -> dict[str, int]:
        if self._reverse is None:
            rev: dict[str, int] = {}
            for code in sorted(self.unicode):
                text = self.unicode[code]
                text = LIGATURES.get(text, text) if len(text) == 1 else text
                # (una ligadura, por sus letras: «ffi» → su código, para cuando falten las letras solas)
                if (len(text) == 1 or text in LIGATURES.values()) and text not in rev and self.has_glyph(code):
                    rev[text] = code
            self._reverse = rev
        return self._reverse

    @property
    def code_length(self) -> int:
        if not self.composite:
            return 1
        return self.code_spaces[0][0] if self.code_spaces else 2

    def encode(self, text: str) -> bytes | None:
        """The bytes that show TEXT in this font, or None if a letter has no code or no glyph in it."""
        if not self.usable or self.vertical:
            return None
        rev = self._reverse_map()
        out = bytearray()
        i = 0
        while i < len(text):
            code, step = rev.get(text[i]), 1
            # Las letras solas primero; la ligadura solo si a sus letras les falta alguna
            for lig in ("ffi", "ffl", "ff", "fi", "fl", "st"):
                if text.startswith(lig, i) and lig in rev and any(c not in rev for c in lig):
                    code, step = rev[lig], len(lig)
                    break
            if code is None:
                return None
            out += code.to_bytes(self.code_length, "big")
            i += step
        return bytes(out)


class Standard:
    """One of the 14 standard fonts, in WinAnsiEncoding: what a letter the page's font lacks is set in."""

    def __init__(self, family: str, bold: bool, italic: bool):
        self.base, self.code = STANDARD[(family if family in ("serif", "monospace") else "sans-serif", bold, italic)]
        self.resource = "PEd" + self.base.replace("-", "")

    def encode(self, text: str) -> bytes | None:
        return win_ansi(text)

    def width_of(self, ch: str) -> float:
        return standard_width(self.code, ch)

    def dictionary(self) -> pikepdf.Dictionary:
        return pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                                  BaseFont=pikepdf.Name("/" + self.base), Encoding=pikepdf.Name.WinAnsiEncoding)
