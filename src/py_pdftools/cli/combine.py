"""py-pdftools combine, from-images, reduce y rasterize: varios PDF hechos uno, un PDF hecho de imágenes (ver
pages/combine.py), un PDF más pequeño (pages/reduce.py) y uno con páginas convertidas en imágenes, sin texto
(pages/rasterize.py)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..core.interface import ntr, tr
from ..pages import combine, rasterize, reduce
from ..pages.combine import CombineError


def _part(text: str) -> combine.Part:
    """'book.pdf' or 'book.pdf:1-3,7' (the pages chosen, after the last ':' if what is before it is a file)."""
    head, sep, pages = text.rpartition(":")
    if sep and head and not Path(text).is_file() and Path(head).is_file():
        return combine.Part(Path(head), pages)
    return combine.Part(Path(text))


def build_combine_parser(prog: str = "py-pdftools combine") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=prog, description=tr("Combine PDFs into one: their pages one file after another, with their "
                                  "links, annotations and form fields. FILE:PAGES takes only those pages, in "
                                  "that order (book.pdf:1-3,7)."))
    p.add_argument("inputs", nargs="+", metavar=tr("FILE"), help=tr("a PDF, or PDF:PAGES"))
    p.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    p.add_argument("--bookmarks", choices=combine.BOOKMARKS, default="files",
                   help=tr("one for each file, with its own under it (default); those of the files as they are; "
                           "or none"))
    p.add_argument("--labels", action="store_true", help=tr("keep the page labels of each file"))
    p.add_argument("--blank-after-odd", action="store_true",
                   help=tr("a blank page after a file of an odd number of pages (each begins on a right page)"))
    p.add_argument("--footer", action="store_true", help=tr("the name of its file at the foot of each page"))
    p.add_argument("--same-width", action="store_true", help=tr("every page as wide as the first"))
    p.add_argument("--fields-apart", action="store_true",
                   help=tr("keep the form fields of each file apart (renamed 1.name, 2.name...)"))
    p.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    return p


def build_images_parser(prog: str = "py-pdftools from-images") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=prog, description=tr("Make a PDF of pictures (photographs, scans): a page for each, in the order "
                                  "given, as big as the picture or on paper of a size."))
    p.add_argument("inputs", nargs="+", type=Path, metavar=tr("PICTURE"), help=tr("a picture (PNG, JPEG, TIFF…)"))
    p.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    p.add_argument("--paper", choices=list(combine.PAPERS), help=tr("put each picture on paper of this size"))
    g = p.add_mutually_exclusive_group()
    g.add_argument("--portrait", dest="landscape", action="store_false", default=None,
                   help=tr("the paper standing (else as each picture is)"))
    g.add_argument("--landscape", dest="landscape", action="store_true", help=tr("the paper lying"))
    p.add_argument("--margin", type=float, default=0, metavar="MM", help=tr("a margin, in millimetres"))
    p.add_argument("--straighten", action="store_true",
                   help=tr("photographs of pages flattened: each page's corners found, the table around taken out"))
    return p


def main_combine(argv: list[str] | None = None, prog: str = "py-pdftools combine") -> int:
    a = build_combine_parser(prog).parse_args(argv)
    parts = [combine.Part(p.path, p.pages, a.password) for p in map(_part, a.inputs)]
    try:
        count = combine.combine(parts, a.output, a.bookmarks, a.labels, blank_after_odd=a.blank_after_odd,
                                footer=a.footer, same_width=a.same_width, fields_apart=a.fields_apart)
    except CombineError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("Wrote {path} ({count} pages)", path=a.output, count=count))
    return 0


def main_images(argv: list[str] | None = None, prog: str = "py-pdftools from-images") -> int:
    a = build_images_parser(prog).parse_args(argv)
    try:
        count = combine.from_images(a.inputs, a.output, a.paper or "", a.landscape, a.margin,
                                    straighten=a.straighten)
    except CombineError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("Wrote {path} ({count} pages)", path=a.output, count=count))
    return 0


def build_reduce_parser(prog: str = "py-pdftools reduce") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=prog, description=tr("Make a smaller copy of a PDF: its pictures at a lower resolution (those "
                                  "above it, as they are shown) and more compressed, its fonts reduced to the "
                                  "characters used, what nothing uses taken out."))
    p.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    p.add_argument("--level", choices=[k for k, *_ in reduce.LEVELS], default="medium",
                   help=tr("high: pictures at 220 dpi; medium (default): 150 dpi; small: 96 dpi, more compressed; "
                           "lossless: the pictures untouched; bitonal: text scans in black and white (CCITT G4); "
                           "bitonal-uneven: the same, for uneven light"))
    p.add_argument("--dpi", type=int, help=tr("the resolution of the pictures (instead of that of the level)"))
    p.add_argument("--quality", type=int, help=tr("the JPEG quality of the pictures, 1-100"))
    p.add_argument("--gray", action="store_true", help=tr("pictures in grey"))
    p.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    return p


def main_reduce(argv: list[str] | None = None, prog: str = "py-pdftools reduce") -> int:
    a = build_reduce_parser(prog).parse_args(argv)
    base = reduce.options_of(a.level)
    options = reduce.Options(base.dpi if a.dpi is None else a.dpi,
                             base.quality if a.quality is None else max(1, min(100, a.quality)),
                             a.gray, base.fonts, base.bitonal)
    try:
        before, after = reduce.reduce(a.input, a.output, options, a.password)
    except reduce.ReduceError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("Wrote {path}: {before} → {after}", path=a.output, before=reduce.size_text(before),
             after=reduce.size_text(after)))
    return 0


def build_rasterize_parser(prog: str = "py-pdftools rasterize") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=prog, description=tr("Make a copy of a PDF with some or all of its pages as pictures: they look "
                                  "the same, but their text (and their annotations and form fields, drawn into "
                                  "the picture) can no longer be found, copied or extracted."))
    p.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    p.add_argument("--pages", default="", metavar=tr("PAGES"),
                   help=tr("the pages, e.g. 1-3,7,LAST; odd, even (default: all)"))
    p.add_argument("--dpi", type=int, default=300, help=tr("the resolution of the pictures (default 300)"))
    p.add_argument("--format", choices=("png", "jpg"), default="png",
                   help=tr("png (default): lossless, sharper text; jpg: smaller, for photographs"))
    p.add_argument("--quality", type=int, default=85, help=tr("the JPEG quality of the pictures, 1-100"))
    p.add_argument("--gray", action="store_true", help=tr("pictures in grey"))
    p.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    return p


def main_rasterize(argv: list[str] | None = None, prog: str = "py-pdftools rasterize") -> int:
    a = build_rasterize_parser(prog).parse_args(argv)
    if not 1 <= a.dpi <= 2400:
        print(f"{prog}: " + tr("the resolution must be between 1 and 2400 dpi"), file=sys.stderr)
        return 1
    options = rasterize.Options(a.dpi, a.format, max(1, min(100, a.quality)), a.gray)
    try:
        count = rasterize.rasterize(a.input, a.output, options, a.pages if a.pages.strip() else None, a.password)
    except rasterize.RasterizeError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("Wrote {path} ({count} pages as pictures)", path=a.output, count=count))
    return 0


def build_print_parser(prog: str = "py-pdftools for-print") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr(
        "Make a copy of a PDF for printing: its page boxes drawn, a draft without pictures, thin lines made "
        "thicker, the text (and lines) in black."))
    p.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    p.add_argument("--boxes", action="store_true", help=tr("draw the boxes each page declares (paper, bleed, trim, art)"))
    p.add_argument("--draft", action="store_true", help=tr("each picture replaced by a box with a cross"))
    p.add_argument("--thin-lines", type=float, default=0.0, metavar=tr("POINTS"),
                   help=tr("lines thinner than this made this wide (e.g. 0.5)"))
    p.add_argument("--black-text", action="store_true", help=tr("all the text in black"))
    p.add_argument("--black-lines", action="store_true", help=tr("all the lines in black"))
    p.add_argument("--password", default="", help=tr("the password of the PDF, if it has one"))
    return p


def main_print(argv: list[str] | None = None, prog: str = "py-pdftools for-print") -> int:
    from ..pages import printcopy

    a = build_print_parser(prog).parse_args(argv)
    options = printcopy.Options(a.boxes, a.draft, max(0.0, a.thin_lines), a.black_text, a.black_lines)
    try:
        done = printcopy.make(a.input, a.output, options, a.password)
    except printcopy.PrintCopyError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("Wrote {path}", path=a.output))
    return 0 if done is not None else 1


def build_scans_parser(prog: str = "py-pdftools clean-scans") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr("Clean scanned pages: straighten them, crop them to the "
                                                          "text, split two-page spreads, make the background even."))
    p.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    p.add_argument("--no-straighten", action="store_true", help=tr("leave small tilts as they are"))
    p.add_argument("--no-crop", action="store_true", help=tr("don't crop the pages to the text"))
    p.add_argument("--margin", type=float, default=3.0, metavar="MM", help=tr("the margin around the text, in mm"))
    p.add_argument("--split", action="store_true", help=tr("split two-page spreads at the gutter"))
    p.add_argument("--even", action="store_true", help=tr("make the background even (the pictures written again)"))
    p.add_argument("--specks", action="store_true", help=tr("with --even, remove specks too"))
    p.add_argument("--pages", default="", help=tr("the pages (1-5,8; all of them if not given)"))
    p.add_argument("--password", default="", help=tr("the password of the PDF, if it has one"))
    return p


def main_scans(argv: list[str] | None = None, prog: str = "py-pdftools clean-scans") -> int:
    import io

    import pikepdf
    import pymupdf

    from ..core.pagesel import PageError, parse_pages
    from ..pages import scans

    a = build_scans_parser(prog).parse_args(argv)
    options = scans.Options(not a.no_straighten, not a.no_crop, a.margin, a.split, a.even, a.even and a.specks)
    try:
        with pymupdf.open(a.input) as doc:
            if doc.needs_pass and not doc.authenticate(a.password):
                raise scans.ScanError(tr("{path}: wrong password", path=a.input))
            pages = parse_pages(a.pages, doc.page_count)
            found = scans.plans(a.input, a.password, pages, options)
            with pikepdf.open(a.input, password=a.password) as pdf:
                scans.apply(pdf, doc, found)
                data = io.BytesIO()
                pdf.save(data)
        out = pymupdf.open("pdf", data.getvalue())
        evened = (0, 0)
        if a.even:
            added = sorted(p.page for p in found if len(p.boxes) > 1)
            shifted = {n + sum(1 for x in added if x < n) for n in pages} | \
                {n + sum(1 for x in added if x < n) + 1 for n in added}
            evened = scans.clean_images(out, sorted(shifted), a.specks)
        out.save(a.output, garbage=3, deflate=True)
    except (scans.ScanError, PageError, pikepdf.PdfError, RuntimeError, OSError, ValueError) as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("Wrote {path}: {what}", path=a.output, what=scans.describe(found)) +
          (", " + ntr("{count} picture made even", "{count} pictures made even", evened[0]) if a.even else ""))
    return 0
