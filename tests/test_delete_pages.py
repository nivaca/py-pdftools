"""Delete in the page thumbnails deletes the pages chosen (one, a range, or here and there), after asking; Undo
brings them back; a PDF keeps one page. Settings > Keybindings opens the settings at Shortcuts."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QMessageBox


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    for i in range(6):
        doc.new_page().insert_text((72, 100), f"Page {i + 1}")
    doc.save(tmp_path / "a.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "a.pdf")
    yield w
    w.maybe_discard = lambda: True
    w.close()


def press_delete(window):
    for kind in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress):
        QApplication.sendEvent(window.pages, QKeyEvent(kind, Qt.Key.Key_Delete, Qt.KeyboardModifier.NoModifier))


def texts(window):
    return [window.doc[n].get_text().strip() for n in range(window.count)]


def test_delete_in_the_thumbnails_asks_and_deletes(window, monkeypatch):
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: (asked.append(a[2]), QMessageBox.StandardButton.Yes)[1])
    window.pages.clearSelection()
    for row in (1, 2, 4):  # (pages 2, 3 and 5: a range and one apart)
        window.pages.item(row).setSelected(True)
    press_delete(window)
    assert "2-3, 5" in asked[0] and texts(window) == ["Page 1", "Page 4", "Page 6"]
    window.undo()
    assert window.count == 6


def test_no_answer_nothing_deleted_and_one_page_kept(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    window.pages.item(0).setSelected(True)
    press_delete(window)
    assert window.count == 6
    assert not window.delete_pages(list(range(1, 7)), ask=False) and window.count == 6


def test_keybindings_opens_the_shortcuts(window, monkeypatch):
    from py_pdftools.gui import window as module

    shown = []
    monkeypatch.setattr(module.SettingsDialog, "exec",
                        lambda self: shown.append(self.pages_tabs.tabText(self.pages_tabs.currentIndex())) or 0)
    window.a_keybindings.trigger()
    assert shown == ["Shortcuts"]
