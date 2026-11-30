"""The command palette finds commands by other words (merge, compress, unlock) and by their English name in
another language; the commands run last come first; those not available now are shown grey, with why."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication


def test_the_palette_finds_more(tmp_path, monkeypatch):
    from py_pdftools.core import interface
    from py_pdftools.gui import palette
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    try:
        p = palette.Palette(w)
        p.box.setText("merge")
        assert p.list.count() and p.list.item(0).data(palette.ACTION) is w.a_combine
        p.box.setText("compress")
        assert any(p.list.item(i).data(palette.ACTION) is w.a_smaller for i in range(p.list.count()))
        p.box.setText("unlock")
        assert any(p.list.item(i).data(palette.ACTION) is w.a_protect for i in range(p.list.count()))
        # (no document: Fit width can't be used now; it is listed, grey, and only says why)
        p.box.setText("fit width")
        item = next(p.list.item(i) for i in range(p.list.count())
                    if p.list.item(i).data(palette.ACTION) is w.a_fit_width)
        assert not w.a_fit_width.isEnabled() and "open a document" in item.toolTip()
        p.run(item)
        assert p.chosen is None and "open a document" in w.statusBar().currentMessage()
        # (the last run comes first, with nothing typed, among those usable now)
        path = next(q for q, a in p.found if a is w.a_combine)
        palette.remember(w, path)
        if w.a_combine.isEnabled():
            assert palette.matching(p.found, "", recent=palette.recent_commands(w))[0][0] == path
        p.deleteLater()
    finally:
        w.close()


def test_english_names_in_spanish(tmp_path, monkeypatch):
    from py_pdftools.core import interface
    from py_pdftools.gui import palette

    before = interface.code()
    try:
        interface.use("es")
        words = palette._english()
        assert words.get(palette._plain("Combinar archivos…")) is not None
    finally:
        interface.use(before)
