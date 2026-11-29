"""The bookmarks as a text file (core/bookmarkfile.py, py-pdftools bookmarks, and the Bookmarks panel's menu):
written with the labels of the pages, read back with labels or @N, places and styles kept, mistakes said by
their line."""

from __future__ import annotations

import pymupdf
import pytest

from py_pdftools.core import bookmarkfile as bf

LABELS = ["i", "ii", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]


def outline_doc() -> pymupdf.Document:
    doc = pymupdf.open()
    for _ in LABELS:
        doc.new_page()
    doc.set_toc([[1, "Preface", 1, {"kind": 1, "page": 0, "to": pymupdf.Point(0, 300), "bold": True}],
                 [1, "Part one", 3], [2, "Chapter | 1", 4], [3, "A section", 6]])
    return doc


def test_written_with_the_labels_and_read_back():
    doc = outline_doc()
    text = bf.dump(doc.get_toc(simple=False), LABELS, "book.pdf")
    body = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert body[0] == "Preface | i" and body[2].startswith("  Chapter / 1 | 2")  # (| in a title: /)
    assert body[3].startswith("    A section | 4")
    edited = text + "  Chapter 2 | 8 [-]\nAppendix | @12\n"
    toc = bf.parse(edited, LABELS, doc.page_count, doc.get_toc(simple=False))
    doc.set_toc(toc)
    got = doc.get_toc(simple=False)
    assert [(e[0], e[1], e[2]) for e in got] == [
        (1, "Preface", 1), (1, "Part one", 3), (2, "Chapter / 1", 4), (3, "A section", 6),
        (2, "Chapter 2", 10), (1, "Appendix", 12)]  # (label 8 is the 10th page)
    assert got[0][3]["bold"] and abs(got[0][3]["to"].y - 300) < 0.01  # (kept: the same title and page)
    assert got[1][3].get("collapse") is not None  # (closed or open: said for those with bookmarks under them)


def test_a_corrected_title_keeps_its_place():
    doc = outline_doc()
    text = bf.dump(doc.get_toc(simple=False), LABELS).replace("Preface", "Foreword")
    doc.set_toc(bf.parse(text, LABELS, doc.page_count, doc.get_toc(simple=False)))
    first = doc.get_toc(simple=False)[0]
    assert first[1] == "Foreword" and first[3]["bold"] and abs(first[3]["to"].y - 300) < 0.01


def test_without_labels_numbers_are_pages():
    assert bf.parse("A | 3\nB | @4", [""] * 5, 5)[1][2] == 4
    assert bf.parse("A | 3", [""] * 5, 5)[0][2] == 3


@pytest.mark.parametrize("text, said", [
    ("A title without a page", "page is missing"),
    ("  Too deep | 1", "more than one level"),
    ("X | 99", "no page 99"),
    ("X | xx", "label xx"),
    (" | 3", "title is missing"),
])
def test_a_mistake_is_said_with_its_line(text, said):
    with pytest.raises(bf.BookmarkError, match=said):
        bf.parse("# a comment\n\n" + text, LABELS, 12)


def test_the_command_line(tmp_path, capsys):
    from py_pdftools.cli import main

    source = tmp_path / "in.pdf"
    outline_doc().save(source)
    assert main(["bookmarks", "show", str(source)]) == 0
    shown = capsys.readouterr().out
    assert "Preface | 1" in shown  # (this file has no labels: its pages are numbered as they come)
    text = tmp_path / "b.txt"
    text.write_text(shown.replace("Part one", "Part I"), encoding="utf-8")
    out = tmp_path / "out.pdf"
    assert main(["bookmarks", "set", str(source), str(text), "-o", str(out)]) == 0
    assert pymupdf.open(out).get_toc()[1][1] == "Part I"
    text.write_text("Wrong\n", encoding="utf-8")
    assert main(["bookmarks", "set", str(source), str(text), "-o", str(out)]) == 1
    assert "Line 1" in capsys.readouterr().err


def test_the_panel_writes_and_reads_them(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    source = tmp_path / "book.pdf"
    outline_doc().save(source)
    w = MainWindow()
    assert w.open_path(source)
    text = tmp_path / "b.txt"
    assert w.save_bookmarks_text(str(text))
    text.write_text(text.read_text(encoding="utf-8") + "Index | @12\n", encoding="utf-8")
    assert w.bookmarks_from_text(str(text))
    assert w.doc.get_toc()[-1][1:] == ["Index", 12]
    w.undo()  # (a change of the document, undone like the others)
    assert len(w.doc.get_toc()) == 4
    w.maybe_discard = lambda: True
    w.close()


def test_the_branches_left_open_come_back(tmp_path, monkeypatch):
    """The branches of the bookmarks left open are open again when the document is opened again (and after a
    change of it)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    source = tmp_path / "book.pdf"
    outline_doc().save(source)

    def part(w):
        tree = w.outline_tree
        return next(tree.topLevelItem(i) for i in range(tree.topLevelItemCount())
                    if tree.topLevelItem(i).text(0) == "Part one")  # (Part one > Chapter | 1 > A section)

    def opened(w):
        return part(w).isExpanded(), part(w).child(0).isExpanded()

    w = MainWindow()
    assert w.open_path(source)
    w.outline_refresh()
    part(w).setExpanded(True)
    assert opened(w) == (True, False)
    w.add_bookmark("New")  # (a change of the document: the tree made again, as it was)
    assert opened(w) == (True, False)
    w.maybe_discard = lambda: True
    w.close()
    w = MainWindow()
    assert w.open_path(source)
    w.outline_refresh()
    assert opened(w) == (True, False)
    w.close()
