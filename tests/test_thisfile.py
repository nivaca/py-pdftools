"""File > This file (gui/thisfile.py): the next and the previous PDF of the folder in natural order; the file
renamed, staying open, its annotations apart, place and recent entry going with it; the file to the trash and the
next one opened."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.gui import thisfile


def pdf(path: Path, text: str = "") -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), text or path.stem)
    doc.save(path)
    return path


def test_natural_order(tmp_path):
    for name in ("ch10.pdf", "ch2.pdf", "ch1.pdf", "notes.txt", "Ch3.PDF"):
        (tmp_path / name).write_bytes(b"x")
    assert [p.name for p in thisfile.siblings(tmp_path / "ch2.pdf")] == ["ch1.pdf", "ch2.pdf", "Ch3.PDF",
                                                                        "ch10.pdf"]
    assert thisfile.neighbour(tmp_path / "ch10.pdf", 1) is None
    assert thisfile.neighbour(tmp_path / "ch10.pdf", -1).name == "Ch3.PDF"


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui.window import MainWindow

    folder = tmp_path / "docs"
    folder.mkdir()
    for name in ("a1", "a2", "a10"):
        pdf(folder / f"{name}.pdf")
    w = MainWindow()
    assert w.open_path(folder / "a2.pdf")
    yield w
    w.maybe_discard = lambda: True
    w.close()


def test_next_and_previous(window):
    assert window.open_neighbour(1) and window.path.name == "a10.pdf"
    assert not window.open_neighbour(1) and window.path.name == "a10.pdf"  # (the last: it stays)
    assert window.open_neighbour(-1) and window.path.name == "a2.pdf"


def test_rename_keeps_it_open_with_its_annotations_apart(window):
    from py_pdftools.annotate import sidecar

    folder = window.path.parent
    side = sidecar.beside(window.path, True)
    side.write_text("<annotations/>", encoding="utf-8")
    window.add_recent(window.path)
    assert window.rename_file("Chapter two")
    assert window.path.name == "Chapter two.pdf" and window.doc is not None
    assert not (folder / "a2.pdf").exists() and (folder / ".Chapter two.pdf.pdfnotes").exists()
    assert window.recent_files()[0].name == "Chapter two.pdf"
    assert not window.rename_file("a1")  # (a name taken)


def test_to_the_trash_and_the_next(window, monkeypatch):
    from PySide6.QtCore import QFile

    gone = []
    monkeypatch.setattr(QFile, "moveToTrash", staticmethod(lambda path: gone.append(Path(path).name) or True))
    assert window.trash_file(ask=False)
    assert gone == ["a2.pdf"] and window.path.name == "a10.pdf"
