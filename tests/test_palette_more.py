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


def test_commands_of_every_mode(tmp_path, monkeypatch):
    """Those of the other modes are listed, after this mode's, with their mode; choosing one switches to that mode
    and runs it there. The list of settings is kept in the cache, for the next time."""
    import pymupdf

    from py_pdftools.gui import palette
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(palette, "_SETTINGS", {})
    pdf = tmp_path / "a.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Some text", fontsize=12)
    doc.save(pdf)
    w = MainWindow()
    try:
        w.open_path(pdf)
        w.set_mode("read")
        p = palette.Palette(w)
        assert p.owners and set(p.owners.values()) >= {"annotate", "redact"}
        assert list(tmp_path.glob("cache/py-pdftools/palette-settings-*.json"))
        p.box.setText("highlight")
        hits = [p.list.item(i) for i in range(p.list.count())]
        others = [k for k, item in enumerate(hits) if id(item.data(palette.ACTION)) in p.owners]
        assert others and "Annotate" in hits[others[0]].text()
        # (las de este modo, antes que las de otro)
        assert all(k > j for k in others for j, item in enumerate(hits)
                   if id(item.data(palette.ACTION)) not in p.owners and item.data(palette.ACTION).isEnabled())
        chosen = hits[others[0]].data(palette.ACTION)
        mode = p.owners[id(chosen)]
        p.deleteLater()
        ran = []
        monkeypatch.setattr(palette.Palette, "exec", lambda self: (self.run(next(
            self.list.item(i) for i in range(self.list.count()) if self.list.item(i).data(palette.ACTION) is chosen)),
            ran.append(1), 1)[-1])

        def found_it(self):
            self.box.setText("highlight")

        monkeypatch.setattr(palette.Palette, "place", found_it)
        assert palette.open_palette(w) is chosen and ran and w.mode == mode
    finally:
        w.close()


def test_escape_closes_and_the_palette_is_kept(tmp_path, monkeypatch):
    """Escape closes it (the window's own Escape, Deselect all, doesn't take it); the next opening shows the same
    palette again, emptied."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from py_pdftools.gui import palette
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    w = MainWindow()
    try:
        seen = []

        def escape(self):
            self.box.setText("zoom")
            seen.append(self)
            self.show()
            QTest.keyClick(self.box, Qt.Key.Key_Escape)
            return self.result()

        monkeypatch.setattr(palette.Palette, "exec", escape)
        assert palette.open_palette(w) is None and not seen[0].isVisible()
        assert palette.open_palette(w) is None and seen[1] is seen[0]
        assert seen[0].box.text() == "zoom" and seen[0].list.count()  # (emptied at the opening, then typed)
    finally:
        w.close()


def test_settings_made_after_the_palette_shows(tmp_path, monkeypatch):
    """Without the list of settings kept, the palette opens without them and makes them as soon as it is shown
    (what was typed meanwhile is searched again with them); the words of the commands are shared by the windows."""
    from py_pdftools.gui import palette
    from py_pdftools.gui.window import MainWindow

    app = QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(palette, "_SETTINGS", {})
    assert not palette.settings_ready()
    w = MainWindow()
    seen = {}

    def look(self):
        seen["at first"] = len(self.settings)
        self.box.setText("background")  # (typed before the settings are there)
        app.processEvents()  # (shown: the timer that makes them runs)
        return 0

    monkeypatch.setattr(palette.Palette, "exec", look)
    try:
        palette.open_palette(w)
        app.processEvents()
        p = w._palette
        assert seen["at first"] == 0 and p.settings and not p.settings_later
        assert any(p.list.item(i).text().startswith(palette.tr("Settings")) for i in range(p.list.count()))
        assert palette.settings_ready()  # (kept now, for the next time)
        # una segunda ventana usa las palabras ya hechas, y la lista de ajustes guardada
        before = len(palette._WORDS)
        w2 = MainWindow()
        try:
            p2 = palette.Palette(w2, settings_later=not palette.settings_ready())
            assert p2.settings and len(palette._WORDS) - before < len(p2.found) // 2
            p2.deleteLater()
        finally:
            w2.close()
    finally:
        w.close()


def test_the_last_command_first(tmp_path, monkeypatch):
    """With the box empty, the command chosen last is on the first row, marked, even one not usable now (it said
    why when chosen); typing searches as usual."""
    from py_pdftools.gui import palette
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    w = MainWindow()
    try:
        p = palette.Palette(w)
        usable = next(item.data(palette.ACTION) for item in (p.list.item(i) for i in range(p.list.count()))
                      if item.data(palette.ACTION).isEnabled())
        greyed = next(path for path, act in p.found if not act.isEnabled() and id(act) not in p.owners)
        for path in (greyed, next(path for path, act in p.found if act is usable)):
            palette.remember(w, path)
            p.refresh()
            top = p.list.item(0)
            assert top.text().startswith(path) or path in top.text()
            assert top.text().endswith(palette.tr("chosen last time"))
            assert sum(path in p.list.item(i).text() for i in range(p.list.count())) == 1  # (once only)
        p.box.setText(palette._label(usable).split()[0])
        assert not any(p.list.item(i).text().endswith(palette.tr("chosen last time")) for i in range(p.list.count()))
        p.deleteLater()
    finally:
        w.close()
