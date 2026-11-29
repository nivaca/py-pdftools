"""How the file opens, the rest (pages/view.py): the panel shown (/PageMode), the title in the window bar, the
window fitted, the direction, and the bookmarks open to a level; on the command line too."""

from __future__ import annotations

import pikepdf
import pymupdf
import pytest

from py_pdftools.pages import view
from py_pdftools.pages.labels import LabelError


def book(path):
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page()
    doc.set_toc([[1, "A", 1], [2, "A1", 2], [3, "A1a", 3], [1, "B", 3]])
    doc.save(path)
    return path


def test_written_and_read(tmp_path):
    from py_pdftools.cli import main

    path, out = book(tmp_path / "b.pdf"), tmp_path / "o.pdf"
    assert main(["view", str(path), "--panel", "bookmarks", "--doc-title", "yes", "--direction", "rtl",
                 "--open-bookmarks", "1", "-o", str(out)]) == 0
    with pikepdf.open(out) as pdf:
        v = view.read_view(pdf)
        assert (v.mode, v.title, v.fit_window, v.rtl) == ("UseOutlines", True, False, True)
        assert pdf.Root.ViewerPreferences.Direction == pikepdf.Name.R2L
    toc = pymupdf.open(out).get_toc(simple=False)
    assert [e[3].get("collapse") for e in toc[:2]] == [False, True]  # (A open, A1 closed)
    out2 = tmp_path / "o2.pdf"
    assert main(["view", str(out), "--panel", "default", "--doc-title", "no", "-o", str(out2)]) == 0
    with pikepdf.open(out2) as pdf:
        v = view.read_view(pdf)
        assert (v.mode, v.title, v.rtl) == ("", False, True)  # (the direction not given: kept)


def test_wrong_values(tmp_path):
    with pikepdf.open(book(tmp_path / "b.pdf")) as pdf:
        with pytest.raises(LabelError):
            view.changed(view.read_view(pdf), 3, mode="sidebar")
        with pytest.raises(LabelError):
            view.changed(view.read_view(pdf), 3, direction="up")
