"""Abrir un PDF de la web (core/fetch.py, core/virus.py, Archivo > Abrir un PDF en línea): la descarga a la carpeta
de descargas con un nombre que diga algo, solo de http y https, con un tope de tamaño; una página web en lugar del
PDF, rechazada sin dejar nada; y el examen con ClamAV, que borra lo infectado y no abre lo que no pudo examinar."""

from __future__ import annotations

import http.server
import os
import shutil
import threading

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from py_pdftools.core import fetch, virus

PDF = None


def pdf_bytes() -> bytes:
    global PDF
    if PDF is None:
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 100), "From the web", fontsize=20)
        PDF = doc.tobytes()
    return PDF


class Handler(http.server.BaseHTTPRequestHandler):
    """/paper.pdf, /get (a PDF named by its header), /login (a web page), /away (sent to file:), /big (too large)."""

    def do_GET(self):
        if self.path == "/paper.pdf":
            self._send(pdf_bytes(), "application/pdf")
        elif self.path == "/get":
            self._send(pdf_bytes(), "application/pdf", {"Content-Disposition": 'attachment; filename="Smith 2024.pdf"'})
        elif self.path == "/login":
            self._send(b"<!DOCTYPE html><html><body>Log in</body></html>", "text/html")
        elif self.path == "/away":
            self.send_response(302)
            self.send_header("Location", "file:///etc/passwd")
            self.end_headers()
        elif self.path == "/notes":
            self._send(b"# Notes\n\nA document.\n", "text/markdown",
                       {"Content-Disposition": 'attachment; filename="report.md"'})
        elif self.path == "/long":
            self._send(pdf_bytes(), "application/pdf",
                       {"Content-Disposition": "attachment; filename*=UTF-8''" + "%C3%A9" * 200 + ".pdf"})
        elif self.path == "/big":
            self._send(pdf_bytes() + b"\0" * 4096, "application/pdf")
        else:
            self.send_error(404)

    def _send(self, data: bytes, kind: str, extra: dict | None = None):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # (nothing on the terminal)
        pass


@pytest.fixture
def site():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_web_addresses():
    assert fetch.is_url("https://example.org/a.pdf") and fetch.is_url("http://example.org")
    for not_web in ("file:///etc/passwd", "ftp://example.org/a.pdf", "data:,x", "paper.pdf", "https://", ""):
        assert not fetch.is_url(not_web), not_web


def test_downloaded_with_a_name_that_says_something(site, tmp_path):
    first = fetch.download(f"{site}/paper.pdf", str(tmp_path))
    second = fetch.download(f"{site}/paper.pdf", str(tmp_path))
    named = fetch.download(f"{site}/get", str(tmp_path))
    assert [os.path.basename(p) for p in (first, second, named)] == ["paper.pdf", "paper (1).pdf", "Smith 2024.pdf"]
    assert open(first, "rb").read() == pdf_bytes()
    try:  # (where it came from, as browsers keep it; not on every file system)
        assert os.getxattr(first, "user.xdg.origin.url").decode() == f"{site}/paper.pdf"
    except OSError:
        pass
    assert not list(tmp_path.glob("tmp*"))  # (nothing left half-written)


def test_a_web_page_is_refused_and_nothing_left(site, tmp_path):
    with pytest.raises(fetch.FetchError, match="web page"):
        fetch.download(f"{site}/login", str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_only_http_and_https(site, tmp_path):
    with pytest.raises(fetch.FetchError):
        fetch.download(f"{site}/away", str(tmp_path))  # (a redirection to file:)
    with pytest.raises(fetch.FetchError):
        fetch.download("file:///etc/passwd", str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_only_a_pdf_from_elsewhere(site, tmp_path):
    """A document is downloaded from the menu (to be converted), but not for the command line or Firefox."""
    with pytest.raises(fetch.FetchError):
        fetch.download(f"{site}/notes", str(tmp_path), pdf_only=True)
    assert list(tmp_path.iterdir()) == []
    assert os.path.basename(fetch.download(f"{site}/notes", str(tmp_path))) == "report.md"
    assert os.path.basename(fetch.download(f"{site}/paper.pdf", str(tmp_path), True)) == "paper.pdf"


def test_the_window_takes_only_a_pdf_from_elsewhere(site, tmp_path, monkeypatch):
    from py_pdftools.gui import window as window_module
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    tmp_path = tmp_path / "Downloads"
    tmp_path.mkdir()
    monkeypatch.setattr(window_module, "downloads_folder", lambda: tmp_path)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: None)
    w = MainWindow()
    try:
        assert not w.open_url(f"{site}/notes", pdf_only=True) and w.path is None
        assert list(tmp_path.iterdir()) == []
    finally:
        w.close()


def test_a_long_name_is_cut(site, tmp_path):
    path = fetch.download(f"{site}/long", str(tmp_path))
    name = os.path.basename(path)
    assert name.endswith(".pdf") and name.startswith("é") and len(name.encode()) <= fetch.NAME_BYTES
    assert not list(tmp_path.glob("tmp*"))


def test_a_name_that_cannot_be_written(site, tmp_path, monkeypatch):
    """An error of the file system is a FetchError, and nothing is left behind."""
    def refuse(folder, name):
        raise OSError(36, "File name too long")

    monkeypatch.setattr(fetch, "unique", refuse)
    with pytest.raises(fetch.FetchError, match="too long"):
        fetch.download(f"{site}/paper.pdf", str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_no_redirection_from_https_to_http():
    import urllib.request

    handler = fetch._WebOnly()
    request = urllib.request.Request("https://example.org/a.pdf")
    with pytest.raises(fetch.FetchError):
        handler.redirect_request(request, None, 302, "Found", {}, "http://example.org/a.pdf")
    assert handler.redirect_request(request, None, 302, "Found", {}, "https://example.org/b.pdf") is not None
    plain = urllib.request.Request("http://example.org/a.pdf")
    assert handler.redirect_request(plain, None, 302, "Found", {}, "http://example.org/b.pdf") is not None


def test_too_large(site, tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "LIMIT", 1024)
    with pytest.raises(fetch.FetchError, match="larger"):
        fetch.download(f"{site}/big", str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_errors_and_unreachable(site, tmp_path):
    with pytest.raises(fetch.FetchError, match="404"):
        fetch.download(f"{site}/nothing.pdf", str(tmp_path))
    with pytest.raises(fetch.FetchError):
        fetch.download("http://127.0.0.1:9/x.pdf", str(tmp_path))  # (a port where nobody listens)


def test_scan_results(tmp_path, monkeypatch):
    """Clean, a threat by its name, and no ClamAV: never taken as clean."""
    target = tmp_path / "a.pdf"
    target.write_bytes(pdf_bytes())
    monkeypatch.setattr(virus.shutil, "which", lambda name: None)  # (no clamdscan)
    monkeypatch.setattr(virus.programs, "find", lambda ident: "/usr/bin/clamscan")
    monkeypatch.setattr(virus, "_run", lambda command, path: (0, f"{path}: OK"))
    assert virus.scan(str(target)) is None
    monkeypatch.setattr(virus, "_run", lambda command, path: (1, f"{path}: Pdf.Exploit.Test-1 FOUND"))
    assert virus.scan(str(target)) == "Pdf.Exploit.Test-1"
    monkeypatch.setattr(virus, "_run", lambda command, path: (2, "Can't open database"))
    with pytest.raises(virus.ScanError, match="database"):
        virus.scan(str(target))
    monkeypatch.setattr(virus.programs, "find", lambda ident: None)
    with pytest.raises(virus.ScanError, match="not installed"):
        virus.scan(str(target))


@pytest.mark.skipif(not shutil.which("clamscan"), reason="needs ClamAV")
def test_clamav_finds_the_test_file(tmp_path):
    """The real ClamAV, on EICAR's test file (harmless, made to be found by every scanner)."""
    sample = tmp_path / "eicar.pdf"
    sample.write_bytes(b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*")
    try:
        found = virus.scan(str(sample))
    except virus.ScanError as e:  # (ClamAV there, but no database yet: freshclam never ran)
        pytest.skip(f"ClamAV can't scan here: {e}")
    assert found is not None and "eicar" in found.lower()


def test_opened_from_the_menu_and_scanned(site, tmp_path, monkeypatch):
    """File > Open online PDF: downloaded into the Downloads folder and opened; with the scan on, a threat deleted
    and not opened, and a file that could not be scanned kept but not opened."""
    from py_pdftools.core import config
    from py_pdftools.gui import window as window_module
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(window_module, "downloads_folder", lambda: tmp_path)
    said = []
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a, kind=kind: said.append((kind, a[2])))
    w = MainWindow()
    try:
        assert w.open_url(f"{site}/paper.pdf") and w.path == tmp_path / "paper.pdf"
        assert not w.open_url("ftp://example.org/a.pdf") and said[-1][0] == "warning"
        config.set("scan_downloads", True)
        monkeypatch.setattr(virus, "scan", lambda path: "Pdf.Exploit.Test-1")
        assert not w.open_url(f"{site}/get")
        assert not (tmp_path / "Smith 2024.pdf").exists() and said[-1][0] == "critical"
        assert "Pdf.Exploit.Test-1" in said[-1][1]

        def cannot(path):
            raise virus.ScanError("no database")

        monkeypatch.setattr(virus, "scan", cannot)
        assert not w.open_url(f"{site}/get")
        assert (tmp_path / "Smith 2024.pdf").exists() and "no database" in said[-1][1]
        assert w.path == tmp_path / "paper.pdf"  # (still the first: nothing else was opened)
    finally:
        w.close()


def test_the_command_line_takes_an_address(monkeypatch):
    """py-pdftools-gui https://…/a.pdf: the address goes to open_url once the window shows."""
    from py_pdftools import gui
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    asked = []
    monkeypatch.setattr(MainWindow, "open_url", lambda self, url, pdf_only=False: asked.append((url, pdf_only)) or True)
    monkeypatch.setattr(QApplication.instance(), "exec", lambda: (QApplication.processEvents(), 0)[1])
    assert gui.main(["--no-tray", "https://example.org/paper.pdf"]) == 0
    assert asked == [("https://example.org/paper.pdf", True)]  # (only a PDF from there)


def test_a_copy_downloaded_before_is_found(site, tmp_path):
    """By the address asked for, the newest copy; nothing for another address, or for a file without attributes."""
    assert fetch.already(f"{site}/paper.pdf", str(tmp_path)) is None
    fetch.download(f"{site}/paper.pdf", str(tmp_path))
    try:
        os.getxattr(tmp_path / "paper.pdf", fetch.ASKED)
    except OSError:
        pytest.skip("this file system keeps no attributes")
    newer = fetch.download(f"{site}/paper.pdf", str(tmp_path))
    os.utime(newer, (2_000_000_000, 2_000_000_000))
    assert fetch.already(f"{site}/paper.pdf", str(tmp_path)) == tmp_path / "paper (1).pdf"
    assert fetch.already(f"{site}/get", str(tmp_path)) is None
    (tmp_path / "plain.pdf").write_bytes(pdf_bytes())
    assert fetch.already(f"{site}/plain.pdf", str(tmp_path)) is None


def test_the_window_offers_the_copy(site, tmp_path, monkeypatch):
    tmp_path = tmp_path / "Downloads"
    tmp_path.mkdir()
    """Open the copy (no download), download again (a second file), or cancel (nothing)."""
    from py_pdftools.gui import window as window_module
    from py_pdftools.gui.window import MainWindow

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(window_module, "downloads_folder", lambda: tmp_path)
    first = fetch.download(f"{site}/paper.pdf", str(tmp_path))
    try:
        os.getxattr(first, fetch.ASKED)
    except OSError:
        pytest.skip("this file system keeps no attributes")
    answers = []
    monkeypatch.setattr(MainWindow, "_ask_downloaded", lambda self, copy: answers.pop(0))
    w = MainWindow()
    try:
        answers.append(None)
        assert not w.open_url(f"{site}/paper.pdf") and w.path is None
        answers.append("open")
        assert w.open_url(f"{site}/paper.pdf") and w.path == tmp_path / "paper.pdf"
        assert sorted(p.name for p in tmp_path.iterdir()) == ["paper.pdf"]
        answers.append("again")
        assert w.open_url(f"{site}/paper.pdf") and w.path == tmp_path / "paper (1).pdf"
    finally:
        w.close()


def test_probe_asks_only_the_beginning(site):
    assert fetch.probe(f"{site}/paper.pdf") and not fetch.probe(f"{site}/login")
    with pytest.raises(fetch.FetchError):
        fetch.probe("file:///etc/passwd")
