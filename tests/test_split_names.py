"""The names of the parts of a split from a pattern (pages/split.py from_pattern; py-pdftools pages --split-names;
the field Names of the split dialog)."""

from __future__ import annotations

import pikepdf
import pymupdf
import pytest

from py_pdftools.pages import split
from py_pdftools.pages.labels import LabelError, Range, write_labels


def test_patterns():
    parts = [(1, 3, ""), (4, 9, "Chapter two")]
    labels = ["i", "ii", "iii", "1", "2", "3", "4", "5", "6"]
    names = split.file_names("Smith", parts, "{name}-ch{n}-p{label}-{first}-{last}", labels)
    assert names == ["Smith-ch1-pi-1-3.pdf", "Smith-ch2-p1-4-9.pdf"]
    assert split.file_names("S", parts, "{bookmark}") == ["1.pdf", "Chapter two.pdf"]
    assert split.file_names("S", [(1, 1, ""), (2, 2, "")], "same") == ["same.pdf", "same-2.pdf"]  # (never twice)
    with pytest.raises(LabelError, match="pattern"):
        split.file_names("S", parts, "{nonsense}")


def test_the_command_line(tmp_path):
    from py_pdftools.cli import main

    path = tmp_path / "book.pdf"
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.save(path)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        write_labels(pdf, [Range(1, "r"), Range(3, "D")])
        pdf.save(path)
    out = tmp_path / "parts"
    out.mkdir()
    assert main(["pages", str(path), "--split-every", "2", "--split-names", "{name}-{n}-p{label}",
                 "--output-dir", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["book-1-pi.pdf", "book-2-p1.pdf"]
