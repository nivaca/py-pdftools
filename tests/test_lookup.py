"""Buscar en la web el texto seleccionado (gui/lookup.py): las direcciones hechas con el texto, la lista de
sitios de la configuración (solo direcciones de la web), el submenú del menú de la selección y su página en
Configuración > Documentos."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication, QMenu

from py_pdftools.core import config
from py_pdftools.gui import lookup


def test_addresses():
    assert lookup.address("https://dle.rae.es/{q}", "  acción\n y  ") == "https://dle.rae.es/acci%C3%B3n%20y"
    assert lookup.address("https://example.org/?s=", "a&b") == "https://example.org/?s=a%26b"
    assert lookup.parse(["A | https://a.org/{q}", "no bar", "B | file:///etc/passwd", " | https://x",
                         "C|http://c.org/{q}"]) == [("A", "https://a.org/{q}"), ("C", "http://c.org/{q}")]
    assert [n for n, _ in lookup.sites()][:3] == ["Wikipedia", "Wiktionary", "Logeion"]
    config.set("lookup", ["Mine | https://mine.org/{q}"])
    assert lookup.sites() == [("Mine", "https://mine.org/{q}")]


def test_the_submenu(monkeypatch):
    QApplication.instance() or QApplication([])
    opened = []
    monkeypatch.setattr(lookup, "look_up", lambda template, text: opened.append(lookup.address(template, text)))
    menu = QMenu()
    sub = lookup.add_menu(menu, "fortuna  imperatrix mundi, in a phrase longer than thirty letters")
    assert sub.title() == "Look up “fortuna imperatrix mundi, in …”"
    names = [a.text() for a in sub.actions()]
    assert "Logeion" in names and "Perseus (Latin)" in names
    sub.actions()[names.index("Logeion")].trigger()
    assert opened == ["https://logeion.uchicago.edu/fortuna%20imperatrix%20mundi%2C%20in%20a%20phrase%20longer%20"
                      "than%20thirty%20letters"]
    assert lookup.add_menu(menu, "  ") is None
    config.set("lookup", [])
    assert lookup.add_menu(menu, "word") is None  # (no site: no submenu)


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "d.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "virtus", fontsize=20)
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    assert w.open_path(path)
    yield w
    w.annotations = w.saved = []
    w.close()


def test_in_the_menu_of_the_selection(window, monkeypatch):
    shown = []
    monkeypatch.setattr(window, "show_menu", lambda menu, where: shown.append(menu))
    monkeypatch.setattr(window.canvas, "selected_text", lambda: "virtus")
    window.text_menu(None)
    titles = [a.text() for a in shown[0].actions()]
    assert "Look up “virtus”" in titles


def test_in_the_settings(window):
    from py_pdftools.gui.prefs import SettingsDialog

    d = SettingsDialog(window.prefs, window)
    assert d.lookup.toPlainText().splitlines()[0].startswith("Wikipedia | https://")
    d.apply()
    assert config.read().get("parameters", {}).get("lookup") is None  # (the usual ones: not written)
    d.lookup.setPlainText("Mine | https://mine.org/{q}\n\n")
    d.apply()
    assert config.get("lookup") == ["Mine | https://mine.org/{q}"]
    d.lookup.setPlainText("")
    d.apply()
    assert config.get("lookup") == [] and lookup.sites() == []
    d.deleteLater()
