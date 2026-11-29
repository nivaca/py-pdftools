"""Volver a lo de fábrica (gui/prefs.py): el botón Restablecer esta página, que pregunta y deja las demás páginas
como estaban, y Configuración > Restablecer todo, que avisa y pone en efecto los ajustes de fábrica, salvo el
idioma."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from py_pdftools.core import config


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    yield w
    w.close()


def page_of(d, widget) -> int:
    return next(i for i in range(d.pages_tabs.count()) if d.pages_tabs.widget(i).isAncestorOf(widget))


def test_one_page(window, monkeypatch):
    from py_pdftools.gui.prefs import SettingsDialog

    config.set_many({"overlap": 33, "warn_many": False, "pen_steady": "more"})
    d = SettingsDialog(window.prefs, window)
    assert d.overlap.value() == 33 and not d.warn_many.isChecked()
    # Sin confirmar, nada cambia
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.No))
    d.pages_tabs.setCurrentIndex(page_of(d, d.overlap))
    d._reset_shown_page()
    assert d.overlap.value() == 33
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    d._reset_shown_page()
    assert d.overlap.value() == 10  # (the page Documents, as at first)
    assert not d.warn_many.isChecked()  # (the page General, untouched)
    assert config.get("overlap") == 33  # (only with OK or Apply)
    d.apply()
    assert config.get("overlap") == 10
    assert d.reset_page(page_of(d, d.pen_steady), ask=False) and d.pen_steady.currentData() == "off"
    d.deleteLater()


def test_everything(window, monkeypatch):
    config.set_many({"overlap": 33, "warn_many": False, "pen_steady": "more", "selection_bar": False,
                     "interface": "es"})
    window.ask_reset_all = lambda: False
    assert not window.reset_all_settings() and config.get("overlap") == 33
    window.ask_reset_all = lambda: True
    assert window.reset_all_settings()
    assert (config.get("overlap"), config.get("warn_many"), config.get("pen_steady"),
            config.get("selection_bar")) == (10, True, "off", True)
    assert config.get("interface") == "es"  # (the language stays)
    assert window.a_reset_defaults.text() == "Reset to defaults…"
    assert window.a_reset_settings.text() == "Reset all settings…"  # (Help: the full reset, as before)
