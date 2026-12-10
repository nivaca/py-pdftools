"""Comprobar que un PDF para imprenta salió entero de un cambio: compara el archivo de antes con el de después y
dice qué difiere, página por página. Lo que se mira:

- la estructura (pikepdf): el contenido de cada página, ya descomprimido; sus recursos (fuentes, imágenes,
  espacios de color, estados gráficos con la sobreimpresión, tramas, sombreados); sus cinco cajas y su giro;
  y del documento, los perfiles de salida, los metadatos XMP, el diccionario Info, las etiquetas y el catálogo.
  Los flujos se comparan por sus datos decodificados, de modo que comprimirlos de otra manera no cuenta;
  los de JPEG, JPEG 2000, JBIG2 y CCITT, que no se decodifican aquí, por sus bytes: recomprimirlos sí cuenta;
- el dibujo (MuPDF): cada página dibujada en CMYK, sin anotaciones y sin su giro, píxel por píxel;
- las separaciones (Ghostscript, si está): cada plancha, CMYK y cada tinta plana, como la vería la prensa;
  la sobreimpresión que la pantalla no muestra aparece aquí;
- la solidez (qpdf, si está): el archivo nuevo no ha de tener más errores que el viejo.

Sirve a las pruebas (tests/test_printsafety.py) y a tools/printcheck.py, que la aplica a una carpeta de
archivos reales. No dice si un archivo cumple PDF/X: eso es de un programa de preflight."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pikepdf
import pymupdf

from . import plaincopy

# (filters whose data is compared as it is: pikepdf doesn't decode them)
LOSSY = {"/DCTDecode", "/JPXDecode", "/JBIG2Decode", "/CCITTFaxDecode"}
# (keys left out of every dictionary: links up the tree, and how a stream is stored)
SKIP = {"/Parent", "/P", "/Pg", "/Length", "/Filter", "/DecodeParms"}
BOXES = ("/MediaBox", "/CropBox", "/BleedBox", "/TrimBox", "/ArtBox")
INHERITED = ("/Resources", "/MediaBox", "/CropBox", "/Rotate")
# Los recursos, por clases: el informe dice "fuentes" en lugar de "recursos"
RESOURCES = ("/Font", "/XObject", "/ColorSpace", "/ExtGState", "/Pattern", "/Shading", "/Properties")
# (what the page dictionary has besides, compared as one)
PAGE_OWN = set(BOXES) | {"/Contents", "/Resources", "/Parent", "/Annots", "/Rotate", "/Type"}
# Del catálogo se comparan aparte, o no se comparan: las páginas, los marcadores, los rótulos...
CATALOG_OWN = {"/Pages", "/OutputIntents", "/Metadata", "/StructTreeRoot", "/Type", "/Outlines", "/PageLabels",
               "/Names", "/AcroForm", "/OpenAction", "/PageMode", "/PageLayout", "/ViewerPreferences"}
DEPTH = 60  # (how deep the objects are followed)


@dataclass(frozen=True)
class Difference:
    """What differs: on PAGE (from 1, of the file before; None: the document), the ASPECT ("content",
    "resources/Font", "box/TrimBox", "render", "plate/Cyan", "output intents"...), and DETAIL."""

    page: int | None
    aspect: str
    detail: str

    def __str__(self) -> str:
        where = f"page {self.page}" if self.page is not None else "document"
        return f"{where}: {self.aspect}: {self.detail}"


# --------------------------------------------------------------------- bytes

def digest(path: Path | str) -> str:
    """The SHA-256 of the file at PATH."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def identical(before: Path | str, after: Path | str) -> bool:
    """Whether the two files are the same, byte for byte."""
    return Path(before).read_bytes() == Path(after).read_bytes()


def kept_as_prefix(before: Path | str, after: Path | str) -> bool:
    """Whether AFTER begins with every byte of BEFORE (what an incremental save leaves: the changes added at
    the end, and what was there before as it was)."""
    old, new = Path(before).read_bytes(), Path(after).read_bytes()
    return len(new) >= len(old) and new[: len(old)] == old


# --------------------------------------------------------------------- structure

class _Canon:
    """Objects of one PDF turned into plain Python values, that two files can compare (no object numbers)."""

    def __init__(self):
        self.seen: dict[tuple[int, int], object] = {}

    def __call__(self, obj, depth: int = 0, skip: frozenset | set = frozenset()):
        if depth > DEPTH:
            return "…"
        # Los objetos indirectos, una vez: los ciclos (una página que apunta a su padre...) se cortan
        og = getattr(obj, "objgen", (0, 0))
        indirect = og != (0, 0) and not skip
        if indirect:
            if og in self.seen:
                return self.seen[og]
            self.seen[og] = ("cycle",)
        value = self._value(obj, depth, skip)
        if indirect:
            self.seen[og] = value
        return value

    def _value(self, obj, depth, skip):
        if isinstance(obj, pikepdf.Stream):
            return ("stream", self._dict(obj, depth, skip), self.data(obj))
        if isinstance(obj, pikepdf.Dictionary):
            return ("dict", self._dict(obj, depth, skip))
        if isinstance(obj, pikepdf.Array):
            return tuple(self(item, depth + 1) for item in obj)
        if isinstance(obj, pikepdf.Name):
            return str(obj)
        if isinstance(obj, pikepdf.String):
            return bytes(obj)
        if isinstance(obj, (Decimal, float)):
            # (con seis cifras significativas: MuPDF guarda los reales como float de 32 bits, y al escribir el
            # archivo entero cambia 952.14844 por 952.1485, una milmillonésima de punto en un ancho de letra)
            return float(f"{float(obj):.6g}")
        if isinstance(obj, (bool, int)):
            return obj
        if obj is None or (hasattr(pikepdf, "Null") and isinstance(obj, type(None))):
            return None
        try:
            return repr(obj)
        except Exception:  # (an object pikepdf can't show: compared by its kind)
            return type(obj).__name__

    def _dict(self, obj, depth, skip):
        out = []
        for key in sorted(obj.keys()):
            if key in SKIP or key in skip:
                continue
            try:
                out.append((key, self(obj[key], depth + 1)))
            except (pikepdf.PdfError, ValueError, TypeError, RecursionError):
                out.append((key, "unreadable"))
        return tuple(out)

    @staticmethod
    def data(stream: pikepdf.Stream) -> tuple:
        """What a stream holds: (the filters kept as they are, the SHA-256 of its data)."""
        filters = stream.get("/Filter")
        names = [str(f) for f in filters] if isinstance(filters, pikepdf.Array) else [str(filters)] if filters else []
        kept = tuple(f for f in names if f in LOSSY)
        try:
            data = stream.read_bytes(pikepdf.StreamDecodeLevel.generalized)
        except pikepdf.PdfError:
            # (JPEG y compañía: sus bytes tal como están; o un flujo roto, también)
            try:
                data = stream.read_raw_bytes()
            except pikepdf.PdfError:
                data = b"unreadable"
        return kept, hashlib.sha256(data).hexdigest()


def _inherited(page: pikepdf.Dictionary, key: str):
    """The value of KEY for PAGE, from it or from the tree above it."""
    node, steps = page, 0
    while node is not None and steps < 64:
        if key in node:
            return node[key]
        node, steps = node.get("/Parent"), steps + 1
    return None


def _contents(page: pikepdf.Dictionary) -> str:
    """The SHA-256 of the content of PAGE, its streams decoded and joined."""
    contents = page.get("/Contents")
    streams = list(contents) if isinstance(contents, pikepdf.Array) else [contents] if contents is not None else []
    h = hashlib.sha256()
    for s in streams:
        try:
            data = s.read_bytes()
            # (un flujo de solo espacios es uno vacío: así llena pdfdoc.fill_empty_streams los de un cifrado)
            h.update(b"" if not data.strip() else data)
        except (pikepdf.PdfError, AttributeError):
            h.update(b"unreadable")
        h.update(b"\n")
    return h.hexdigest()


def _box(page: pikepdf.Dictionary, key: str):
    """The box KEY of PAGE as numbers (CropBox: the MediaBox if it has none; the others: the CropBox)."""
    value = _inherited(page, key) if key in INHERITED else page.get(key)
    if value is None:
        value = _inherited(page, "/MediaBox") if key == "/CropBox" else None
        if value is None and key in ("/BleedBox", "/TrimBox", "/ArtBox"):
            return _box(page, "/CropBox")
    try:
        x0, y0, x1, y1 = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    return round(min(x0, x1), 3), round(min(y0, y1), 3), round(max(x0, x1), 3), round(max(y0, y1), 3)


def page_aspects(page: pikepdf.Dictionary, canon: _Canon) -> dict[str, object]:
    """What is compared of PAGE (a page dictionary), by aspect."""
    out: dict[str, object] = {"content": _contents(page)}
    resources = _inherited(page, "/Resources")
    resources = resources if isinstance(resources, pikepdf.Dictionary) else pikepdf.Dictionary()
    for kind in RESOURCES:
        out[f"resources/{kind[1:]}"] = canon(resources.get(kind)) if kind in resources else None
    # (lo demás de los recursos, juntos: /ProcSet y lo raro)
    out["resources/other"] = canon(resources, skip=set(RESOURCES) | {"/ProcSet"})
    for key in BOXES:
        out[f"box/{key[1:]}"] = _box(page, key)
    try:
        out["rotate"] = int(_inherited(page, "/Rotate") or 0) % 360
    except (TypeError, ValueError):
        out["rotate"] = 0
    out["page/other"] = canon(page, skip=PAGE_OWN)
    annots = page.get("/Annots")
    out["annotations"] = len(annots) if isinstance(annots, pikepdf.Array) else 0
    return out


def _structure(pdf: pikepdf.Pdf) -> tuple:
    """The tags of PDF: the kinds of its structure elements, in order (/S), with its role map, MarkInfo and
    language."""
    root = pdf.Root
    tree = root.get("/StructTreeRoot")
    kinds: list[str] = []
    if isinstance(tree, pikepdf.Dictionary):
        stack, seen = [tree.get("/K")], set()
        while stack and len(kinds) < 200_000:
            node = stack.pop()
            if isinstance(node, pikepdf.Array):
                stack.extend(reversed(list(node)))
            elif isinstance(node, pikepdf.Dictionary):
                og = node.objgen
                if og != (0, 0):
                    if og in seen:
                        continue
                    seen.add(og)
                if "/S" in node:
                    kinds.append(str(node.S))
                if "/K" in node:
                    stack.append(node.K)
    canon = _Canon()
    role = canon(tree.get("/RoleMap")) if isinstance(tree, pikepdf.Dictionary) else None
    return tuple(kinds), role, canon(root.get("/MarkInfo")), canon(root.get("/Lang"))


def _metadata(pdf: pikepdf.Pdf):
    """The SHA-256 of the XMP metadata of PDF (None: it has none)."""
    meta = pdf.Root.get("/Metadata")
    if not isinstance(meta, pikepdf.Stream):
        return None
    return _Canon.data(meta)[1]


def _short(value, limit: int = 160) -> str:
    """VALUE, shortened, for a report."""
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def compare_structure(before: Path | str, after: Path | str, pages: Sequence[tuple[int, int]],
                      password: str = "") -> list[Difference]:
    """The differences of structure between the pages PAGES ((page before, page after), from 1) of BEFORE and
    AFTER, and of their documents."""
    out: list[Difference] = []
    with pikepdf.open(before, password=password) as old, pikepdf.open(after, password=password) as new:
        a, b = _Canon(), _Canon()
        for i, j in pages:
            mine = page_aspects(old.pages[i - 1].obj, a)
            theirs = page_aspects(new.pages[j - 1].obj, b)
            for aspect, value in mine.items():
                if theirs.get(aspect) != value:
                    detail = ("changed" if aspect in ("content", "page/other") or aspect.startswith("resources")
                              else f"{_short(value)} -> {_short(theirs.get(aspect))}")
                    out.append(Difference(i, aspect, detail))
        # El documento: perfiles de salida, metadatos, Info, etiquetas, el resto del catálogo
        if a(old.Root.get("/OutputIntents")) != b(new.Root.get("/OutputIntents")):
            out.append(Difference(None, "output intents", "changed"))
        if _metadata(old) != _metadata(new):
            out.append(Difference(None, "metadata", "XMP changed"))
        info_a = dict(a(old.trailer.get("/Info"))[1]) if isinstance(old.trailer.get("/Info"), pikepdf.Dictionary) else {}
        info_b = dict(b(new.trailer.get("/Info"))[1]) if isinstance(new.trailer.get("/Info"), pikepdf.Dictionary) else {}
        for key in sorted(set(info_a) | set(info_b)):
            if info_a.get(key) != info_b.get(key):
                out.append(Difference(None, f"info/{key[1:]}", f"{_short(info_a.get(key))} -> {_short(info_b.get(key))}"))
        if _structure(old) != _structure(new):
            out.append(Difference(None, "tags", "structure changed"))
        own_a = dict(a(old.Root, skip=CATALOG_OWN)[1])
        own_b = dict(b(new.Root, skip=CATALOG_OWN)[1])
        for key in sorted(set(own_a) | set(own_b)):
            if own_a.get(key) != own_b.get(key):
                out.append(Difference(None, f"catalog/{key[1:]}", "changed"))
    return out


# --------------------------------------------------------------------- rendering

def _pixels(doc: pymupdf.Document, number: int, dpi: int) -> pymupdf.Pixmap:
    """Page NUMBER (from 1) of DOC drawn in CMYK at DPI, without annotations and without its turn."""
    # Sin /Annots, y no solo sin dibujarlas: con una anotación que se mezcla (un resaltado, Multiply), MuPDF
    # compone toda la página en un grupo de transparencia, y los colores gestionados cambian uno o dos niveles
    xref = doc.page_xref(number - 1)
    if doc.xref_get_key(xref, "Annots")[0] != "null":
        doc.xref_set_key(xref, "Annots", "null")  # (only in memory: DOC is never saved)
    page = doc[number - 1]
    if page.rotation:
        page.set_rotation(0)  # (only in memory: DOC is never saved)
    return page.get_pixmap(dpi=dpi, colorspace=pymupdf.csCMYK, annots=False, alpha=False)


def compare_render(before: Path | str, after: Path | str, pages: Sequence[tuple[int, int]], dpi: int = 72,
                   password: str = "") -> list[Difference]:
    """The pages PAGES that MuPDF draws otherwise in AFTER than in BEFORE (in CMYK, pixel by pixel)."""
    out = []
    old, new = pymupdf.open(before), pymupdf.open(after)
    try:
        for d in (old, new):
            if d.needs_pass:
                d.authenticate(password)
        for i, j in pages:
            a, b = _pixels(old, i, dpi), _pixels(new, j, dpi)
            if (a.width, a.height) != (b.width, b.height):
                out.append(Difference(i, "render", f"size {a.width}x{a.height} -> {b.width}x{b.height}"))
            elif a.samples != b.samples:
                x, y = a.samples, b.samples
                # (cuántos píxeles difieren, de cuatro bytes cada uno)
                changed = sum(1 for k in range(0, len(x), 4) if x[k:k + 4] != y[k:k + 4])
                out.append(Difference(i, "render", f"{changed} of {a.width * a.height} pixels differ"))
    finally:
        old.close()
        new.close()
    return out


def _plates(path: Path | str, folder: Path, dpi: int, password: str,
            numbers: Sequence[int]) -> dict[int, dict[str, Path]]:
    """The separations of the pages NUMBERS (from 1) of the PDF at PATH, drawn by Ghostscript in FOLDER:
    {page: {plate name: TIFF}}. Each page in a run of its own (several at once): what Ghostscript drew
    before a page changes it, a few pixels at the edges of its letters (its cache of glyphs)."""
    # (del submódulo: con Python 3.15 de Fedora, concurrent.futures daba a veces un 'lazy_import' sin resolver)
    from concurrent.futures.thread import ThreadPoolExecutor

    gs = shutil.which("gs") or shutil.which("gswin64c")

    def draw(number: int) -> None:
        command = [gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=tiffsep", f"-r{dpi}",
                   "-dShowAnnots=false", f"-dFirstPage={number}", f"-dLastPage={number}",
                   "-o", str(folder / f"p{number:06d}.tif")]
        subprocess.run(command + [str(plainfile)], check=True, capture_output=True, timeout=600)

    numbers = sorted(set(numbers))
    # Ghostscript recibe una copia descifrada (privada, borrada al final), no -sPDFPassword: ps la mostraría
    with plaincopy.plain(path, password, prefix="printcheck-plain-") as plainfile, \
            ThreadPoolExecutor(max_workers=max(1, min(8, (os.cpu_count() or 2) // 2))) as pool:
        list(pool.map(draw, numbers))
    out: dict[int, dict[str, Path]] = {}
    for f in folder.glob("p*(*).tif"):
        m = re.fullmatch(r"p(\d{6})\((.*)\)\.tif", f.name)
        if m:
            out.setdefault(int(m[1]), {})[m[2]] = f
    return out


def separations_available() -> bool:
    """Whether Ghostscript is there, to draw the separations."""
    return bool(shutil.which("gs") or shutil.which("gswin64c"))


def _turned_like(before: Path | str, after: Path | str, pages: Sequence[tuple[int, int]], password: str,
                 folder: Path) -> Path:
    """BEFORE, or a copy in FOLDER whose pages are turned as their pages in AFTER (only their /Rotate changed):
    a turned page is rasterized otherwise, a pixel here and there, and so both are rasterized alike."""
    with pikepdf.open(before, password=password) as old, pikepdf.open(after, password=password) as new:
        turns = {}
        for i, j in pages:
            a = int(_inherited(old.pages[i - 1].obj, "/Rotate") or 0) % 360
            b = int(_inherited(new.pages[j - 1].obj, "/Rotate") or 0) % 360
            if a != b and i not in turns:
                turns[i] = b
        if not turns:
            return Path(before)
        for i, angle in turns.items():
            old.pages[i - 1].obj.Rotate = angle
        target = folder / "turned.pdf"
        old.save(target, fix_metadata_version=False)
    return target


def compare_separations(before: Path | str, after: Path | str, pages: Sequence[tuple[int, int]], dpi: int = 72,
                        password: str = "") -> list[Difference]:
    """The plates (CMYK and each spot colour) that differ between the pages PAGES of BEFORE and AFTER, as
    Ghostscript separates them (a page turned otherwise, compared turned alike: see _turned_like)."""
    from PIL import Image, ImageChops

    out = []
    with tempfile.TemporaryDirectory(prefix="printcheck-") as tmp:
        one, two = Path(tmp, "a"), Path(tmp, "b")
        one.mkdir()
        two.mkdir()
        before = _turned_like(before, after, pages, password, Path(tmp))
        old = _plates(before, one, dpi, password, [i for i, _ in pages])
        new = _plates(after, two, dpi, password, [j for _, j in pages])
        for i, j in pages:
            mine, theirs = old.get(i, {}), new.get(j, {})
            for name in sorted(set(mine) | set(theirs)):
                if name not in theirs or name not in mine:
                    out.append(Difference(i, f"plate/{name}", "missing after" if name in mine else "new"))
                    continue
                with Image.open(mine[name]) as x, Image.open(theirs[name]) as y:
                    if x.size != y.size:
                        out.append(Difference(i, f"plate/{name}", f"size {x.size} -> {y.size}"))
                        continue
                    diff = ImageChops.difference(x.convert("L"), y.convert("L"))
                    if diff.getbbox() is not None:
                        changed = x.size[0] * x.size[1] - diff.histogram()[0]
                        out.append(Difference(i, f"plate/{name}", f"differs ({changed} pixels)"))
    return out


# --------------------------------------------------------------------- soundness

def qpdf_check(path: Path | str, password: str = "") -> int | None:
    """What qpdf --check says of PATH: 0 sound, 2 errors, 3 warnings; None if qpdf isn't there."""
    qpdf = shutil.which("qpdf")
    if not qpdf:
        return None
    # The password goes by stdin (its first line), never on the command line
    command = [qpdf, "--check"] + (["--password-file=-"] if password else []) + [str(path)]
    return subprocess.run(command, input=(password + "\n").encode() if password else None, capture_output=True,
                          timeout=600).returncode


# --------------------------------------------------------------------- all

def page_count(path: Path | str, password: str = "") -> int:
    with pikepdf.open(path, password=password) as pdf:
        return len(pdf.pages)


def compare(before: Path | str, after: Path | str, pages: Sequence[tuple[int, int]] | None = None, *,
            ignore: Iterable[str] = (), dpi: int = 72, render: bool = True, separations: bool | None = None,
            check: bool = True, password: str = "") -> list[Difference]:
    """Everything that differs between BEFORE and AFTER (see the module). PAGES: the pages to compare,
    (page before, page after) from 1; else each page with the one in its place (and a different number of
    pages is a difference). IGNORE: aspects not reported (a name, or its start before "/": "info" ignores
    "info/ModDate"). SEPARATIONS: None, if Ghostscript is there. CHECK: with qpdf, if it is there."""
    out: list[Difference] = []
    if pages is None:
        n, m = page_count(before, password), page_count(after, password)
        if n != m:
            out.append(Difference(None, "pages", f"{n} -> {m}"))
        pages = [(k, k) for k in range(1, min(n, m) + 1)]
    structure = compare_structure(before, after, pages, password)
    out += structure
    if render:
        out += compare_render(before, after, pages, dpi, password)
    if separations is None:
        separations = separations_available()
    if separations:
        out += compare_separations(before, after, pages, dpi, password)
    if check:
        mine, theirs = qpdf_check(before, password), qpdf_check(after, password)
        # (peor que antes: errores donde no había, o avisos donde todo estaba bien)
        rank = {0: 0, 3: 1, 2: 2}
        if mine is not None and theirs is not None and rank.get(theirs, 2) > rank.get(mine, 2):
            out.append(Difference(None, "soundness", f"qpdf --check: {mine} -> {theirs}"))
    skipped = set(ignore)
    return [d for d in out if d.aspect not in skipped and d.aspect.split("/")[0] not in skipped]
