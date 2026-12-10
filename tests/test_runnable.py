"""Los archivos que correrían en lugar de abrirse (programas, guiones, instaladores: core/runnable.py): un PDF
puede traerlos adjuntos, o enlazarlos con una dirección file:. No se abren; el usuario sabe por qué, y puede
guardarlos para decidir él."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools.annotate.annots import Annotation
from py_pdftools.core.runnable import could_run
from py_pdftools.gui import attachments
from py_pdftools.gui.window import MainWindow


def test_which_files_would_run():
    for name in ("invoice.exe", "INVOICE.EXE", "bill.pdf.exe", "bill.exe.", "bill.exe ", "setup.msi", "run.sh",
                 "x.js", "x.vbs", "Thing.app", "a.desktop", "tool.AppImage", "script.py", "link.lnk", "/tmp/a/b.bat"):
        assert could_run(name), name
    for name in ("data.csv", "note.txt", "paper.pdf", "photo.JPG", "exe", "notes.exe.txt", "README", ""):
        assert not could_run(name), name


@pytest.fixture
def window(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / "carrier.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.embfile_add("invoice.exe", b"MZ...", filename="invoice.exe")
    doc.embfile_add("data.csv", b"a,b\n", filename="data.csv")
    doc.save(path)
    w = MainWindow()
    w.ask_recover = lambda when: False
    w.resize(1400, 900)
    w.show()
    assert w.open_path(path)
    QApplication.processEvents()
    opened, asked = [], []
    monkeypatch.setattr(attachments.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    w.ask_save_runnable = lambda name, can_save=True: asked.append((name, can_save)) or False
    w.opened, w.asked = opened, asked
    yield w
    w.annotations = w.saved = []
    w.drop_work()
    w.close()


def test_an_attached_program_is_not_opened(window):
    window.a_attachments.trigger()
    QApplication.processEvents()
    tree = window.attach_list
    item = {tree.topLevelItem(i).text(0): tree.topLevelItem(i) for i in range(tree.topLevelItemCount())}
    assert window.open_attached(item["invoice.exe"]) is None
    assert window.asked == [("invoice.exe", True)] and window.opened == []
    assert window.open_attached(item["data.csv"]) is not None and len(window.opened) == 1  # (the others open)


def test_nor_from_its_annotation(window, monkeypatch):
    saved = []
    monkeypatch.setattr(window, "save_attachment", lambda a, target=None: saved.append(target))
    window.ask_save_runnable = lambda name, can_save=True: window.asked.append(name) or True  # (save it)
    window.open_attachment(Annotation("attachment", 0, (10, 10, 26, 26), data=b"#!/bin/sh", filename="run.sh"))
    assert window.asked == ["run.sh"] and window.opened == [] and saved == [None]  # (saved where the user says)


def test_nor_a_link_to_one(window, tmp_path):
    from py_pdftools.core import config

    config.set("ask_links", False)
    assert not window.open_address(Path(tmp_path / "evil.sh").as_uri())
    assert window.asked == [("evil.sh", False)] and window.opened == []  # (nothing to save: it is there already)
    assert window.open_address("https://example.org")
    assert window.opened == ["https://example.org"]


def test_more_kinds_that_run():
    # Ayudas, búsquedas de Windows, discos, macros de Office, accesos directos: todos se abrirían corriendo algo.
    for name in ("help.chm", "x.library-ms", "q.search-ms", "c.searchConnector-ms", "s.SettingContent-ms",
                 "a.appref-ms", "a.application", "f.xll", "f.xlam", "disk.iso", "disk.img", "d.vhd", "d.VHDX",
                 "m.docm", "m.dotm", "m.xlsm", "m.xltm", "m.pptm", "m.potm", "m.ppam", "m.sldm", "l.lnk", "u.url",
                 "w.website", "h.hta", "s.scf", "a.desktop", "a.AppImage", "r.flatpakref", "j.jar", "p.msix",
                 "p.appx"):
        assert could_run(name), name
    for name in ("m.docx", "m.xlsx", "photo.png", "x.odt"):
        assert not could_run(name), name


def test_a_file_marked_executable_runs(tmp_path):
    from py_pdftools.core.runnable import runs_by_mode

    program = tmp_path / "tool"
    program.write_text("#!/bin/sh\n")
    assert not runs_by_mode(str(program))
    program.chmod(0o755)
    assert runs_by_mode(str(program)) == (sys.platform != "win32")
    data = tmp_path / "data.txt"  # (with an extension, its bit doesn't matter: could_run decides)
    data.write_text("x")
    data.chmod(0o755)
    assert not runs_by_mode(str(data))
    assert not runs_by_mode(str(tmp_path / "missing"))


@pytest.fixture
def asked_boxes(monkeypatch):
    """The warnings of open_address, answered by the list ANSWERS (Yes/No), and their texts."""
    from PySide6.QtWidgets import QMessageBox

    shown, answers = [], []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append(self.text()) or answers.pop(0))
    return shown, answers


def test_other_addresses_are_always_asked(window, tmp_path, asked_boxes):
    from PySide6.QtWidgets import QMessageBox

    from py_pdftools.core import config

    shown, answers = asked_boxes
    config.set("ask_links", False)
    # (web and mail: as the setting says, without asking)
    assert window.open_address("https://example.org") and window.open_address("mailto:a@example.org")
    assert shown == []
    # Any other address is asked even so, with the warning; No leaves it.
    answers += [QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes]
    assert not window.open_address("search-ms:query=x&crumb=location:\\\\host\\share")
    assert window.open_address("zotero://select/items/1")
    assert len(shown) == 2 and "not a web or mail address" in shown[0]
    assert window.opened == ["https://example.org", "mailto:a@example.org", "zotero://select/items/1"]
    # A local file too: asked, then opened.
    note = tmp_path / "note.txt"
    note.write_text("x")
    answers.append(QMessageBox.StandardButton.Yes)
    assert window.open_address(note.as_uri()) and len(shown) == 3


def test_files_of_other_computers_are_refused(window, tmp_path, asked_boxes, monkeypatch):
    shown, _ = asked_boxes
    for uri in ("file://host/share/x.pdf", "file:////host/share/x.pdf", "FILE://Host/x", "file:///%5C%5Chost%5Cx"):
        assert not window.open_address(uri), uri
    assert shown == [] and window.opened == [] and window.asked == []
    # A program with no extension, marked executable: not run.
    program = tmp_path / "tool"
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    if sys.platform != "win32":
        assert not window.open_address(program.as_uri())
        assert window.asked == [("tool", False)] and shown == []


def test_links_to_pdfs_of_other_computers(window, monkeypatch):
    # Nada se busca en el disco antes de rechazarlo: ni resolve ni is_file.
    touched = []
    monkeypatch.setattr(Path, "resolve", lambda self, *a: touched.append(self) or self)
    monkeypatch.setattr(Path, "is_file", lambda self: touched.append(self) or True)
    for name in ("//host/share/x.pdf", "\\\\host\\share\\x.pdf", "/\\host\\x.pdf", "file://host/x.pdf"):
        assert not window.follow_link(0, {"kind": pymupdf.LINK_GOTOR, "file": name, "page": 0}), name
    assert touched == []
