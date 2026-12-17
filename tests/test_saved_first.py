"""Las copias hechas del archivo tal como está guardado preguntan antes si guardar los cambios (como ya lo hacían
Tamaño reducido, Con las páginas como imágenes y Proteger): sin la pregunta, lo no guardado faltaba en la copia
sin aviso."""

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

COPIES = ("save_version_dialog", "save_recolored_dialog", "save_reading_copy_dialog", "save_embedded_fonts_dialog",
          "save_outlined_dialog", "save_linearized_dialog", "export_pages_dialog")


@pytest.fixture
def window(tmp_path):
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Text in a font only named, not embedded")
    doc.save(tmp_path / "s.pdf")
    w = MainWindow()
    assert w.open_path(tmp_path / "s.pdf")
    yield w
    w.is_modified = lambda: False  # (the tests pretend changes: closing would ask about them)
    w.drop_work()
    w.close()
    w.deleteLater()


@pytest.mark.parametrize("name", COPIES)
def test_each_copy_asks_to_save_first(window, monkeypatch, name):
    from py_pdftools.gui import files

    asked = []
    monkeypatch.setattr(files, "ask_save", lambda parent, title, text: asked.append(text)
                        or QMessageBox.StandardButton.Cancel)
    monkeypatch.setattr(window, "is_modified", lambda: True)
    # (nothing past the question: a file asked for would mean it went on)
    monkeypatch.setattr(window, "ask_new_pdf", lambda *a, **k: pytest.fail("went on after Cancel"))
    result = getattr(window, name)()
    assert asked and "Save the changes first?" in asked[0]
    assert not result


def test_nothing_asked_without_changes(window, monkeypatch):
    from py_pdftools.gui import files

    monkeypatch.setattr(files, "ask_save", lambda *a: pytest.fail("asked with nothing to save"))
    monkeypatch.setattr(window, "ask_new_pdf", lambda *a, **k: None)
    assert window._saved_first()
    assert not window.save_linearized_dialog()  # (no file chosen: nothing made, and nothing asked)
