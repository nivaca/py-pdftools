"""El puente con Firefox (core/bridge.py, cli/bridge.py, firefox/): los mensajes de la mensajería nativa, lo que se
acepta (solo la ruta de un PDF que existe), el examen con ClamAV, el manifiesto que se instala y se quita, y la
extensión, de acuerdo con el programa (su ID, su versión, sus textos en los dos idiomas)."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest

from py_pdftools import __version__
from py_pdftools.core import bridge

ROOT = Path(__file__).resolve().parent.parent
FIREFOX = ROOT / "firefox"


def framed(message) -> bytes:
    data = json.dumps(message).encode()
    return struct.pack("=I", len(data)) + data


def answers(raw: bytes) -> list[dict]:
    out, stream = [], io.BytesIO(raw)
    while (size := stream.read(4)):
        out.append(json.loads(stream.read(struct.unpack("=I", size)[0])))
    return out


@pytest.fixture
def pdf(tmp_path) -> Path:
    path = tmp_path / "paper.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    return path


def test_only_the_path_of_a_pdf(pdf, tmp_path):
    assert bridge.checked({"open": str(pdf)}) == pdf
    page = tmp_path / "login.pdf"
    page.write_text("<!DOCTYPE html><html>Log in</html>")
    for wrong in ({"open": str(page)}, {"open": "paper.pdf"}, {"open": "--help"}, {"open": str(tmp_path)},
                  {"open": str(tmp_path / "none.pdf")}, {"open": 3}, {"run": "rm -rf ~"},
                  {"open": str(pdf), "also": "x"}, {}):
        with pytest.raises(bridge.BridgeError):
            bridge.checked(wrong)


def test_only_a_pdf_by_its_name_too(pdf, tmp_path):
    """A document with %PDF- near its start is still a document: the window would convert it by its name."""
    notes = tmp_path / "notes.md"
    notes.write_text("<!-- %PDF-1.7 -->\n# Notes\n")
    with pytest.raises(bridge.BridgeError):
        bridge.checked({"open": str(notes)})
    shouted = tmp_path / "PAPER.PDF"
    shutil.copyfile(pdf, shouted)
    assert bridge.checked({"open": str(shouted)}) == shouted


def test_deeply_nested_json(monkeypatch):
    """Lists within lists, thousands of times: where the decoder gives up (RecursionError), an error like others."""
    def deep(text):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(bridge.json, "loads", deep)
    out = io.BytesIO()
    data = b"[" * 60000 + b"]" * 60000
    assert bridge.host(io.BytesIO(struct.pack("=I", len(data)) + data), out) == 1
    monkeypatch.undo()  # (answers reads JSON too)
    assert answers(out.getvalue())[0]["ok"] is False


def test_the_window_starts_in_the_home_folder(pdf, monkeypatch):
    """Not in Firefox's folder (Downloads, perhaps), and with -P: a json.py there is not imported."""
    started = {}
    monkeypatch.delenv("APPIMAGE", raising=False)
    monkeypatch.setattr(bridge.subprocess, "Popen", lambda args, **kw: started.update(args=args, **kw))
    bridge.open_in_window(pdf)
    assert started["cwd"] == Path.home()
    assert re.fullmatch(r"-[a-zA-Z]*[PI][a-zA-Z]*", started["args"][1])


def test_the_host_answers_each_message(pdf, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(bridge, "open_in_window", opened.append)
    out = io.BytesIO()
    assert bridge.host(io.BytesIO(framed({"open": str(pdf)}) + framed({"open": "x"})), out) == 0
    first, second = answers(out.getvalue())
    assert first == {"ok": True} and opened == [pdf]
    assert second["ok"] is False and second["error"]
    # (un mensaje que dice ser enorme no se lee)
    out = io.BytesIO()
    assert bridge.host(io.BytesIO(struct.pack("=I", 1 << 30)), out) == 1 and answers(out.getvalue())[0]["ok"] is False


def test_as_firefox_runs_it(tmp_path):
    """python -m py_pdftools.core.bridge MANIFEST EXTENSION, a message on its input: a file that is not a PDF is
    refused (nothing is opened)."""
    other = tmp_path / "notes.txt"
    other.write_text("not a PDF")
    env = {**os.environ, "PY_PDFTOOLS_CONFIG": str(tmp_path / "config"),
           "PY_PDFTOOLS_SOCKET": str(tmp_path / "socket"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    done = subprocess.run([sys.executable, "-m", "py_pdftools.core.bridge", "manifest.json", bridge.EXTENSION],
                          input=framed({"open": str(other)}), capture_output=True, env=env, timeout=60)
    assert done.returncode == 0
    (reply,) = answers(done.stdout)
    assert reply["ok"] is False and "notes.txt" in reply["error"]


def test_scanned_first_when_the_settings_ask(pdf, monkeypatch):
    from py_pdftools.core import config, virus

    opened = []
    monkeypatch.setattr(bridge, "open_in_window", opened.append)
    config.set("scan_downloads", True)
    monkeypatch.setattr(virus, "scan", lambda path: "Pdf.Exploit.Test-1")
    reply = bridge.answer({"open": str(pdf)})
    assert not reply["ok"] and "Pdf.Exploit.Test-1" in reply["error"] and not pdf.exists() and not opened


def test_the_window_command(pdf, monkeypatch, tmp_path):
    from py_pdftools.core import programs

    monkeypatch.delenv("APPIMAGE", raising=False)
    assert bridge.window_command(pdf) == [*bridge._safe_path(programs.python()), "-m", "py_pdftools.gui", str(pdf)]
    assert bridge._safe_path([sys.executable]) == [sys.executable, "-P"]
    image = tmp_path / "py-pdftools.AppImage"
    image.write_bytes(b"")
    monkeypatch.setenv("APPIMAGE", str(image))
    assert bridge.window_command(pdf) == [str(image), str(pdf)]


@pytest.mark.skipif(os.name == "nt", reason="the launcher of Linux and macOS")
def test_the_launcher_of_a_flatpak(tmp_path, monkeypatch):
    """In a Flatpak, Firefox runs the launcher outside the box: it goes in with flatpak run, with its Python."""
    from py_pdftools.core import programs

    info = tmp_path / ".flatpak-info"
    info.write_text("[Application]\n")
    monkeypatch.setattr(programs, "FLATPAK_INFO", str(info))
    monkeypatch.setattr(programs.sys, "platform", "linux")
    monkeypatch.setenv("FLATPAK_ID", "io.github.nivaca.py-pdftools")
    name, text = bridge._launcher_text()
    assert name == "firefox-host"
    assert 'exec flatpak run --command=python3 io.github.nivaca.py-pdftools -m py_pdftools.core.bridge "$@"' in text


@pytest.mark.skipif(os.name == "nt", reason="the user's folders of Linux and macOS")
def test_install_and_uninstall(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("APPIMAGE", raising=False)
    monkeypatch.setattr(bridge, "SYSTEM_FOLDERS", ())
    from py_pdftools.cli import bridge as bridge_cli

    assert bridge_cli.main(["status"]) == 1
    target = bridge.install()
    found = json.loads(target.read_text())
    assert found["name"] == bridge.NAME and found["allowed_extensions"] == [bridge.EXTENSION]
    program = Path(found["path"])
    assert program.is_file() and os.access(program, os.X_OK) and "py_pdftools.core.bridge" in program.read_text()
    # (con -P, desde la carpeta del usuario: la de Firefox puede ser Descargas)
    assert 'cd "$HOME"' in program.read_text() and re.search(r'"-[a-zA-Z]*[PI][a-zA-Z]*" -m', program.read_text())
    assert bridge.installed() == [target] and bridge_cli.main(["status"]) == 0
    assert set(bridge.uninstall()) == {target, program} and bridge.installed() == []


def test_the_extension_matches_the_program():
    manifest = json.loads((FIREFOX / "manifest.json").read_text())
    assert manifest["browser_specific_settings"]["gecko"]["id"] == bridge.EXTENSION
    # Su versión es la suya, subida solo cuando cambia su código (tools/release.py): nunca más nueva que el
    # programa (una corrección solo de la extensión, X.Y.Z.1, va con la entrega X.Y.Z)
    numbers = lambda v: tuple(int(n) for n in v.split(".")[:3])  # noqa: E731
    assert numbers(manifest["version"]) <= numbers(__version__)
    # (data_collection_permissions: Firefox 140 on the desktop, 142 on Android, or AMO warns)
    settings = manifest["browser_specific_settings"]
    assert float(settings["gecko"]["strict_min_version"]) >= 140
    assert float(settings["gecko_android"]["strict_min_version"]) >= 142
    for size in manifest["icons"].values():
        assert (FIREFOX / size).is_file()
    script = (FIREFOX / "background.js").read_text()
    assert f'const HOST = "{bridge.NAME}";' in script
    english, spanish = (json.loads((FIREFOX / "_locales" / lang / "messages.json").read_text())
                        for lang in ("en", "es"))
    assert set(english) == set(spanish)
    # (los textos que usan los scripts y las páginas, todos en los dos idiomas)
    used = set()
    for path in FIREFOX.glob("*.js"):
        used |= {word.split('"')[0] for word in path.read_text().split('_("')[1:]}
    for path in FIREFOX.glob("*.html"):
        used |= set(re.findall(r'data-i18n="([^"]+)"', path.read_text()))
    assert used <= set(english) and {"name", "description", "openPage", "everyPdf"} <= used | set(english)
    # Las páginas que nombra el manifiesto están ahí; los permisos de «todos los PDF», solo opcionales
    pages = [manifest["options_ui"]["page"]] + [r for w in manifest["web_accessible_resources"] for r in w["resources"]]
    assert all((FIREFOX / page).is_file() for page in pages)
    assert "webRequest" not in manifest["permissions"] and "webRequestBlocking" in manifest["optional_permissions"]
    # (la lista de sitios que quedan para Firefox se guarda en storage.local)
    assert "storage" in manifest["permissions"]
    # (los manifiestos del RPM y del .deb nombran el mismo programa que el módulo)
    template = json.loads((ROOT / "packaging" / "firefox" / f"{bridge.NAME}.json.in").read_text())
    assert template == bridge.manifest("@HOST@")


def test_an_address_the_window_downloads_or_firefox(pdf, monkeypatch):
    """{"url": …}: a PDF anyone can get goes to the window (which downloads it); a login page, or a site not
    reached from here, is left to Firefox (fallback); anything that isn't a web address is refused."""
    import http.server
    import threading

    data = pdf.read_bytes()

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/members/"):  # (as TUGboat's members' PDFs: HTTP authentication)
                self.send_response(401)
                self.send_header("WWW-Authenticate", 'Basic realm="members"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body, kind = (data, "application/pdf") if self.path == "/paper.pdf" else (
                b"<!DOCTYPE html><html>Log in</html>", "text/html")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    opened = []
    monkeypatch.setattr(bridge, "open_in_window", opened.append)
    try:
        assert bridge.answer({"url": f"{site}/paper.pdf"}) == {"ok": True} and opened == [f"{site}/paper.pdf"]
        assert bridge.answer({"url": f"{site}/article"}) == {"ok": False, "fallback": True, "reason": "login"}
        assert bridge.answer({"url": f"{site}/members/x.pdf"}) == {"ok": False, "fallback": True, "reason": "login"}
        assert bridge.answer({"url": "http://127.0.0.1:9/x.pdf"}) == {"ok": False, "fallback": True,
                                                                     "reason": "unreachable"}
        for wrong in ({"url": "file:///etc/passwd"}, {"url": "--help"}, {"url": 3}, {"url": f"{site}/a", "x": 1}):
            reply = bridge.answer(wrong)
            assert reply["ok"] is False and "fallback" not in reply, wrong
        assert len(opened) == 1
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
def test_which_answers_are_pdfs(tmp_path):
    """isPdf, in background.js (the option "Open every PDF"), run by node with a stand-in browser object."""
    harness = tmp_path / "run.js"
    harness.write_text("""
const stub = () => new Proxy(function () {}, {get: (t, k) => k === "then" ? undefined : stub(),
                                               apply: () => stub()});
globalThis.browser = stub();
const fs = require("fs");
eval(fs.readFileSync(process.argv[2], "utf8") + "; globalThis.isPdf = isPdf;");
const cases = JSON.parse(process.argv[3]);
console.log(JSON.stringify(cases.map(([url, headers]) => isPdf({url, responseHeaders: Object.entries(headers)
    .map(([name, value]) => ({name, value}))}))));
""")
    cases = [
        ["https://a.org/x", {"Content-Type": "application/pdf"}],
        ["https://a.org/x", {"content-type": "application/pdf; charset=binary"}],
        ["https://a.org/paper.PDF", {"Content-Type": "application/octet-stream"}],
        ["https://a.org/get?id=3", {"Content-Type": "application/octet-stream",
                                    "Content-Disposition": 'attachment; filename="tb147.pdf"'}],
        ["https://a.org/page.pdf", {"Content-Type": "text/html"}],
        ["https://a.org/get?id=3", {"Content-Type": "application/octet-stream"}],
        ["https://a.org/x", {"Content-Type": "application/octet-stream",
                             "Content-Disposition": 'attachment; filename="notes.pdf.zip"'}],
    ]
    done = subprocess.run(["node", str(harness), str(FIREFOX / "background.js"), json.dumps(cases)],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [True, True, True, True, False, False, False]


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
def test_the_sites_left_to_firefox(tmp_path):
    """isLeftToFirefox, in background.js: the list of the options page («*microsoft*», a domain, a whole address)."""
    harness = tmp_path / "run.js"
    harness.write_text("""
const stub = () => new Proxy(function () {}, {get: (t, k) => k === "then" ? undefined : stub(),
                                               apply: () => stub()});
globalThis.browser = stub();
const fs = require("fs");
eval(fs.readFileSync(process.argv[2], "utf8") + "; globalThis.isLeftToFirefox = isLeftToFirefox;");
const cases = JSON.parse(process.argv[3]);
console.log(JSON.stringify(cases.map(([url, list]) => isLeftToFirefox(url, list))));
""")
    listed = "*microsoft*\n  Example.ORG \n# a note\n\nhttps://tug.org:443/TUGboat/x.pdf\nfiles.*.net"
    cases = [
        ["https://download.microsoft.com/md5/x.pdf", listed],
        ["https://www.example.org/a.pdf", listed],
        ["https://example.org/a.pdf", listed],
        ["https://tug.org/a.pdf", listed],
        ["https://files.cdn.net/a.pdf", listed],
        # (no son de la lista: otro dominio que acaba igual, el nombre en la ruta, la consulta)
        ["https://notexample.org/a.pdf", listed],
        ["https://arxiv.org/microsoft.pdf", listed],
        ["https://arxiv.org/a.pdf?site=example.org", listed],
        ["https://files.net/a.pdf", listed],
        ["https://download.microsoft.com/x.pdf", ""],
        [None, listed],
    ]
    done = subprocess.run(["node", str(harness), str(FIREFOX / "background.js"), json.dumps(cases)],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [True, True, True, True, True, False, False, False, False, False, False]


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
def test_the_wait_before_opening(tmp_path):
    """The seconds of waiting (options.html), in background.js: whole, from 0 to 60, anything else 0; with them,
    a PDF goes first to the countdown page (opened.html?by=wait), which asks for it at the end (openNow)."""
    harness = tmp_path / "run.js"
    harness.write_text("""
const stub = () => new Proxy(function () {}, {get: (t, k) => k === "then" ? undefined : stub(),
                                               apply: () => stub()});
globalThis.browser = stub();
const fs = require("fs");
eval(fs.readFileSync(process.argv[2], "utf8") + "; globalThis.waitOf = waitOf; globalThis.openedPage = openedPage;");
globalThis.browser = {runtime: {getURL: (path) => "moz-extension://x/" + path}};
const cases = JSON.parse(process.argv[3]);
console.log(JSON.stringify({waits: cases.map(waitOf), page: openedPage("https://a.org/x.pdf", "wait", 5),
                            plain: openedPage("https://a.org/x.pdf", "window")}));
""")
    cases = [0, 5, "7", 2.6, -3, 600, "abc", None, ""]
    done = subprocess.run(["node", str(harness), str(FIREFOX / "background.js"), json.dumps(cases)],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    assert found["waits"] == [0, 5, 7, 3, 0, 60, 0, 0, 0]
    # (la página recibe solo una ficha; la dirección y los segundos se quedan en el script de fondo)
    assert re.fullmatch(r"moz-extension://x/opened\.html\?token=[0-9a-f-]{36}", found["page"])
    assert "a.org" not in found["page"] and "seconds" not in found["plain"]
    # (la página de la cuenta atrás tiene su botón, y la de opciones su campo de segundos)
    assert 'id="now"' in (FIREFOX / "opened.html").read_text()
    assert 'id="wait"' in (FIREFOX / "options.html").read_text()
    assert "openNow" in (FIREFOX / "opened.js").read_text() and "openNow" in (FIREFOX / "background.js").read_text()


def test_the_window_keeps_the_options_of_python():
    """The RPM runs the bridge with python3 -sP: the window it starts keeps -sP, or Python would also read
    ~/.local, where a PySide6 from pip --user can abort it (a shiboken6 of another version)."""
    code = "from py_pdftools.core import bridge; print(bridge.window_command('x.pdf'))"
    for options, expected in (([], ["-P"]), (["-s"], ["-P", "-s"]), (["-sP"], ["-sP"])):
        done = subprocess.run([sys.executable, *options, "-c", code], capture_output=True, text=True, timeout=60,
                              cwd=ROOT)
        assert done.returncode == 0, done.stderr
        assert done.stdout.strip() == str([sys.executable, *expected, "-m", "py_pdftools.gui", "x.pdf"])
