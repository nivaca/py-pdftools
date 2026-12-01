"""Las teclas de todas las órdenes de los menús, en Configuración > Atajos (gui/commandkeys.py): una tecla nueva se
guarda y se pone en efecto; una tecla de otra orden se marca en rojo y no se acepta; el buscador filtra las filas;
Restablecer esta página devuelve las de siempre."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QMessageBox

from py_pdftools.core import config


def test_every_command_takes_a_key(tmp_path, monkeypatch):
    from py_pdftools.gui import commandkeys
    from py_pdftools.gui.prefs import SettingsDialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    try:
        names = [name for name, _t, _a in commandkeys.commands(w)]
        assert "a_combine" in names and "a_fit_width" in names and "a_comment" not in names  # (a tool's: apart)
        dialog = SettingsDialog(w.prefs, w)
        dialog.on_apply = w._settings_applied
        titles = [dialog.keys.item(r, 0).text() for r in range(dialog.keys.rowCount())]
        assert any(t.endswith("Combine files…") and " › " in t for t in titles)  # (with its path in the menus)
        # Una tecla para Combinar, guardada y en efecto
        dialog.command_edits["a_combine"].setKeySequence(QKeySequence("Ctrl+Alt+K"))
        dialog.author.textEdited.emit("")  # (Apply on)
        assert dialog.apply()
        assert config.get("command_keys") == {"a_combine": "Ctrl+Alt+K"}
        assert w.a_combine.shortcut().toString() == "Ctrl+Alt+K"
        # La tecla de Ajustar al ancho dada a otra orden: en rojo, y no se acepta
        warned = []
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warned.append(a))
        dialog.command_edits["a_combine"].setKeySequence(QKeySequence("Ctrl+9"))
        row = len(dialog.key_edits) + list(dialog.command_edits).index("a_combine")
        assert "Ctrl+9" in dialog.keys.item(row, 0).toolTip()
        assert not dialog.apply() and warned
        # El buscador: solo las filas que lo tienen
        dialog.find_key.setText("ctrl+9")
        shown = [r for r in range(dialog.keys.rowCount()) if not dialog.keys.isRowHidden(r)]
        assert len(shown) == 2
        # Restablecer la página: la de siempre (ninguna para Combinar)
        dialog.reset_page(dialog.pages_tabs.indexOf(dialog.keys.parent()), ask=False)
        assert dialog.command_edits["a_combine"].keySequence().isEmpty()
        assert dialog.apply()
        assert config.get("command_keys") is None and w.a_combine.shortcut().isEmpty()
        dialog.deleteLater()
    finally:
        w.close()


def test_the_keys_of_another_reader(tmp_path, monkeypatch):
    """Settings > Shortcuts > Keys like those of: Okular's keys for the commands that do the same here (Go to page
    with Ctrl+G, Highlight with Alt+1...); a key the profile gives to one of its commands is taken from another
    (Group had Ctrl+G); the modes keep their keys; the usual keys come back with the profile py-pdftools."""
    from py_pdftools.gui import keyprofiles
    from py_pdftools.gui.prefs import SettingsDialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    try:
        assert {"usual", "okular", "skim", "evince", "sumatra"} <= set(keyprofiles.PROFILES)
        dialog = SettingsDialog(w.prefs, w)
        dialog.on_apply = w._settings_applied
        dialog.key_profile.setCurrentIndex(dialog.key_profile.findData("okular"))
        dialog._profile_chosen()
        assert dialog.command_edits["a_goto_page"].keySequence().toString() == "Ctrl+G"
        assert dialog.key_edits["highlight"].keySequence().toString() == "Alt+1"
        assert dialog.key_edits["group"].keySequence().isEmpty()  # (Ctrl+G went to Go to page)
        assert dialog.command_edits["a_fit_width"].keySequence().toString() == "Ctrl+9"  # (not in Okular's: kept)
        assert not dialog.conflicts()
        dialog.author.textEdited.emit("")  # (Apply on)
        assert dialog.apply()
        assert w.a_goto_page.shortcut().toString() == "Ctrl+G" and config.get("key_profile") == "okular"
        assert w.mode_actions["read"].shortcut().toString() == "Ctrl+1"  # (the modes untouched)
        # Cada juego, sin dos órdenes con una misma tecla
        for code in keyprofiles.PROFILES:
            dialog.key_profile.setCurrentIndex(dialog.key_profile.findData(code))
            dialog._profile_chosen()
            assert not dialog.conflicts(), code
        dialog._usual_keys()
        assert dialog.key_profile.currentData() == "usual"
        assert dialog.command_edits["a_goto_page"].keySequence().toString() == "Ctrl+Alt+P"
        assert dialog.key_edits["group"].keySequence().toString() == "Ctrl+G"
        assert dialog.apply()
        assert config.get("command_keys") is None and config.get("key_profile") == "usual"
        dialog.deleteLater()
    finally:
        w.close()
