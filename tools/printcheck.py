#!/usr/bin/env python3
"""Comprueba que py-pdftools deja entero un PDF para imprenta (véase core/printcheck.py).

    uv run python tools/printcheck.py ANTES.pdf DESPUÉS.pdf
    uv run python tools/printcheck.py --corpus CARPETA [--report INFORME.txt] [--max-pages N]

Con dos archivos, dice todo lo que difiere entre ellos. Con --corpus, copia cada PDF de CARPETA (y sus
subcarpetas) a una carpeta temporal y hace en la copia, con una ventana del programa sin pantalla, lo que no
debería tocar su contenido: abrirlo y cerrarlo, anotarlo (aparte y dentro del PDF), girar, mover, borrar,
duplicar e insertar páginas, invertir su orden, añadir un marcador; guarda, y compara el resultado con el
original. Los originales no se tocan nunca, ni salen del computador. La configuración de la ventana es
propia, en otra carpeta temporal: no toca la del programa instalado.

El código de salida es 1 si algo falló."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


@dataclass(frozen=True)
class Action:
    """What is done to a copy, and what must hold then. EXPECT: "identical" (byte for byte), "prefix" (the
    original bytes at the start: an incremental save), or "pages" (PAGES(n) compared with IGNORE left out).
    APART: with the file's annotations kept in a separate file (as a file for print); else as an ordinary
    file. MINIMUM: the pages it needs."""

    name: str
    run: Callable
    expect: str
    pages: Callable[[int], list[tuple[int, int]]] | None = None
    ignore: tuple[str, ...] = ()
    apart: bool = False
    minimum: int = 1
    extra: tuple[str, ...] = field(default=())


def _same(n: int) -> list[tuple[int, int]]:
    return [(k, k) for k in range(1, n + 1)]


def _highlight(window) -> bool:
    """A highlight on the first page, saved."""
    window.set_mode("annotate")
    window.add(window.new_annotation("highlight", 0, (70, 85, 200, 105), quads=((70, 85, 200, 105),)))
    return window.save()


def _arranged(op) -> Callable:
    """Make the page operation OP (pages/arrange.py), as the menus do, and save."""
    def run(window) -> bool:
        return window.arrange_pages(op, ask=False) and window.save()
    return run


def _bookmark(window) -> bool:
    """A bookmark of the first page, written into the document, and saved."""
    window.show_page(0)
    window.add_bookmark("Printcheck")
    return window.save()


def actions() -> list[Action]:
    """Everything done to each copy."""
    from py_pdftools.pages import arrange

    # (lo que cambia una operación de páginas: el giro o el número de páginas, y nada más)
    paged = ("rotate", "pages")
    out = [
        Action("open and close", lambda w: True, "identical"),
        Action("annotate, apart", _highlight, "identical", apart=True),
        Action("annotate, in the PDF", _highlight, "prefix", _same, ("annotations",)),
    ]
    for apart in (False, True):
        how = ", apart" if apart else ""
        out += [
            Action("turn page 2" + how, _arranged(arrange.Rotate(pages=(2,), angle=90)), "pages", _same,
                   paged, apart, 2),
            Action("move the last page first" + how, None, "pages",
                   lambda n: [(n, 1)] + [(k, k + 1) for k in range(1, n)], paged, apart, 2),
            Action("delete page 2" + how, _arranged(arrange.Delete(pages=(2,))), "pages",
                   lambda n: [(1, 1)] + [(k, k - 1) for k in range(3, n + 1)], paged, apart, 2),
            Action("duplicate page 1" + how, _arranged(arrange.Duplicate(pages=(1,))), "pages",
                   lambda n: [(1, 1), (1, 2)] + [(k, k + 1) for k in range(2, n + 1)], paged, apart, 1),
            Action("reverse the pages" + how, _arranged(arrange.Reverse()), "pages",
                   lambda n: [(k, n + 1 - k) for k in range(1, n + 1)], paged, apart, 2),
            Action("insert a blank page at the end" + how, None, "pages", _same, paged, apart, 1),
            Action("add a bookmark" + how, _bookmark, "pages", _same, paged, apart, 1),
        ]
    # (las que dependen del número de páginas se hacen al correr)
    return out


def _run_of(action: Action, n: int) -> Callable:
    from py_pdftools.pages import arrange

    if action.name.startswith("move the last page first"):
        return _arranged(arrange.Move(pages=(n,), before=1))
    if action.name.startswith("insert a blank page"):
        return _arranged(arrange.InsertBlank(before=n + 1))
    return action.run


def isolate(folder: Path) -> None:
    """A configuration of its own for the window, in FOLDER, and no screen (before Qt is imported)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    for name, sub in (("XDG_CONFIG_HOME", "xdg"), ("PY_PDFTOOLS_CONFIG", "config"),
                      ("PY_PDFTOOLS_SOCKET", "socket"), ("HOME", "home")):
        os.environ[name] = str(folder / sub)
    (folder / "home").mkdir(parents=True, exist_ok=True)


def make_window():
    """A window of the program, with nothing that would wait for an answer."""
    from PySide6.QtWidgets import QApplication

    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.maybe_discard = lambda: True
    w.ask_pdf_part = lambda: "copy"  # (with the annotations apart: the PDF as it is)
    w.ask_press = lambda what: False  # (nothing here should change the content of the pages)
    w.resize(1000, 800)
    w.show()
    return w


def check(window, action: Action, original: Path, work: Path, dpi: int, max_pages: int,
          separations: bool) -> list[str]:
    """Do ACTION to WORK (a copy of ORIGINAL) in WINDOW, and say what went wrong (nothing: it held)."""
    from py_pdftools.core import printcheck

    n = printcheck.page_count(original)
    if n < action.minimum:
        return []
    stamp = work.stat().st_mtime_ns
    if not window.open_path(work):
        return ["the copy could not be opened"]
    if action.apart:
        window._press_apart()
    else:
        window.press_off()
    try:
        done = _run_of(action, n)(window)
    finally:
        # (se cierra el documento: lo que quede a medias no se guarda)
        window.annotations = window.saved = []
        window.drop_work()
        window.close_document()
    if not done:
        return ["it was not done: " + (window.statusBar().currentMessage() or "no message")]
    problems = []
    if action.expect == "identical":
        if not printcheck.identical(original, work):
            problems.append("the PDF changed")
        if action.name == "open and close" and work.stat().st_mtime_ns != stamp:
            problems.append("its modification time changed")
        return problems
    if action.expect == "prefix" and not printcheck.kept_as_prefix(original, work):
        problems.append("the original bytes are no longer the start of the file (not an incremental save)")
    pages = (action.pages or _same)(n)
    # (solo las primeras MAX_PAGES de antes, para un libro entero)
    pages = [(i, j) for i, j in pages if i <= max_pages] or pages[:1]
    for d in printcheck.compare(original, work, pages, ignore=action.ignore, dpi=dpi, separations=separations):
        problems.append(str(d))
    return problems


def corpus(folder: Path, report: Path | None, dpi: int, max_pages: int, only: list[str], limit: int) -> int:
    """Every action on a copy of every PDF of FOLDER; the report printed (and written to REPORT)."""
    tmp = Path(tempfile.mkdtemp(prefix="printcheck-"))
    isolate(tmp / "settings")
    import pymupdf

    from py_pdftools.core import printcheck

    files = sorted(p for p in folder.rglob("*") if p.suffix.lower() == ".pdf" and p.is_file())[: limit or None]
    chosen = [a for a in actions() if not only or any(o in a.name for o in only)]
    separations = printcheck.separations_available()
    lines = [f"py-pdftools printcheck: {len(files)} files, {len(chosen)} actions, {dpi} dpi, "
             f"first {max_pages} pages, separations {'with Ghostscript' if separations else 'not checked'}", ""]
    print(lines[0], flush=True)
    window = make_window()
    failed = skipped = held = 0
    start = time.monotonic()
    try:
        for number, original in enumerate(files, 1):
            try:
                with pymupdf.open(original) as doc:
                    if doc.needs_pass or not doc.is_pdf:
                        skipped += 1
                        lines.append(f"{original}: skipped (a password)")
                        continue
            except Exception as e:  # (no es un PDF que se pueda abrir)
                skipped += 1
                lines.append(f"{original}: skipped ({e})")
                continue
            mine = []
            for action in chosen:
                place = tmp / "work" / f"{number}"
                shutil.rmtree(place, ignore_errors=True)
                place.mkdir(parents=True)
                work = place / original.name
                shutil.copy2(original, work)
                try:
                    problems = check(window, action, original, work, dpi, max_pages, separations)
                except Exception:
                    problems = ["error: " + traceback.format_exc(limit=3).strip().replace("\n", " | ")]
                if problems:
                    mine.append(f"  {action.name}:")
                    mine += [f"    {p}" for p in problems]
            if mine:
                failed += 1
                lines.append(f"{original}: FAILED")
                lines += mine
            else:
                held += 1
                lines.append(f"{original}: ok")
            print(f"[{number}/{len(files)}] {lines[-1] if not mine else str(original) + ': FAILED'}", flush=True)
            for line in mine:
                print(line, flush=True)
    finally:
        window.close()
        shutil.rmtree(tmp, ignore_errors=True)
    lines += ["", f"{held} held, {failed} failed, {skipped} skipped, in {time.monotonic() - start:.0f} s"]
    print(lines[-1])
    if report:
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Report: {report}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that py-pdftools leaves a PDF for print whole.")
    parser.add_argument("files", nargs="*", type=Path, help="BEFORE.pdf AFTER.pdf: what differs between them")
    parser.add_argument("--corpus", type=Path, help="check every safe action on copies of the PDFs of a folder")
    parser.add_argument("--report", type=Path, help="write the report of --corpus to this file too")
    parser.add_argument("--dpi", type=int, default=72, help="resolution of the drawings compared (72)")
    parser.add_argument("--max-pages", type=int, default=10, help="pages of each file compared (10)")
    parser.add_argument("--only", action="append", default=[], help="only the actions whose name has this")
    parser.add_argument("--limit", type=int, default=0, help="only the first N files of --corpus")
    parser.add_argument("--ignore", default="", help="aspects not reported, separated by commas")
    parser.add_argument("--no-render", action="store_true", help="don't compare the drawings")
    parser.add_argument("--no-separations", action="store_true", help="don't compare the separations")
    parser.add_argument("--password", default="", help="the password of BEFORE and AFTER")
    args = parser.parse_args(argv)
    if args.corpus:
        if not args.corpus.is_dir():
            parser.error(f"no such folder: {args.corpus}")
        return corpus(args.corpus, args.report, args.dpi, args.max_pages, args.only, args.limit)
    if len(args.files) != 2:
        parser.error("give two files, or --corpus FOLDER")
    # (los dos archivos, antes de compararlos: uno que falta o que no es un PDF, dicho en una línea)
    import pikepdf

    for f in args.files:
        if not f.is_file():
            parser.error(f"no such file: {f}")
        try:
            pikepdf.open(f, password=args.password).close()
        except pikepdf.PasswordError:
            parser.error(f"{f} needs a password (--password)")
        except pikepdf.PdfError as e:
            parser.error(f"{f} is not a PDF that can be read: {e}")
    from py_pdftools.core import printcheck

    found = printcheck.compare(args.files[0], args.files[1], ignore=[i for i in args.ignore.split(",") if i],
                               dpi=args.dpi, render=not args.no_render,
                               separations=False if args.no_separations else None, password=args.password)
    same = printcheck.identical(*args.files)
    print("identical, byte for byte" if same else
          "the original bytes are kept at the start" if printcheck.kept_as_prefix(*args.files) else
          "rewritten")
    for d in found:
        print(d)
    print(f"{len(found)} differences")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
