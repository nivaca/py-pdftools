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
    return tray, menu, [a for a in menu.actions() if not a.isSeparator()]


def test_the_menu_and_five_recent_documents(tmp_path):
    paths = pdfs(tmp_path, 7)
    # (the newest first, as File > Open recent keeps them; one of them gone)
    gone = tmp_path / "gone.pdf"
    State("window").setValue("recent", json.dumps([str(gone)] + [str(p) for p in paths]))
    opened = []
    tray, menu, acts = filled(opened)
    # (the submenu's name ends with two non-breaking spaces, before its arrow)
    assert acts[2].text().endswith("\u00a0\u00a0")
    texts = [a.text().rstrip("\u00a0") for a in acts]
    assert texts == ["New window", "Open…", "Recent documents", "Settings…", "User manual", "What's new…",
                     "About py-pdftools", "Quit py-pdftools"]
    # (a submenu, with five documents that exist; a & of a name is no access key)
    sub = acts[2].menu()
    assert sub is not None and sub.isEnabled()
    recent = sub.actions()
    assert len(recent) == 5
    assert [a.text() for a in recent] == [p.name.replace("&", "&&") for p in paths[:5]]
    assert recent[0].toolTip() == str(paths[0])
    recent[1].trigger()
    assert opened == [str(paths[1])]


def test_as_many_as_the_setting_says(tmp_path):
    paths = pdfs(tmp_path, 4)
    State("window").setValue("recent", json.dumps([str(p) for p in paths]))
    config.set("tray_recent", 2)
    assert instance.recent_documents() == paths[:2]
    config.set("tray_recent", 0)  # (none: no submenu either)
    _, _, acts = filled()
    assert "Recent documents" not in [a.text().rstrip("\u00a0") for a in acts]
    # (with no recent document, the submenu is there, greyed)
    config.set("tray_recent", 5)
    State("window").setValue("recent", "[]")
    _, _, acts = filled()
    assert next(a for a in acts if a.text().startswith("Recent documents")).menu().isEnabled() is False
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
