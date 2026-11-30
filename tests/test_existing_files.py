"""Al dividir o exportar a una carpeta donde ya hay archivos de esos nombres, se pregunta qué hacer (como PDFsam):
reemplazarlos, dar otro nombre a los nuevos, u omitir los que ya están (core/filename.resolve)."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core.filename import free_name, resolve
from py_pdftools.pages import export


def test_free_names(tmp_path):
    a = tmp_path / "a.png"
    assert free_name(a) == a and resolve(a, "skip") == a  # (nothing there: itself)
    a.write_bytes(b"x")
    assert free_name(a) == tmp_path / "a (2).png"
    assert free_name(a, taken=[tmp_path / "a (2).png"]) == tmp_path / "a (3).png"
    assert resolve(a, "replace") == a and resolve(a, "skip") is None


def book(path, pages=4):
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    doc.save(path)
    return path


def test_export_keeps_what_is_there(tmp_path):
    src, out = book(tmp_path / "b.pdf", 2), tmp_path / "out"
    first = export.export_pages(src, out, stem="b")
    (out / first[0].name).write_bytes(b"mine")
    first[1].unlink()  # (only the first is there now)
    assert export.export_pages(src, out, stem="b", existing="skip") == [first[1]]
    assert (out / first[0].name).read_bytes() == b"mine"  # (left as it was)
    renamed = export.export_pages(src, out, stem="b", existing="rename")
    assert [p.name for p in renamed] == [f"{first[0].stem} (2).png", f"{first[1].stem} (2).png"]  # (both there)
    assert (out / first[0].name).read_bytes() == b"mine"


@pytest.mark.parametrize("answer, files", [
    ("replace", {"b-1.pdf", "b-2.pdf"}), ("rename", {"b-1.pdf", "b-1 (2).pdf", "b-2.pdf"}),
    ("skip", {"b-1.pdf", "b-2.pdf"}), (None, {"b-1.pdf"})])
def test_split_asks(tmp_path, monkeypatch, answer, files):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    out = tmp_path / "parts"
    out.mkdir()
    (out / "b-1.pdf").write_bytes(b"mine")
    w = MainWindow()
    w.ask_recover = lambda when: False
    asked = []
    w.ask_existing = lambda count, folder: (asked.append(count), answer)[1]
    try:
        assert w.open_path(book(tmp_path / "b.pdf"))
        done = w.split_document({"every": 2}, out)
        assert asked == [1] and done == (answer is not None)
        assert {p.name for p in out.iterdir()} == files
        # (lo que ya estaba queda, salvo si se pidió reemplazarlo)
        assert ((out / "b-1.pdf").read_bytes() == b"mine") == (answer != "replace")
    finally:
        w.close()


def test_export_in_the_window_asks_only_for_its_own_names(tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    out = tmp_path / "x"
    w = MainWindow()
    w.ask_recover = lambda when: False
    asked = []
    w.ask_existing = lambda count, folder: (asked.append(count), "skip")[1]
    try:
        assert w.open_path(book(tmp_path / "b.pdf", 2))
        w.ask_export = lambda kind: ({"pages": None, "fmt": "png", "dpi": 36, "gray": False, "quality": 90}
                                     if kind == "pages" else {"pages": None, "smallest": 32}, out)
        assert len(w.export_pages_dialog()) == 2 and asked == []
        w.export_images_dialog()
        assert asked == []  # (the pictures of the pages are other names: nothing to ask)
        assert w.export_pages_dialog() == [] and asked == [2]  # (both there: skipped)
    finally:
        w.close()
