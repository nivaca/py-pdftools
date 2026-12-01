"""Exporting a PDF: its pages as pictures (PNG, JPEG or TIFF, at a resolution, in colour or grey), the
pictures it holds (as they are stored, or as PNG when they have a mask that makes parts of them transparent),
and its text (plain, HTML, or Markdown, whose headings are guessed from the size of the letters)."""

from __future__ import annotations

import collections
import html
import re
import struct
import zlib
from pathlib import Path

import pymupdf

from ..core import pdfdoc
from ..core.filename import resolve
from ..core import progress as steps  # (otro nombre: algunas funciones reciben un progress suyo)
from ..core.interface import tr

PICTURE_FORMATS = ("png", "jpg", "tiff")
TEXT_FORMATS = ("txt", "html", "md")


class ExportError(Exception):
    pass


def _open(path: Path, password: str) -> pymupdf.Document:
    return pdfdoc.open_pdf(path, password, ExportError, ExportError)


def _names(doc: pymupdf.Document, pages: list[int]) -> dict[int, str]:
    """A part of a file name for each of PAGES: its number, with zeros to sort well (and its label, if it has
    another one)."""
    from ..annotate.exchange import doc_labels

    width = len(str(doc.page_count))
    read = doc_labels(doc)  # (como las lee pikepdf: el PyMuPDF de algunas distribuciones las lee mal)
    out = {}
    for n in pages:
        label = read[n] if n < len(read) else ""
        safe = re.sub(r"[^\w.-]+", "_", label).strip("_")
        out[n] = f"{n + 1:0{width}}" + (f"-{safe}" if safe and safe != str(n + 1) else "")
    return out


def page_paths(source: Path, folder: Path, pages: list[int] | None = None, fmt: str = "png", password: str = "",
               stem: str = "") -> list[Path]:
    """The files export_pages would write (to ask first about those already there)."""
    with _open(source, password) as doc:
        pages = list(range(doc.page_count)) if pages is None else pages
        names = _names(doc, pages)
    stem = stem or source.stem
    return [folder / f"{stem}-{names[n]}.{fmt}" for n in pages]


def image_paths_there(folder: Path, stem: str) -> list[Path]:
    """The pictures of an earlier export_images of STEM already in FOLDER (STEM-p3-1.jpg...)."""
    form = re.compile(rf"{re.escape(stem)}-p\d+-\d+\.\w+")
    try:
        return [p for p in folder.iterdir() if form.fullmatch(p.name)] if folder.is_dir() else []
    except OSError:
        return []


# ----------------------------------------------------------------- TIFF (PyMuPDF writes none without Pillow)

def write_tiff(pix: pymupdf.Pixmap, path: Path, dpi: int):
    """PIX (grey or RGB, without alpha) as a TIFF file, compressed with Deflate (as libtiff and every program
    that reads TIFF read it), with its resolution."""
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    if pix.n not in (1, 3):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    width, height, n = pix.width, pix.height, pix.n
    rows = bytes(pix.samples)
    if pix.stride != width * n:
        rows = b"".join(rows[y * pix.stride:y * pix.stride + width * n] for y in range(height))
    data = zlib.compress(rows, 6)
    entries = []  # (etiqueta, tipo, cuántos, valor o posición)

    def entry(tag, kind, count, value):
        entries.append((tag, kind, count, value))

    header = 8
    bits_at = header + len(data) + (len(data) % 2)
    res_at = bits_at + (6 if n == 3 else 0)
    entry(256, 4, 1, width)  # ImageWidth
    entry(257, 4, 1, height)  # ImageLength
    entry(258, 3, n, bits_at if n == 3 else 8)  # BitsPerSample
    entry(259, 3, 1, 8)  # Compression: Deflate (zlib)
    entry(262, 3, 1, 2 if n == 3 else 1)  # Photometric: RGB, o gris con el negro en 0
    entry(273, 4, 1, header)  # StripOffsets (una sola tira: la imagen entera)
    entry(277, 3, 1, n)  # SamplesPerPixel
    entry(278, 4, 1, height)  # RowsPerStrip
    entry(279, 4, 1, len(data))  # StripByteCounts
    entry(282, 5, 1, res_at)  # XResolution
    entry(283, 5, 1, res_at + 8)  # YResolution
    entry(296, 3, 1, 2)  # ResolutionUnit: pulgadas
    extra = (b"\x00" if len(data) % 2 else b"") + (struct.pack("<3H", 8, 8, 8) if n == 3 else b"") + \
        struct.pack("<4I", dpi, 1, dpi, 1)
    ifd_at = res_at + 16
    out = bytearray(b"II*\x00" + struct.pack("<I", ifd_at))
    out += data + extra
    out += struct.pack("<H", len(entries))
    for tag, kind, count, value in entries:
        if kind == 3 and count == 1:
            out += struct.pack("<HHIHH", tag, kind, count, value, 0)
        else:
            out += struct.pack("<HHII", tag, kind, count, value)
    out += struct.pack("<I", 0)
    path.write_bytes(bytes(out))


# ----------------------------------------------------------------- pages as pictures

def export_pages(source: Path, folder: Path, pages: list[int] | None = None, fmt: str = "png", dpi: int = 150,
                 gray: bool = False, quality: int = 90, password: str = "", stem: str = "",
                 progress=None, existing: str = "replace") -> list[Path]:
    """PAGES (0-based; all if None) of SOURCE drawn as pictures in FOLDER, in the format FMT (of
    PICTURE_FORMATS), at DPI, in grey if GRAY; a JPEG with QUALITY. Named STEM-number(-label).ext.
    PROGRESS(done, total), if given, after each. A file of that name already there: replaced, the new one
    renamed, or skipped, as EXISTING says (core/filename.resolve). Returns their paths."""
    if fmt not in PICTURE_FORMATS:
        raise ExportError(tr("Unknown format: {format}", format=fmt))
    folder.mkdir(parents=True, exist_ok=True)
    with _open(source, password) as doc:
        pages = list(range(doc.page_count)) if pages is None else pages
        names = _names(doc, pages)
        stem = stem or source.stem
        out = []
        for i, n in enumerate(pages):
            steps.report(i + 1, len(pages), tr("page {number}", number=n + 1))
            path = resolve(folder / f"{stem}-{names[n]}.{fmt}", existing)
            if path is None:  # (ya estaba, y se pidió dejarlo)
                if progress is not None:
                    progress(i + 1, len(pages))
                continue
            pix = doc[n].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY if gray else pymupdf.csRGB, alpha=False)
            try:
                if fmt == "tiff":
                    write_tiff(pix, path, dpi)
                elif fmt == "jpg":
                    pix.set_dpi(dpi, dpi)
                    pix.save(path, jpg_quality=quality)
                else:
                    pix.set_dpi(dpi, dpi)
                    pix.save(path)
            except (OSError, RuntimeError, ValueError) as e:
                raise ExportError(tr("{path} cannot be written: {error}", path=path, error=e)) from None
            out.append(path)
            if progress is not None:
                progress(i + 1, len(pages))
        return out


# ----------------------------------------------------------------- the pictures it holds

def export_images(source: Path, folder: Path, pages: list[int] | None = None, smallest: int = 32,
                  password: str = "", stem: str = "", existing: str = "replace") -> list[Path]:
    """The pictures that PAGES (all if None) of SOURCE show, each once, written in FOLDER as they are
    stored (JPEG as JPEG...), or as PNG if a mask makes parts of them transparent; those smaller than
    SMALLEST pixels on a side (marks, rules) left out. Returns their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = stem or source.stem
    out, seen = [], set()
    with _open(source, password) as doc:
        pages = list(range(doc.page_count)) if pages is None else pages
        width = len(str(doc.page_count))
        for n in pages:
            for k, info in enumerate(doc[n].get_images(full=True), 1):
                xref, smask, w, h = info[0], info[1], info[2], info[3]
                if xref in seen or min(w, h) < smallest:
                    continue
                seen.add(xref)
                base = folder / f"{stem}-p{n + 1:0{width}}-{k}"
                try:
                    if smask:
                        path = resolve(base.with_suffix(".png"), existing)
                        if path is None:
                            continue
                        pix = pymupdf.Pixmap(pymupdf.Pixmap(doc, xref), pymupdf.Pixmap(doc, smask))
                        pix.save(path)
                    else:
                        found = doc.extract_image(xref)
                        if not found or not found.get("image"):
                            continue
                        path = resolve(base.with_suffix("." + found.get("ext", "png")), existing)
                        if path is None:
                            continue
                        path.write_bytes(found["image"])
                except (OSError, RuntimeError, ValueError) as e:
                    raise ExportError(tr("{path} cannot be written: {error}", path=base, error=e)) from None
                out.append(path)
    return out


# ----------------------------------------------------------------- the text

SMALLEST_PICTURE = 32  # pixels: pictures narrower or lower than this (rules, ornaments) are left out of the text
# Las banderas más nuevas de MuPDF (1.27): las columnas de una página leídas una tras otra (SEGMENT), y los
# tachados y subrayados de cada tramo (COLLECT_STYLES, en char_flags). Un PyMuPDF más viejo no las tiene.
SEGMENT = getattr(pymupdf, "TEXT_SEGMENT", 0)
STYLES = getattr(pymupdf, "TEXT_COLLECT_STYLES", 0)
STRUCK = 1  # (the bit of a struck out span, in char_flags)


def _flat(blocks: list):
    """The blocks of text and pictures of BLOCKS, in order: those inside a block of structure (type 2, as
    TEXT_SEGMENT gives the columns of a page) taken out of it."""
    for block in blocks:
        if block.get("type") == 2:
            yield from _flat(block.get("blocks", []))
        else:
            yield block


def _markdown(page: pymupdf.Page, body: float, pictures: Path | None = None) -> str:
    """The text of PAGE as Markdown: headings for the lines in letters larger than the body's (BODY), bold
    and italic kept, what is struck out struck out (~~), lists of bullets as lists, words cut at the end of a line
    joined again, columns one after the other. With PICTURES (a folder), the pictures of the page too, written
    there and named in the text where they are."""
    out = []
    flags = pymupdf.TEXTFLAGS_TEXT | SEGMENT | STYLES | (pymupdf.TEXT_PRESERVE_IMAGES if pictures is not None else 0)
    for block in _flat(page.get_text("dict", flags=flags)["blocks"]):
        if block.get("type") == 1 and pictures is not None:
            data, ext = block.get("image") or b"", block.get("ext") or "png"
            if data and min(block.get("width", 0), block.get("height", 0)) >= SMALLEST_PICTURE:
                name = f"page{page.number + 1}-{len(out) + 1}.{ext}"
                (pictures / name).write_bytes(data)
                out.append(f"![]({name})")
            continue
        if block.get("type") != 0:
            continue
        lines, sizes = [], []
        for line in block["lines"]:
            parts = []
            for span in line["spans"]:
                text = span["text"]
                if not text.strip():
                    parts.append(text)
                    continue
                sizes.append((span["size"], len(text)))
                bold, italic = span["flags"] & 16, span["flags"] & 2
                struck = span.get("char_flags", 0) & STRUCK if STYLES else 0
                core = text.strip()
                mark = "~~" if struck else ""
                mark += "**" if bold else ""
                mark += "*" if italic else ""
                lead, tail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
                parts.append(f"{lead}{mark}{core}{mark[::-1]}{tail}" if mark else text)
            lines.append("".join(parts).strip())
        text = ""
        for line in lines:
            if not line:
                continue
            if text.endswith("-") and line[:1].islower():
                text = text[:-1] + line
            else:
                text = (text + " " + line) if text else line
        if not text:
            continue
        size = max(sizes, key=lambda s: s[1])[0] if sizes else body
        if size >= body * 1.6 and len(text) < 200:
            text = "# " + text.replace("**", "")
        elif size >= body * 1.3 and len(text) < 200:
            text = "## " + text.replace("**", "")
        elif size >= body * 1.12 and len(text) < 200:
            text = "### " + text.replace("**", "")
        elif re.match(r"^[•◦▪‣·–-]\s", text):
            text = "- " + text[2:].lstrip()
        out.append(text)
    return "\n\n".join(out)


def _body_size(doc: pymupdf.Document, pages: list[int]) -> float:
    """The size of the letters of most of the text of PAGES."""
    count: collections.Counter = collections.Counter()
    for n in pages:
        for block in doc[n].get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    count[round(span["size"], 1)] += len(span["text"].strip())
    return count.most_common(1)[0][0] if count else 11.0


def markdown(source: Path, pages: list[int] | None = None, password: str = "",
             pictures: Path | None = None) -> str:
    """The text of PAGES (all if None) of SOURCE as Markdown (see _markdown); with PICTURES, a folder where its
    pictures are written, and named in the text."""
    with _open(source, password) as doc:
        pages = list(range(doc.page_count)) if pages is None else pages
        size = _body_size(doc, pages)
        parts = [_markdown(doc[n], size, pictures) for n in pages]
    return "\n\n".join(p for p in parts if p) + "\n"


def export_text(source: Path, target: Path, fmt: str = "", pages: list[int] | None = None,
                password: str = "") -> int:
    """The text of PAGES (all if None) of SOURCE written as TARGET: plain text (pages apart by a form
    feed), HTML or Markdown, FMT or by TARGET's extension. Returns how many characters of text it has."""
    fmt = fmt or {".htm": "html", ".html": "html", ".md": "md", ".markdown": "md"}.get(target.suffix.lower(), "txt")
    with _open(source, password) as doc:
        pages = list(range(doc.page_count)) if pages is None else pages
        if fmt == "html":
            title = html.escape((doc.metadata or {}).get("title") or source.stem)
            body = "\n".join(f'<section class="page" id="page-{n + 1}">\n'
                             f'{doc[n].get_text("xhtml", flags=pymupdf.TEXTFLAGS_XHTML | SEGMENT)}\n</section>'
                             for n in pages)
            text = (f'<!DOCTYPE html>\n<html>\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n</head>\n'
                    f"<body>\n{body}\n</body>\n</html>\n")
            count = sum(len(doc[n].get_text()) for n in pages)
        elif fmt == "md":
            size = _body_size(doc, pages)
            parts = [_markdown(doc[n], size) for n in pages]
            text = "\n\n".join(p for p in parts if p) + "\n"
            count = len(text)
        else:
            # (las columnas, una tras otra: no renglón a renglón a lo ancho de la página)
            parts = [doc[n].get_text(flags=pymupdf.TEXTFLAGS_TEXT | SEGMENT) for n in pages]
            text = "\f".join(parts)
            count = sum(map(len, parts))
    try:
        target.write_text(text, encoding="utf-8")
    except OSError as e:
        raise ExportError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    return count
