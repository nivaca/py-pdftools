"""py-pdftools export: the pages of a PDF as pictures, the pictures it holds, its tables (pages/tables.py), or
its text (see pages/export.py); and py-pdftools pdf-version, the version of PDFs shown or changed, or a linearized copy (pages/version.py)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..core.interface import tr
from ..core.pagesel import PageError, parse_pages
from ..pages import export


def build_parser(prog: str = "py-pdftools export") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr("Export the pages of a PDF as pictures, the pictures "
                                                          "it holds, its tables, or its text."))
    sub = p.add_subparsers(dest="command", metavar=tr("COMMAND"), required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    common.add_argument("--pages", default="", metavar=tr("PAGES"), help=tr("which pages (default: all)"))
    common.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    sp = sub.add_parser("pages", parents=[common], help=tr("the pages drawn as pictures (PNG, JPEG, TIFF)"))
    sp.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FOLDER"),
                    help=tr("the folder of the pictures"))
    sp.add_argument("--format", choices=export.PICTURE_FORMATS, default="png", help=tr("default: png"))
    sp.add_argument("--dpi", type=int, default=150, help=tr("the resolution (default: 150)"))
    sp.add_argument("--gray", action="store_true", help=tr("in grey"))
    sp.add_argument("--quality", type=int, default=90, help=tr("of a JPEG, 1-100 (default: 90)"))
    sp = sub.add_parser("images", parents=[common], help=tr("the pictures the pages show, each in a file"))
    sp.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FOLDER"),
                    help=tr("the folder of the pictures"))
    sp.add_argument("--smallest", type=int, default=32, metavar="PX",
                    help=tr("leave out those smaller than this on a side (default: 32)"))
    sp = sub.add_parser("tables", parents=[common], help=tr("the tables of the pages, as Markdown or CSV"))
    sp.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"),
                    help=tr("a .md file for all of them, or a folder for a CSV file each"))
    sp = sub.add_parser("text", parents=[common], help=tr("the text, as Markdown, HTML or plain text"))
    sp.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"),
                    help=tr("the file made (.md, .html or .txt: its extension says the format)"))
    return p


def main(argv: list[str] | None = None, prog: str = "py-pdftools export") -> int:
    a = build_parser(prog).parse_args(argv)
    try:
        pages = None
        if a.pages.strip():
            import pymupdf

            with pymupdf.open(a.input) as doc:
                count = doc.page_count
            pages = parse_pages(a.pages, count, keep_order=True)
        if a.command == "pages":
            made = export.export_pages(a.input, a.output, pages, a.format, a.dpi, a.gray, a.quality, a.password)
            print(tr("Wrote {count} pictures in {folder}", count=len(made), folder=a.output))
        elif a.command == "images":
            made = export.export_images(a.input, a.output, pages, a.smallest, a.password)
            print(tr("Wrote {count} pictures in {folder}", count=len(made), folder=a.output))
        elif a.command == "tables":
            from ..pages import tables

            count = tables.export(a.input, a.output, pages, a.password)
            print(tr("Wrote {count} tables in {path}", count=count, path=a.output))
        else:
            export.export_text(a.input, a.output, pages=pages, password=a.password)
            print(tr("Wrote {path}", path=a.output))
    except (export.ExportError, PageError, OSError, RuntimeError, ValueError) as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    return 0


def build_version_parser(prog: str = "py-pdftools pdf-version") -> argparse.ArgumentParser:
    from ..pages import version

    p = argparse.ArgumentParser(prog=prog, description=tr("Show the PDF version of files, or save a copy with "
                                                          "another (and say what the document uses that is newer "
                                                          "than it)."))
    p.add_argument("inputs", nargs="+", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("--set", choices=version.VERSIONS, metavar=tr("VERSION"),
                   help=tr("the version of the copy: {versions}", versions=", ".join(version.VERSIONS)))
    p.add_argument("--linearize", action="store_true",
                   help=tr("a linearized copy (fast web view): its first page shows before the whole file has "
                           "been downloaded"))
    p.add_argument("-o", "--output", type=Path, metavar=tr("FILE"),
                   help=tr("the PDF made (with --set or --linearize; one file)"))
    p.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    return p


def main_version(argv: list[str] | None = None, prog: str = "py-pdftools pdf-version") -> int:
    from ..pages import version

    a = build_version_parser(prog).parse_args(argv)
    try:
        if a.set is None and not a.linearize:
            for path in a.inputs:
                # Se dice también si está linealizado, como en las propiedades del documento
                fast = ", " + tr("linearized") if version.is_linearized(path, a.password) else ""
                print(f"{path}: PDF {version.version_of(path, a.password)}{fast}")
            return 0
        if a.output is None or len(a.inputs) != 1:
            print(f"{prog}: " + tr("--set and --linearize save one file: give one PDF and -o"), file=sys.stderr)
            return 1
        if a.set is not None:
            for text in version.newer_than(a.inputs[0], a.set, a.password):
                print(tr("Note: it uses {what}", what=text), file=sys.stderr)
            before = version.set_version(a.inputs[0], a.output, a.set, a.password)
            print(tr("Wrote {path}, as PDF {version} (it was {before})", path=a.output, version=a.set,
                     before=before))
        if a.linearize:
            # (con --set, se linealiza la copia ya hecha, en su sitio)
            version.linearize(a.output if a.set is not None else a.inputs[0], a.output, a.password)
            print(tr("Wrote {path}, linearized (fast web view)", path=a.output))
    except version.VersionError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    return 0


def build_audit_parser(prog: str = "py-pdftools audit") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr("What a PDF is made of: how many objects of each kind, and "
                                                          "the bytes of their streams; or one object, as written "
                                                          "in the file."))
    p.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("--object", type=int, metavar=tr("NUMBER"),
                   help=tr("show this object (its number), and the start of its stream's data"))
    p.add_argument("--pictures", action="store_true",
                   help=tr("list the pictures, each with its page, its pixels and its resolution as placed"))
    p.add_argument("--below", type=int, metavar="DPI",
                   help=tr("with --pictures, only those placed at less than this resolution"))
    p.add_argument("--password", default="", help=tr("the password of the PDF, if it has one"))
    return p


def main_audit(argv: list[str] | None = None, prog: str = "py-pdftools audit") -> int:
    from ..core import inspect
    from ..pages.reduce import size_text

    a = build_audit_parser(prog).parse_args(argv)
    try:
        if a.pictures:
            import pymupdf

            from ..core import imageres

            doc = pymupdf.open(a.input)
            if doc.needs_pass and not doc.authenticate(a.password):
                raise inspect.InspectError(tr("{path}: wrong password", path=a.input))
            for p in imageres.pictures(doc):
                if a.below is None or p.dpi < a.below:
                    print(f"{p.page + 1}\t{p.width}×{p.height}\t{p.dpi:.0f} dpi\t{p.colour}")
            return 0
        if a.object is not None:
            with inspect.open_pdf(a.input, a.password) as pdf:
                try:
                    obj = pdf.get_object(a.object, 0)
                except (ValueError, KeyError):
                    obj = None
                # (un número sin objeto da null: es un error, no un objeto)
                if obj is None or a.object <= 0:
                    raise inspect.InspectError(tr("there is no object {number}", number=a.object))
                print(inspect.text_of(obj))
                if isinstance(obj, __import__("pikepdf").Stream):
                    data, _ = inspect.stream_data(obj)
                    text = inspect.readable(data)
                    print("\nstream\n" + (text if text is not None else inspect.hex_dump(data, 512)))
            return 0
        found = inspect.stats(a.input, a.password)
    except inspect.InspectError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    print(tr("PDF {version}, {size}, {count} objects{locked}", version=found.version, size=size_text(found.size),
             count=found.objects, locked=", " + tr("encrypted") if found.encrypted else ""))
    names = {k: tr(n) for k, n in inspect.KINDS}
    width = max(len(n) for n in names.values())
    for key, (count, size) in found.kinds.items():
        if count:
            print(f"  {names[key]:<{width}}  {count:>7}  {size_text(size):>10}")
    return 0


def build_accessibility_parser(prog: str = "py-pdftools accessibility") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr("Whether a PDF can be read with a screen reader: its "
                                                          "tags, language, title, alternative text, headings and "
                                                          "the rest, rule by rule."))
    p.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    p.add_argument("--html", type=Path, metavar=tr("FILE"), help=tr("also write the report as a web page"))
    p.add_argument("--password", default="", help=tr("the password of the PDF, if it has one"))
    return p


def main_accessibility(argv: list[str] | None = None, prog: str = "py-pdftools accessibility") -> int:
    """The rules, one to a line; the exit status is 1 if one fails (so that a script can stop there)."""
    from ..core import accessibility as a11y

    a = build_accessibility_parser(prog).parse_args(argv)
    try:
        results = a11y.check(a.input, a.password)
    except a11y.AccessibilityError as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 2
    marks = {a11y.PASS: "✓", a11y.FAIL: "✗", a11y.MANUAL: "?", a11y.NONE: "–"}
    for key, group in a11y.GROUPS:
        mine = [r for r in results if r.group == key]
        if mine:
            print(tr(group))
        for r in mine:
            print(f"  {marks[r.state]} {tr(r.title)}" + (f": {r.detail}" if r.detail else ""))
    found = a11y.counts(results)
    print(tr("Passed: {passed} · Failed: {failed} · Check by hand: {manual}", passed=found[a11y.PASS],
             failed=found[a11y.FAIL], manual=found[a11y.MANUAL]))
    if a.html is not None:
        try:
            a.html.write_text(a11y.report_html(results, a.input.name), encoding="utf-8")
        except OSError as e:
            print(f"{prog}: {e}", file=sys.stderr)
            return 2
    return 1 if found[a11y.FAIL] else 0
