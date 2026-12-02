"""Las tablas de las páginas (pages/tables.py): halladas con y sin reglas, el texto de cada celda con sus
espacios, copiadas como TSV y HTML desde la herramienta Imagen de una zona, y exportadas como Markdown, CSV y
desde la línea de comandos."""

from __future__ import annotations

import csv

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.pages import tables as T

ROWS = [("Name", "Year", "Place"), ("Vergil", "70 BC", "Mantua"), ("Horace", "65 BC", "Venusia"),
        ("Ovid", "43 BC", "Sulmo")]


def draw(page, ruled: bool, x0=72, y0=100, cw=120, rh=20):
    for r, row in enumerate(ROWS):
        for c, cell in enumerate(row):
            page.insert_text((x0 + c * cw + 4, y0 + r * rh + 14), cell, fontsize=10)
    if ruled:
        for r in range(len(ROWS) + 1):
            page.draw_line((x0, y0 + r * rh), (x0 + 3 * cw, y0 + r * rh))
        for c in range(4):
            page.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + len(ROWS) * rh))


@pytest.fixture
def doc(tmp_path):
    d = pymupdf.open()
    draw(d.new_page(), ruled=True)
    p = d.new_page()
    p.insert_text((72, 60), "A page without tables, only this line.", fontsize=10)
    draw(d.new_page(), ruled=False)
    d.save(tmp_path / "t.pdf")
    return tmp_path / "t.pdf"


def test_found(doc):
    d = pymupdf.open(doc)
    found = T.find(d[0])
    assert found == [[list(r) for r in ROWS]]  # (with its spaces: "70 BC")
    assert T.find(d[1]) == []
    # Sin reglas: también, por cómo se alinea el texto (en toda la página y en una zona)
    assert T.find(d[2]) == [[list(r) for r in ROWS]]
    assert T.find(d[2], (60, 90, 450, 190)) == [[list(r) for r in ROWS]]


def test_formats():
    table = [["a", "b|c"], ["1", "x\ty"]]
    assert T.to_tsv(table) == "a\tb|c\n1\tx y\n"
    assert T.to_markdown(table) == "| a | b\\|c |\n|---|---|\n| 1 | x\ty |\n"
    assert "<th>a</th>" in T.to_html(table) and "<td>1</td>" in T.to_html(table)
    assert list(csv.reader(T.to_csv(table).splitlines())) == table


def test_export(doc, tmp_path):
    assert T.export(doc, tmp_path / "all.md") == 2  # (pages 1 and 3)
    text = (tmp_path / "all.md").read_text(encoding="utf-8")
    assert text.startswith("Page 1, table 1") and "| Vergil | 70 BC | Mantua |" in text
    assert T.export(doc, tmp_path / "csv") == 2
    assert list(csv.reader((tmp_path / "csv" / "t-p1-1.csv").open(encoding="utf-8")))[1] == ["Vergil", "70 BC",
                                                                                             "Mantua"]
    from py_pdftools.cli import main

    assert main(["export", "tables", str(doc), "-o", str(tmp_path / "cli.md")]) == 0
    assert "Ovid" in (tmp_path / "cli.md").read_text(encoding="utf-8")


def test_in_the_window(doc, tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(doc)
        assert w.copy_table(0, (60, 90, 450, 190))
        data = QApplication.clipboard().mimeData()
        assert data.text().splitlines()[1] == "Vergil\t70 BC\tMantua" and "<table>" in data.html()
        assert not w.copy_table(1, (60, 40, 450, 80))
        w.ask_tables_target = lambda: tmp_path / "w.md"
        assert w.export_tables_dialog() == tmp_path / "w.md"
        assert w.a_export_tables in w.m_export.actions()
    finally:
        w.annotations = w.saved = []
        w.close()
