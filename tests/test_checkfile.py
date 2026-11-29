"""Revisar y reparar un archivo dañado (core/checkfile.py, Herramientas > Revisar el archivo): lo que qpdf y
MuPDF encuentran, la copia reparada, y el aviso al abrir un archivo que MuPDF tuvo que reparar."""

from __future__ import annotations

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.core import checkfile


@pytest.fixture
def files(tmp_path):
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "Hello", fontsize=12)
    d.save(tmp_path / "ok.pdf")
    data = bytearray((tmp_path / "ok.pdf").read_bytes())
    at = data.rfind(b"startxref")
    data[at + 10:at + 14] = b"9999"  # (the table of references points nowhere)
    (tmp_path / "bad.pdf").write_bytes(bytes(data))
    return tmp_path / "ok.pdf", tmp_path / "bad.pdf"


def test_check_and_repair(files, tmp_path):
    ok, bad = files
    assert not checkfile.check(ok).damaged
    report = checkfile.check(bad)
    assert report.damaged and report.repaired and report.readable
    assert any("xref" in p for p in report.problems) and not any(str(bad) in p for p in report.problems)
    checkfile.repair(bad, tmp_path / "fixed.pdf")
    assert not checkfile.check(tmp_path / "fixed.pdf").damaged
    assert pymupdf.open(tmp_path / "fixed.pdf")[0].get_text().strip() == "Hello"
    with pytest.raises(checkfile.CheckError):
        checkfile.check(tmp_path / "none.pdf")


def test_protected(files, tmp_path):
    from py_pdftools.core import protection

    protection.protect(files[0], tmp_path / "p.pdf", open_password="pw")
    with pytest.raises(checkfile.CheckError):
        checkfile.check(tmp_path / "p.pdf", "wrong")
    assert not checkfile.check(tmp_path / "p.pdf", "pw").damaged
    checkfile.repair(tmp_path / "p.pdf", tmp_path / "q.pdf", "pw")
    assert protection.read(tmp_path / "q.pdf", "pw").encrypted


def test_in_the_window(files, tmp_path, monkeypatch):
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    ok, bad = files
    w = MainWindow()
    w.ask_recover = lambda when: False
    said = []
    monkeypatch.setattr(w, "status", lambda text, error=False: said.append((text, error)))
    try:
        assert w.open_path(bad)
        assert "damaged" in said[-1][0] and said[-1][1]
        w.ask_repair = lambda report: True
        w.ask_new_pdf = lambda title, name: tmp_path / name
        assert w.check_file_dialog().damaged
        assert not checkfile.check(tmp_path / "bad-repaired.pdf").damaged
        assert said[-1] == (f"Saved {tmp_path / 'bad-repaired.pdf'}, repaired", False)
        assert w.open_path(ok)
        assert "damaged" not in said[-1][0]
        assert w.a_check_file in w.m_utils.actions()
    finally:
        w.annotations = w.saved = []
        w.close()
