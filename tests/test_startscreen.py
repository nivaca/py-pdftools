"""La pantalla de inicio (startscreen.py): los recientes, con su primera página, su título y su autor."""

import pymupdf
import pytest


@pytest.fixture
def window(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    yield w
    w.drop_work()
    w.close()
    w.deleteLater()


def made(path, title=""):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "First page", fontsize=30)
    if title:
        doc.set_metadata({"title": title, "author": "Vergilius"})
    doc.save(path)
    return path


def test_the_recent_documents(window, tmp_path):
    from PySide6.QtCore import Qt

    from py_pdftools.gui.startscreen import first_page

    assert window.start.isVisibleTo(window) and not window.canvas.isVisibleTo(window)
    assert window.start.grid.count() == 0 and window.start.empty.isVisibleTo(window)
    a, b = made(tmp_path / "a.pdf", "Aeneis"), made(tmp_path / "b.pdf")
    window._set_recent([a.resolve(), b.resolve(), tmp_path / "gone.pdf"])
    window.show_start()
    grid = window.start.grid
    assert grid.count() == 2  # (not the file that is gone)
    image, title, author = first_page(a)
    assert image is not None and image.height() == 160 and (title, author) == ("Aeneis", "Vergilius")
    assert first_page(b)[1:] == ("b", "")
    while window.start._waiting:
        window.start._draw_next()
    assert grid.item(0).text() == "Aeneis\nVergilius"
    # Un clic lo abre: las páginas en lugar de la pantalla de inicio
    window.start._open(grid.item(1))
    assert window.path == b.resolve() or window.path == b
    assert window.canvas.isVisibleTo(window) and not window.start.isVisibleTo(window)
    assert grid.item(0).data(Qt.ItemDataRole.UserRole)
    window.start.forget.emit(a.resolve())
    assert a.resolve() not in window.recent_files()


def test_turned_off(window):
    from py_pdftools.core import config

    config.set("start_screen", False)
    window.show_start()
    assert not window.start.isVisibleTo(window) and window.canvas.isVisibleTo(window)


def test_the_list_cleared_by_its_button(window, tmp_path):
    """Clear the list, beside the title: the recent documents forgotten (the files stay), in every window."""
    a = made(tmp_path / "a.pdf")
    window._set_recent([a.resolve()])
    window.show_start()
    assert window.start.clear.isVisibleTo(window)
    window.start.clear.click()
    assert window.recent_files() == [] and a.exists()
    assert window.start.grid.count() == 0 and not window.start.clear.isVisibleTo(window)
    assert window.start.empty.isVisibleTo(window)
    assert not window.m_recent.actions()[-1].isEnabled()  # (File ▸ Open recent: empty too)
