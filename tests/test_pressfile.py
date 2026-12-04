"""Los archivos para imprenta (core/pressfile.py, gui/pressing.py): cómo se reconocen; en ellos las
anotaciones se guardan aparte y el PDF no cambia; lo que cambia sus páginas pregunta antes, una vez; el aviso
deja tratarlos como archivos cualesquiera; Configuración elige cuáles cuentan."""

from __future__ import annotations

import time

import pikepdf
import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import config, pressfile


def make(path, intent=False, spot=False, bleed=False, pdfx=False):
    """A PDF of two pages with text, and what is asked: a PDF/X output intent, a spot colour, bleed boxes, or
    the claim of PDF/X in its Info."""
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page().insert_text((72, 100), "Camera-ready copy", fontsize=14)
    doc.save(path)
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        page = pdf.pages[0]
        if spot:
            fn = pdf.make_indirect(pikepdf.Dictionary(FunctionType=2, Domain=[0, 1], C0=[0, 0, 0, 0],
                                                      C1=[0, .91, .76, 0], N=1))
            page.Resources.ColorSpace = pikepdf.Dictionary(
                CS9=pikepdf.Array([pikepdf.Name.Separation, pikepdf.Name("/PANTONE 185 C"), pikepdf.Name.DeviceCMYK,
                                   fn]))
        if bleed:
            page.TrimBox = [9, 9, 603, 783]
        if intent:
            pdf.Root.OutputIntents = pikepdf.Array([pdf.make_indirect(pikepdf.Dictionary(
                Type=pikepdf.Name.OutputIntent, S=pikepdf.Name.GTS_PDFX, OutputConditionIdentifier="FOGRA39"))])
        if pdfx:
            pdf.docinfo["/GTS_PDFXVersion"] = "PDF/X-1:2001"
        pdf.save(path)
    return path


def test_the_signs(tmp_path):
    def of(**kinds):
        with pymupdf.open(make(tmp_path / "a.pdf", **kinds)) as doc:
            return pressfile.strong(doc), pressfile.weak(doc)

    assert of() == ([], [])
    assert of(intent=True) == (["intent"], [])
    assert of(pdfx=True) == (["pdfx"], [])
    assert of(spot=True, bleed=True) == ([], ["spot", "bleed"])
    assert pressfile.weak_of(str(make(tmp_path / "b.pdf", bleed=True))) == ["bleed"]
    assert "spot colours" in pressfile.describe(["spot", "bleed"])


@pytest.fixture
def window(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.show()
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def test_annotations_apart_and_the_pdf_untouched(window, tmp_path):
    path = make(tmp_path / "press.pdf", intent=True)
    before = path.read_bytes()
    assert window.open_path(path)
    assert window.press == ["intent"] and window.apart()
    window.set_mode("annotate")
    window.add(window.new_annotation("highlight", 0, (70, 85, 200, 105), quads=((70, 85, 200, 105),)))
    assert window.save()
    assert path.read_bytes() == before and window.kept_file is not None and window.kept_file.is_file()


def test_changes_of_the_pages_asked_once(window, tmp_path, monkeypatch):
    path = make(tmp_path / "press.pdf", pdfx=True)
    assert window.open_path(path)
    asked = []
    monkeypatch.setattr(window, "ask_press", lambda what: asked.append(what) or False)
    assert not window.transform(lambda pdf: None, content="Changing its text")
    assert window.work is None and asked == ["Changing its text"]
    # (lo que no toca el contenido, como girar o mover páginas, no pregunta)
    assert window.transform(lambda pdf: None) and len(asked) == 1
    monkeypatch.setattr(window, "ask_press", lambda what: asked.append(what) or True)
    assert window.edit_document(lambda doc: None, content="Adding text")
    assert window.edit_document(lambda doc: None, content="Adding text") and len(asked) == 2  # (asked once)


def test_an_ordinary_file_and_the_way_out(window, tmp_path):
    assert window.open_path(make(tmp_path / "plain.pdf"))
    assert window.press == [] and not window.apart() and window.press_ok("Changing its text")
    assert window.open_path(make(tmp_path / "press.pdf", intent=True))
    window.press_off()
    assert window.press == [] and not window.apart()


def test_spot_colours_and_bleed_only_when_asked(window, tmp_path):
    path = make(tmp_path / "book.pdf", spot=True, bleed=True)
    assert window.open_path(path)
    assert window.press == [] and not window.apart()  # (by default, only PDF/X)
    config.set("press_files", "all")
    assert window.open_path(path)
    # (buscados en otro hilo: llegan un momento después)
    end = time.monotonic() + 10
    while not window.press and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert window.press == ["spot", "bleed"] and window.apart()
    config.set("press_files", "off")
    assert window.open_path(make(tmp_path / "press.pdf", intent=True)) and window.press == []
