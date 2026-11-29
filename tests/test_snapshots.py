"""Las instantáneas (snapshots.py): una zona a la vista, guardada con el documento, de vuelta al abrirlo."""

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
    w.close_snapshots(forget=True)
    w.drop_work()
    w.close()
    w.deleteLater()


def test_a_snapshot_kept_and_back(window, tmp_path):
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 100), f"Page {i + 1}: a poem", fontsize=20)
    doc.save(tmp_path / "p.pdf")
    assert window.open_path(tmp_path / "p.pdf")
    shot = window.take_snapshot(1, (60, 70, 300, 120))
    assert shot is not None and shot.isVisible() and window.snapshots == [shot]
    assert not shot.picture.pixmap().isNull()
    shot.mouseDoubleClickEvent(None)
    assert window.page == 1
    # Cerrado el documento, se guarda; al abrirlo de nuevo, vuelve
    window.close_snapshots()
    assert window.snapshots == []
    window.restore_snapshots()
    assert [(s.page, s.area) for s in window.snapshots] == [(1, (60, 70, 300, 120))]
    # Cerrar la ventana de una instantánea la olvida
    window.snapshots[0].close()
    assert window.snapshots == []
    window.restore_snapshots()
    assert window.snapshots == []
