"""The words looked up, kept with their sentence (core/lookups.py, gui/lookups_dialog.py)."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication

from py_pdftools.core import lookups


def test_kept_once_and_exported(tmp_path):
    lookups.add("cano", "Arma virumque cano.", "/a/b.pdf", 2)
    lookups.add("primus", "Troiae qui primus ab oris.", "/a/b.pdf", 3)
    lookups.add("cano", "Arma virumque cano.", "/a/b.pdf", 2)  # (again: moved to the end, not twice)
    assert [e["word"] for e in lookups.entries()] == ["primus", "cano"]
    assert lookups.to_csv(lookups.entries()).splitlines()[0] == "word,sentence,document,page,date"
    assert lookups.to_cards(lookups.entries()).splitlines()[1] == "cano\tArma virumque cano. (/a/b.pdf, p. 2)"
    assert lookups.sentence_around("Arma virumque cano. Troiae qui primus ab oris.", "primus") == \
        "Troiae qui primus ab oris."


def test_from_the_window(tmp_path, monkeypatch):
    from py_pdftools.gui import lookups_dialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "t.pdf"
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page().insert_text((72, 100), "Arma virumque cano. Troiae qui primus ab oris", fontsize=14)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        words = w.canvas.word_texts(1)
        i = [k for k, x in enumerate(words) if x[4] == "primus"][0]
        w.canvas.set_text_selection({"anchor": (1, i), "head": (1, i)})
        w.keep_looked_up(w.canvas.selected_text())
        e = lookups.entries()[-1]
        assert (e["word"], e["sentence"], e["page"]) == ("primus", "Troiae qui primus ab oris", 2)
        dialog = lookups_dialog.LookedUp(lambda p, n: w.canvas.go_to(n - 1), w)
        assert dialog.table.rowCount() == 1
        dialog._go(0)
        assert w.canvas.page == 1
        assert dialog.export("cards", str(tmp_path / "cards.txt"))
        assert (tmp_path / "cards.txt").read_text(encoding="utf-8").startswith("primus\t")
        dialog.table.selectRow(0)
        assert dialog.remove_chosen() == 1 and lookups.entries() == []
        dialog.deleteLater()
    finally:
        w.close()
