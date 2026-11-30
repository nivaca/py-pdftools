"""A page of contents made of the bookmarks (pages/contents.py; py-pdftools bookmarks contents; the Bookmarks
panel): put first, with the labels (or the numbers, as they are once it is there), each line a link to its place,
a bookmark to it; the labels of the book kept, the contents unlabelled."""

from __future__ import annotations

from pathlib import Path

import pikepdf
import pymupdf
import pytest

from py_pdftools.pages import labels as L


def book(path, labelled: bool):
    doc = pymupdf.open()
    for i in range(10):
        doc.new_page().insert_text((72, 100), f"physical {i + 1}")
    doc.set_toc([[1, "Preface", 1], [1, "One", 3],
                 [2, "Λόγος", 5, {"kind": pymupdf.LINK_GOTO, "page": 4, "to": pymupdf.Point(72, 500)}]])
    doc.save(path)
    if labelled:
        with pikepdf.open(path, allow_overwriting_input=True) as pdf:
            L.write_labels(pdf, [L.Range(1, "r"), L.Range(3, "D")])
            pdf.save(path)
    return path


def labels_of(path) -> list[str]:
    with pikepdf.open(path) as pdf:
        return L.page_labels(L.read_labels(pdf), len(pdf.pages))


def lines_of(path) -> list[str]:
    return [line for line in pymupdf.open(path)[0].get_text().split("\n") if line.strip()]


@pytest.mark.parametrize("labelled", [True, False])
def test_the_command_puts_it_first(tmp_path, labelled):
    from py_pdftools.cli import main

    source, out = book(tmp_path / "book.pdf", labelled), tmp_path / "out.pdf"
    assert main(["bookmarks", "contents", str(source), "-o", str(out), "--title", "Index"]) == 0
    doc = pymupdf.open(out)
    assert doc.page_count == 11 and doc.get_toc()[0] == [1, "Index", 1]
    text = " ".join(lines_of(out))
    assert "Λόγος" in text  # (a font with Greek, not the PDF's Helvetica)
    if labelled:  # (the labels of the book, kept; the contents unlabelled)
        assert labels_of(out)[:5] == ["", "i", "ii", "1", "2"] and " i " in f" {text} "
    else:  # (the numbers as they are once the contents are first: Preface on page 2)
        words = doc[0].get_text("words")
        y = next(w[3] for w in words if w[4] == "Preface")
        assert [w[4] for w in words if abs(w[3] - y) < 1][-1] == "2"
    links = doc[0].get_links()
    assert [link["page"] for link in links] == [1, 3, 5]
    assert abs(links[2]["to"].y - 342) < 1  # (the place of the bookmark on its page)


def test_the_panel_makes_it_as_one_change(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    assert w.open_path(book(tmp_path / "book.pdf", True))
    assert w.contents_page("Contents")
    assert w.count == 11 and w.doc.get_toc()[0][1] == "Contents" and w.page_labels()[:3] == ["", "i", "ii"]
    w.undo()
    assert w.count == 10
    w.maybe_discard = lambda: True
    w.close()


def test_the_temporary_source_is_let_go(tmp_path):
    """(on Windows a file held open can't be removed: the source of the contents is closed once saved)"""
    from py_pdftools.cli import main
    from py_pdftools.pages import arrange

    source = book(tmp_path / "book.pdf", False)
    assert main(["bookmarks", "contents", str(source), "-o", str(tmp_path / "out.pdf")]) == 0
    # (only those of this test: in one process, others may have left theirs, as CI runs them)
    assert not [key for key in arrange._SOURCES if tmp_path in Path(key[0]).parents]
