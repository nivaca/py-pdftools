"""The Search results panel groups the places found under the chapter (bookmark) they are in, with how many,
the first open and the others folded; without bookmarks, a flat list as before."""

from __future__ import annotations

import pymupdf
from PySide6.QtWidgets import QApplication


def test_grouped_by_chapter(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "b.pdf"
    doc = pymupdf.open()
    for n in range(6):
        doc.new_page().insert_text((72, 100), f"rhetoric on page {n + 1}", fontsize=12)
    doc.set_toc([[1, "First", 2], [1, "Second", 4]])
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    try:
        assert w.open_path(path)
        w.results_box.setText("rhetoric")
        assert w.list_results() == 6
        tops = [w.results_list.topLevelItem(i) for i in range(w.results_list.topLevelItemCount())]
        assert [t.text(0) for t in tops] == ["Before the first bookmark (1)", "First (2)", "Second (3)"]
        assert tops[0].isExpanded() and not tops[2].isExpanded()
        w.go_result(tops[1].child(0))
        assert w.page == 1
    finally:
        w.close()
