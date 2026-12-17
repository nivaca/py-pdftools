"""Buscar un ajuste: en Configuración, una casilla atenúa lo que no coincide y va a la página que sí; en la paleta
de órdenes, cada ajuste es una orden que abre Configuración con él hallado."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    w.ask_recover = lambda when: False
    yield w
    w.close()
    QApplication.processEvents()


def test_the_search_of_settings(window):
    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    tabs = d.pages_tabs
    tabs.setCurrentIndex(tabs.count() - 1)  # (another page shown: the search goes to the right one)
    assert d.find_setting("BACKGROUND") > 0  # (capitals and accents left aside)
    assert tabs.tabText(tabs.currentIndex()).replace("&", "") == "General"
    assert d.background.graphicsEffect() is None and d.author.graphicsEffect() is not None
    grey = [i for i in range(tabs.count()) if tabs.tabBar().tabTextColor(i) != QColor()]
    assert grey and tabs.currentIndex() not in grey
    assert d.find_setting("zzzz nothing") == 0 and len(grey) < tabs.count()
    assert all(tabs.tabBar().tabTextColor(i) != QColor() for i in range(tabs.count()))
    d.find.setText("zzzz")  # (typed in the box, then emptied: everything as it was)
    d.find.setText("")
    assert d.author.graphicsEffect() is None and all(tabs.tabBar().tabTextColor(i) == QColor()
                                                    for i in range(tabs.count()))
    d.deleteLater()


def test_settings_in_the_palette(window, monkeypatch):
    from py_pdftools.gui import palette

    p = palette.Palette(window)
    names = [path for path, _act in p.settings]
    assert "Settings › General › Keep running in the background, to open documents faster" in names
    p.fill("")
    assert all(not p.list.item(i).text().startswith("Settings › General ›") for i in range(p.list.count()))
    p.fill("keep running background")
    texts = [p.list.item(i).text() for i in range(p.list.count())]
    assert any("Keep running in the background" in t for t in texts)
    opened = []
    monkeypatch.setattr(window, "settings_dialog", lambda tab="", find="": opened.append((tab, find)))
    act = next(a for path, a in p.settings if "Keep running" in path)
    act.trigger()
    QApplication.processEvents()
    assert opened == [("General", "Keep running in the background, to open documents faster")]
    p.deleteLater()


def test_what_differs_from_the_defaults(window):
    """Settings sets in bold the label of each setting not as at first, and Show only what I changed dims the
    others; ticking it is no change to apply."""
    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    d.show()
    QApplication.processEvents()  # (the first marks, once shown)
    assert d.author not in d.changed_settings()
    d.author.setText("Ana")
    d.recent.setValue(3)
    changed = d.changed_settings()
    assert d.author in changed and d.recent in changed
    d.mark_changed()
    label = d.author.parentWidget().layout().labelForField(d.author)
    assert label.font().bold()
    d.apply_button.setEnabled(False)
    d.only_changed.setChecked(True)
    assert not d.apply_button.isEnabled()  # (a way of looking, not a change)
    assert d.author.graphicsEffect() is None and d.lookup.graphicsEffect() is not None
    d.author.setText("")
    d.mark_changed()
    assert not label.font().bold()
    d.reject()
