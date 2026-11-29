"""A form filled once for each row of a table (forms/data.py fill_many; py-pdftools form fill-many; the Form panel's
Fill from a table)."""

from __future__ import annotations

import json

import pymupdf

from py_pdftools.forms import data


def form(path):
    doc = pymupdf.open()
    page = doc.new_page()
    for i, name in enumerate(("name", "course")):
        w = pymupdf.Widget()
        w.field_name, w.field_type = name, pymupdf.PDF_WIDGET_TYPE_TEXT
        w.rect = pymupdf.Rect(100, 100 + 40 * i, 300, 120 + 40 * i)
        page.add_widget(w)
    doc.save(path)
    return path


def values(path):
    return {w.field_name: w.field_value for w in pymupdf.open(path)[0].widgets()}


def test_a_pdf_for_each_row_named_by_a_column(tmp_path):
    from py_pdftools.cli import main

    table = tmp_path / "people.csv"
    table.write_text("name,course\nAna Pérez,Latin I\nBen Smith,Greek II\n\nAna Pérez,Latin II\n", encoding="utf-8")
    out = tmp_path / "out"
    assert main(["form", "fill-many", str(form(tmp_path / "f.pdf")), str(table), "--output-dir", str(out),
                 "--name", "name"]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["Ana Pérez (2).pdf", "Ana Pérez.pdf", "Ben Smith.pdf"]  # (the same name twice: numbered)
    assert values(out / "Ben Smith.pdf") == {"name": "Ben Smith", "course": "Greek II"}


def test_all_in_one_file_from_json(tmp_path):
    table = tmp_path / "people.json"
    table.write_text(json.dumps([{"name": "A"}, {"name": "B"}, {"name": "C"}]), encoding="utf-8")
    rows = data.load_rows(table)
    made = data.fill_many(form(tmp_path / "f.pdf"), rows, None, single=tmp_path / "all.pdf")
    doc = pymupdf.open(made[0])
    assert doc.page_count == 3 and not doc.is_form_pdf  # (flattened: the copies don't share their fields)
    assert [doc[n].get_text().strip() for n in range(3)] == ["A", "B", "C"]


def test_numbered_without_a_column(tmp_path):
    rows = [{"name": "x"}] * 12
    made = data.fill_many(form(tmp_path / "f.pdf"), rows, tmp_path)
    assert made[0].name == "f-01.pdf" and made[-1].name == "f-12.pdf"
