"""El menú del icono de la bandeja: ventana nueva, Abrir, los documentos recientes (cinco al principio, cuantos
diga Configuración > General), Configuración, el manual, Novedades, Acerca de y Salir."""

import json

import pymupdf
from PySide6.QtWidgets import QApplication, QMenu

from py_pdftools.core import config
from py_pdftools.gui import instance
from py_pdftools.gui.state import State


def pdfs(folder, count):
    paths = []
    for i in range(count):
        doc = pymupdf.open()
        doc.new_page()
        path = folder / f"doc&{i}.pdf"
        doc.save(path)
        paths.append(path)
    return paths


def filled(opened=None):
    QApplication.instance() or QApplication([])
    tray = instance.Instance((opened if opened is not None else []).append, lambda: None)
    menu = QMenu()
    tray._fill_menu(menu)
    # (the separators without a title left out: a section's title is a separator with text)
    return tray, menu, [a for a in menu.actions() if not a.isSeparator() or a.text()]


def test_the_menu_and_five_recent_documents(tmp_path):
    paths = pdfs(tmp_path, 7)
    # (the newest first, as File > Open recent keeps them; one of them gone)
    gone = tmp_path / "gone.pdf"
    State("window").setValue("recent", json.dumps([str(gone)] + [str(p) for p in paths]))
    opened = []
    tray, menu, acts = filled(opened)
    texts = [a.text() for a in acts]
    assert texts[:2] == ["New window", "Open…"]
    assert texts[-5:] == ["Settings…", "User manual", "What's new…", "About py-pdftools", "Quit py-pdftools"]
    # (the section's title, then five documents that exist; a & of a name is no access key)
    assert texts[2] == "Recent documents" and acts[2].isSeparator()
    recent = acts[3:8]
    assert [a.text() for a in recent] == [p.name.replace("&", "&&") for p in paths[:5]]
    assert recent[0].toolTip() == str(paths[0])
    recent[1].trigger()
    assert opened == [str(paths[1])]


def test_as_many_as_the_setting_says(tmp_path):
    paths = pdfs(tmp_path, 4)
    State("window").setValue("recent", json.dumps([str(p) for p in paths]))
    config.set("tray_recent", 2)
    assert instance.recent_documents() == paths[:2]
    config.set("tray_recent", 0)  # (none: no section either)
    _, _, acts = filled()
    assert "Recent documents" not in [a.text() for a in acts]
    # Una lista dañada no impide el menú
    config.set("tray_recent", 5)
    State("window").setValue("recent", "{not json")
    assert instance.recent_documents() == []


def test_the_setting_in_settings(tmp_path):
    from py_pdftools.gui.prefs import SettingsDialog
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    config.set("background", False)
    win = MainWindow()
    dialog = SettingsDialog(win.prefs, win)
    # (five at first, and greyed while the program doesn't run in the background)
    assert dialog.tray_recent.value() == 5 and not dialog.tray_recent.isEnabled()
    dialog.background.setChecked(True)
    assert dialog.tray_recent.isEnabled()
    dialog.background.setChecked(False)
    dialog.tray_recent.setValue(8)
    dialog.accept()
    assert config.get("tray_recent") == 8
    win.close()
    win.deleteLater()
