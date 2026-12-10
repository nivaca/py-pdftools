"""La firma de la extensión de Firefox en addons.mozilla.org (tools/amo.py), contra un servidor de prueba que hace lo
que hace AMO: comprueba el JWT de cada petición con el secreto, recibe el .xpi, lo «revisa», crea la extensión o una
versión nueva, y da el archivo firmado (con META-INF/mozilla.rsa). Nunca se habla con AMO de verdad."""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.server
import importlib.util
import io
import json
import re
import threading
import time
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ISSUER, SECRET = "user:123:45", "s3cret-for-tests-only"


def load():
    spec = importlib.util.spec_from_file_location("amo_tool", ROOT / "tools" / "amo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def xpi(tmp_path, version="1.0.0") -> Path:
    path = tmp_path / f"ext-{version}.xpi"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.json", json.dumps({"version": version, "browser_specific_settings": {
            "gecko": {"id": "py-pdftools-bridge@nivaca.github.io"}}}))
        z.writestr("background.js", "// test")
    return path


class Amo:
    """The state of the stand-in: the add-on (if made), its versions, the uploads."""

    def __init__(self, valid=True):
        self.valid, self.exists, self.versions, self.uploads, self.seen = valid, False, {}, {}, []


def handler(state: Amo):
    class H(http.server.BaseHTTPRequestHandler):
        def _authorised(self) -> bool:
            head, _, value = (self.headers.get("Authorization") or "").partition(" ")
            parts = value.split(".")
            if head != "JWT" or len(parts) != 3:
                return False
            mac = hmac.new(SECRET.encode(), f"{parts[0]}.{parts[1]}".encode(), hashlib.sha256).digest()
            if base64.urlsafe_b64encode(mac).rstrip(b"=").decode() != parts[2]:
                return False
            body = json.loads(base64.urlsafe_b64decode(parts[1] + "=="))
            return body["iss"] == ISSUER and body["exp"] - body["iat"] <= 300 and body["exp"] > time.time()

        def _send(self, code, payload=None, raw=None):
            data = raw if raw is not None else json.dumps(payload or {}).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            state.seen.append(("GET", self.path))
            if not self._authorised():
                return self._send(401, {"detail": "bad token"})
            if m := re.fullmatch(r"/api/v5/addons/upload/(\w+)/", self.path):
                upload = state.uploads[m[1]]
                return self._send(200, {"uuid": m[1], "processed": True, "valid": state.valid,
                                        "validation": {"messages": [] if state.valid else
                                                       [{"type": "error", "message": "bad manifest"}]}})
            if re.fullmatch(r"/api/v5/addons/addon/[^/]+/", self.path):
                return self._send(200 if state.exists else 404, {})
            if m := re.fullmatch(r"/api/v5/addons/addon/[^/]+/versions/v([^/]+)/", self.path):
                found = next((v for v in state.versions.values() if v["version"] == m[1]), None)
                return self._send(200, found) if found else self._send(404, {})
            if m := re.fullmatch(r"/api/v5/addons/addon/[^/]+/versions/(\d+)/", self.path):
                return self._send(200, state.versions[int(m[1])])
            if m := re.fullmatch(r"/files/(\d+)\.xpi", self.path):
                out = io.BytesIO()
                with zipfile.ZipFile(out, "w") as z:
                    z.writestr("manifest.json", "{}")
                    z.writestr("META-INF/mozilla.rsa", "signed")
                return self._send(200, raw=out.getvalue())
            self._send(404, {})

        def do_POST(self):
            state.seen.append(("POST", self.path))
            if not self._authorised():
                return self._send(401, {"detail": "bad token"})
            data = self.rfile.read(int(self.headers["Content-Length"]))
            port = self.server.server_address[1]

            def version(upload):
                number = len(state.versions) + 1
                v = {"id": number, "version": state.uploads[upload],
                     "file": {"status": "public", "url": f"http://127.0.0.1:{port}/files/{number}.xpi"}}
                state.versions[number] = v
                return v

            if self.path == "/api/v5/addons/upload/":
                assert b'name="channel"\r\n\r\nunlisted' in data
                made = f"u{len(state.uploads)}"
                with zipfile.ZipFile(io.BytesIO(data[data.index(b"PK"):])) as z:
                    state.uploads[made] = json.loads(z.read("manifest.json"))["version"]
                return self._send(201, {"uuid": made, "processed": False})
            payload = json.loads(data)
            if self.path == "/api/v5/addons/addon/":
                state.exists = True
                return self._send(201, {"guid": "x", "version": version(payload["version"]["upload"])})
            if self.path.endswith("/versions/"):
                return self._send(201, version(payload["upload"]))
            self._send(404, {})

        def log_message(self, *args):
            pass

    return H


@pytest.fixture
def amo_server():
    def start(state):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler(state))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}/api/v5/"

    servers = []
    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def test_the_token(monkeypatch):
    amo = load()
    head, body, mac = amo.token(ISSUER, SECRET, now=1000).split(".")
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    assert claims["iss"] == ISSUER
    assert json.loads(base64.urlsafe_b64decode(head + "=="))["alg"] == "HS256"
    # (fechado un minuto atrás, para un reloj algo adelantado; aún vale cuando se envía, y dura menos de 5 min)
    assert claims["iat"] == 1000 - amo.SKEW and 1000 < claims["exp"] and claims["exp"] - claims["iat"] <= 300


def test_keys_from_the_environment_or_said_missing(monkeypatch):
    amo = load()
    monkeypatch.setattr(amo, "_keyring", lambda key: None)
    monkeypatch.delenv("AMO_JWT_ISSUER", raising=False)
    monkeypatch.delenv("AMO_JWT_SECRET", raising=False)
    with pytest.raises(amo.Failed, match="secret-tool store"):
        amo.keys()
    monkeypatch.setenv("AMO_JWT_ISSUER", ISSUER)
    monkeypatch.setenv("AMO_JWT_SECRET", "with space")
    with pytest.raises(amo.Failed, match="spaces"):
        amo.keys()
    monkeypatch.setenv("AMO_JWT_SECRET", SECRET)
    assert amo.keys() == (ISSUER, SECRET)


def test_signed_the_first_time_then_a_new_version_then_again(amo_server, tmp_path, monkeypatch):
    amo = load()
    monkeypatch.setattr(amo, "EVERY", 0)
    state = Amo()
    client = amo.Amo(ISSUER, SECRET, amo_server(state))
    quiet = lambda *a, **k: None  # noqa: E731
    first = amo.sign(xpi(tmp_path, "1.0.0"), tmp_path / "out" / "a.xpi", client, quiet)
    assert ("POST", "/api/v5/addons/addon/") in state.seen  # (the add-on made)
    with zipfile.ZipFile(first) as z:
        assert "META-INF/mozilla.rsa" in z.namelist()
    state.seen.clear()
    amo.sign(xpi(tmp_path, "1.1.0"), tmp_path / "out" / "b.xpi", client, quiet)
    assert ("POST", "/api/v5/addons/addon/py-pdftools-bridge@nivaca.github.io/versions/") in state.seen
    # (la misma versión otra vez: nada se manda, se baja la firmada)
    state.seen.clear()
    amo.sign(xpi(tmp_path, "1.1.0"), tmp_path / "out" / "c.xpi", client, quiet)
    assert not [s for s in state.seen if s[0] == "POST"] and (tmp_path / "out" / "c.xpi").is_file()


def test_refused_and_a_wrong_secret(amo_server, tmp_path, monkeypatch):
    amo = load()
    monkeypatch.setattr(amo, "EVERY", 0)
    url = amo_server(Amo(valid=False))
    with pytest.raises(amo.Failed, match="bad manifest"):
        amo.sign(xpi(tmp_path), tmp_path / "a.xpi", amo.Amo(ISSUER, SECRET, url), lambda *a, **k: None)
    with pytest.raises(amo.Failed, match="401"):
        amo.sign(xpi(tmp_path), tmp_path / "a.xpi", amo.Amo(ISSUER, "wrong", url), lambda *a, **k: None)
    assert not (tmp_path / "a.xpi").exists()


def recorder(seen: list, redirects: dict | None = None):
    """A server that notes (path, Authorization) of each request; REDIRECTS sends some paths elsewhere."""
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization")))
            if redirects and self.path in redirects:
                self.send_response(302)
                self.send_header("Location", redirects[self.path])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            data = b"{}"
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_the_token_goes_only_to_the_api():
    """The JWT goes with the API's requests and redirects that stay on its host; never to a URL of another host
    (given by an answer, or reached by a redirect), nor over plain http to anyone but this computer."""
    amo = load()
    away_seen, home_seen = [], []
    away = recorder(away_seen)
    away_url = f"http://127.0.0.1:{away.server_address[1]}"
    home = recorder(home_seen, {"/api/v5/go/": f"{away_url}/stolen", "/api/v5/stay/": "/api/v5/ok/"})
    try:
        client = amo.Amo(ISSUER, SECRET, f"http://127.0.0.1:{home.server_address[1]}/api/v5/")
        client.request("GET", "stay/")
        assert [p for p, a in home_seen if a and a.startswith("JWT ")] == ["/api/v5/stay/", "/api/v5/ok/"]
        client.request("GET", "go/")
        client.request("GET", f"{away_url}/file.xpi", raw=True)
        assert away_seen == [("/stolen", None), ("/file.xpi", None)]
    finally:
        for server in (away, home):
            server.shutdown()
            server.server_close()
    api = "https://addons.mozilla.org/api/v5/"
    assert amo.at_home("https://addons.mozilla.org/firefox/downloads/file/1/x.xpi", api)
    assert amo.at_home("https://ADDONS.mozilla.org/api/v5/addons/", api)
    for url in ("http://addons.mozilla.org/api/v5/", "https://addons.mozilla.org.evil.example/",
                "https://addons.mozilla.org:8443/", "https://evil.example/?addons.mozilla.org",
                "ftp://addons.mozilla.org/"):
        assert not amo.at_home(url, api), url
    assert not amo.at_home("http://example.org/api/v5/", "http://example.org/api/v5/")  # (plain http, not local)
