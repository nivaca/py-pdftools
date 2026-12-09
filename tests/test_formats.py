"""Lo que py-pdftools abre (core/formats.py) y lo que ofrece en «Abrir con» en cada sistema: el .desktop de
Linux, el instalador de Windows y los Info.plist de macOS deben nombrar lo mismo que la lista."""

import importlib.util
import plistlib
import re
from pathlib import Path

import pymupdf
import pytest

from py_pdftools.core import formats

ROOT = Path(__file__).resolve().parent.parent


def test_kinds():
    assert formats.kind("a.PDF") == "pdf" and formats.kind("b.epub") == "ebook" and formats.kind("c.djvu") == "ebook"
    assert formats.kind("d.md") == "document" and formats.kind("e.docx") == "document"
    assert formats.kind("f.txt") == "document"  # (opened, though not offered in Open with)
    assert formats.kind("g.png") is None and not formats.openable("h.zip")
    assert "txt" not in formats.extensions(formats.ASSOCIATED)


def test_linux():
    line = next(l for l in (ROOT / "packaging" / "py-pdftools.desktop").read_text().splitlines()
                if l.startswith("MimeType="))
    assert line == "MimeType=" + ";".join(formats.mime_types()) + ";"


def test_windows():
    iss = (ROOT / "packaging" / "installer" / "py-pdftools.iss").read_text(encoding="utf-8")
    found = re.findall(r'Classes\\\.(\w+)\\OpenWithProgids"; ValueType: string; ValueName: "\{#(\w+)\}"', iss)
    assert found == [("pdf", "ProgId")] + [(e, "OtherProgId") for e in formats.extensions(formats.EBOOKS +
                                                                                         formats.DOCUMENTS)]


def test_macos():
    spec = importlib.util.spec_from_file_location("bundle", ROOT / "tools" / "bundle-installer.py")
    bundle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bundle)
    types = bundle.info_plist()["CFBundleDocumentTypes"]
    offered = [e for t in types for e in t["CFBundleTypeExtensions"]]
    assert offered == formats.extensions(formats.ASSOCIATED)
    plistlib.dumps(bundle.info_plist())  # (a plist that can be written)
    # el Info.plist que escribe install/install.py, en macOS
    spec = importlib.util.spec_from_file_location("installer", ROOT / "install" / "install.py")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    plist = installer.INFO_PLIST.format(name="py-pdftools", version="1.0")
    offered = [e for t in plistlib.loads(plist.encode())["CFBundleDocumentTypes"] for e in t["CFBundleTypeExtensions"]]
    assert offered == formats.extensions(formats.ASSOCIATED)


def test_a_document_opened_as_with_open_with(tmp_path, monkeypatch):
    """A Markdown file given to the window (Open with, the command line, a drop): Pandoc makes the PDF, which
    opens; an e-book goes the way it went."""
    from PySide6.QtWidgets import QApplication

    from py_pdftools.core import pandoc

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config" / "config.toml"))
    QApplication.instance() or QApplication([])
    from py_pdftools.gui import tabs
    from py_pdftools.gui.window import MainWindow

    source = tmp_path / "notes.md"
    source.write_text("# Arma virumque cano\n")

    def to_pdf(src, target):
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 100), Path(src).read_text(), fontsize=12)
        doc.save(target)
        return "lualatex"

    monkeypatch.setattr(pandoc, "available", lambda: True)
    monkeypatch.setattr(pandoc, "to_pdf", to_pdf)
    w = MainWindow()
    try:
        assert w._openable(str(source)) and not w._openable(str(tmp_path / "x.png"))
        w.ask_new_pdf = lambda title, name: tmp_path / name
        assert w.open_path(source)
        # (this window had no document: the PDF made opens in it)
        assert w.path == tmp_path / "notes.pdf" and "Arma virumque" in w.doc[0].get_text()
        monkeypatch.setattr(pandoc, "available", lambda: False)
        w.maybe_discard = lambda: True
        before = w.path
        assert not w.open_path(source)  # (without Pandoc: said so, and the document open stays)
        assert w.path == before and "not installed" in w.statusBar().currentMessage()
        for win in list(tabs._HOSTS):
            win.close()
    finally:
        w.close()
        w.deleteLater()


@pytest.mark.parametrize("name", ["a.md", "b.docx", "c.epub", "d.pdf"])
def test_the_command_line_takes_them(name, tmp_path):
    from py_pdftools.gui.navigation import split_place

    assert formats.openable(split_place(str(tmp_path / name))[0])
