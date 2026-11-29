"""py-pdftools bookmarks: los marcadores de un PDF como texto, uno por línea (show), y un PDF con los marcadores
que escribe un archivo de texto (set), para escribir en un editor el índice largo de un libro escaneado. El formato
está en core/bookmarkfile.py."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..core.interface import tr


def build_parser(prog: str = "py-pdftools bookmarks") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr(
        "The bookmarks of a PDF as text, one per line (the title, | and the page; two spaces of indent for each "
        "level), to edit in a text editor; and a PDF given the bookmarks such a file writes."))
    sub = p.add_subparsers(dest="command", metavar=tr("COMMAND"), required=True)
    sp = sub.add_parser("show", help=tr("the bookmarks of a PDF as text"))
    sp.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    sp.add_argument("-o", "--output", type=Path, metavar=tr("FILE"), help=tr("write them there, not on the screen"))
    sp.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    sp = sub.add_parser("set", help=tr("give a PDF the bookmarks of a text file, in place of those it has"))
    sp.add_argument("input", type=Path, metavar=tr("FILE"), help=tr("source PDF"))
    sp.add_argument("text", type=Path, metavar=tr("TEXT"), help=tr("the file of bookmarks"))
    sp.add_argument("-o", "--output", required=True, type=Path, metavar=tr("FILE"), help=tr("the PDF made"))
    sp.add_argument("--password", default="", help=tr("the password of the PDFs, if they have one"))
    return p


def _labels(path: Path, password: str, count: int) -> list[str]:
    """The labels of the pages (the engine of py-foliation, not PyMuPDF's, which some versions read wrongly)."""
    import pikepdf

    from ..pages import labels

    with pikepdf.open(path, password=password) as pdf:
        return labels.page_labels(labels.read_labels(pdf), count)


def main(argv: list[str] | None = None, prog: str = "py-pdftools bookmarks") -> int:
    import pymupdf

    from ..core import bookmarkfile

    a = build_parser(prog).parse_args(argv)
    try:
        doc = pymupdf.open(a.input)
        if doc.needs_pass and not doc.authenticate(a.password):
            raise bookmarkfile.BookmarkError(tr("{path}: wrong password", path=a.input))
        names = _labels(a.input, a.password, doc.page_count)
        if a.command == "show":
            text = bookmarkfile.dump(doc.get_toc(simple=False), names, a.input.name)
            if a.output:
                a.output.write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
            return 0
        toc = bookmarkfile.parse(a.text.read_text(encoding="utf-8-sig"), names, doc.page_count,
                                 doc.get_toc(simple=False))
        doc.set_toc(toc)
        doc.save(a.output, garbage=1, deflate=True)
        print(tr("Wrote {path} ({count} bookmarks)", path=a.output, count=len(toc)))
    except (bookmarkfile.BookmarkError, OSError, UnicodeDecodeError, RuntimeError, ValueError) as e:
        print(f"{prog}: {e}", file=sys.stderr)
        return 1
    return 0
