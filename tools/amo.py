#!/usr/bin/env python3
"""La firma de Mozilla para la extensión de Firefox (firefox/, empaquetada por tools/bundle-firefox.py): el .xpi se
manda a addons.mozilla.org (AMO) por su API (v5) como versión sin listar (no aparece en el catálogo: se publica
con cada versión del programa), se espera a que AMO lo revise y lo firme, y se baja firmado. Firefox, en sus
versiones de siempre, solo instala extensiones así firmadas.

    uv run python tools/amo.py sign build/firefox/py-pdftools-firefox-1.43.0.xpi --output build/release/…xpi
    uv run python tools/amo.py check-keys

Las claves de la API (https://addons.mozilla.org/developers/addon/api/key/) se leen de $AMO_JWT_ISSUER y
$AMO_JWT_SECRET o, si no, del llavero del escritorio (en KDE, KWallet), donde se guardan con:

    secret-tool store --label="addons.mozilla.org API issuer" service addons.mozilla.org key jwt-issuer
    secret-tool store --label="addons.mozilla.org API secret" service addons.mozilla.org key jwt-secret

Nunca se escriben en un archivo ni se muestran. Si AMO ya tiene esa versión (una versión publicada a medias
que se repite), se baja la que firmó entonces."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from pathlib import Path

API = os.environ.get("AMO_API", "https://addons.mozilla.org/api/v5/")  # (the tests point it elsewhere)
SERVICE = "addons.mozilla.org"  # the keyring entries: service addons.mozilla.org key jwt-issuer / jwt-secret
WAIT = 15 * 60  # seconds: AMO's review of an unlisted version takes from seconds to a few minutes
EVERY = 5  # seconds between two questions to AMO
TIMEOUT = 120


class Failed(Exception):
    pass


# --- Las claves ---

def _keyring(key: str) -> str | None:
    if not shutil.which("secret-tool"):
        return None
    try:
        done = subprocess.run(["secret-tool", "lookup", "service", SERVICE, "key", key], capture_output=True,
                              text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip() or None


def keys() -> tuple[str, str]:
    """(issuer, secret): from the environment, else the keyring. Failed says how to keep them."""
    issuer = os.environ.get("AMO_JWT_ISSUER") or _keyring("jwt-issuer")
    secret = os.environ.get("AMO_JWT_SECRET") or _keyring("jwt-secret")
    if not issuer or not secret:
        missing = " and ".join(n for n, v in (("the issuer", issuer), ("the secret", secret)) if not v)
        raise Failed(f"{missing} of the addons.mozilla.org API key not found ($AMO_JWT_ISSUER, $AMO_JWT_SECRET, "
                     f"or the keyring); make them at https://addons.mozilla.org/developers/addon/api/key/ and keep "
                     f'them with: secret-tool store --label="addons.mozilla.org API issuer" service {SERVICE} key '
                     f'jwt-issuer (and the same with "secret" and jwt-secret)')
    # (una clave copiada con un espacio o con el «…» de un ejemplo no llegaría bien a la cabecera)
    for name, value in (("issuer", issuer), ("secret", secret)):
        if not value.isascii() or not value.isprintable() or any(c.isspace() for c in value):
            raise Failed(f"the {name} of the addons.mozilla.org API key has spaces or characters that are not ASCII")
    return issuer, secret


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


# Segundos que se atrasa la fecha del token: el reloj de este computador puede ir algo adelantado
SKEW = 60


def token(issuer: str, secret: str, now: float | None = None) -> str:
    """A JWT for one request (HS256, five minutes at most, as AMO asks), made here: no library needed. Dated a
    minute back: AMO refuses a token issued in its future ("JWT iat is invalid"), as from a clock a few seconds
    fast with no NTP."""
    now = int(time.time() if now is None else now)
    issued = now - SKEW
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps({"iss": issuer, "jti": secrets.token_hex(16), "iat": issued, "exp": issued + 240},
                           separators=(",", ":")).encode())
    mac = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(mac)}"


# --- Las peticiones ---

def at_home(url: str, api: str) -> bool:
    """Whether URL may carry the token: https (plain http only on this computer, for the tests) and the same
    host and port as the API."""
    there, home = urllib.parse.urlsplit(url), urllib.parse.urlsplit(api)
    if there.scheme != home.scheme or (there.hostname or "").lower() != (home.hostname or "").lower():
        return False
    try:
        if there.port != home.port:
            return False
    except ValueError:
        return False  # (un puerto que no es un número)
    return there.scheme == "https" or (there.scheme == "http" and there.hostname in ("127.0.0.1", "localhost"))


class _TokenStaysHome(urllib.request.HTTPRedirectHandler):
    """Follows redirects, but drops the Authorization header when one leads away from the API's host."""

    def __init__(self, api: str):
        super().__init__()
        self.api = api

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        # urllib copia las cabeceras a la petición nueva: la del token, solo si sigue en casa
        if new is not None and not at_home(new.full_url, self.api):
            new.remove_header("Authorization")
        return new


class Amo:
    def __init__(self, issuer: str, secret: str, api: str = API):
        self.issuer, self.secret, self.api = issuer, secret, api.rstrip("/") + "/"
        self.opener = urllib.request.build_opener(_TokenStaysHome(self.api))

    def request(self, method: str, path: str, data: bytes | None = None, kind: str | None = None,
                raw: bool = False):
        # (a full URL comes from AMO's answers: the signed file, for one)
        url = path if path.startswith(("https://", "http://")) else self.api + path
        headers = {"Accept": "application/json"}
        # El token va solo al servidor de la API (el archivo firmado también lo pide, y está allí)
        if at_home(url, self.api):
            headers["Authorization"] = f"JWT {token(self.issuer, self.secret)}"
        if kind:
            headers["Content-Type"] = kind
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=TIMEOUT) as answer:
                body = answer.read()
        except urllib.error.HTTPError as e:
            said = e.read().decode("utf-8", "replace")[:2000]
            raise _HttpFailed(e.code, f"{method} {url}: {e.code} {e.reason}: {said}") from None
        except (urllib.error.URLError, OSError) as e:
            raise Failed(f"{method} {url}: {getattr(e, 'reason', e)}") from None
        return body if raw else (json.loads(body) if body else {})

    def json(self, method: str, path: str, payload: dict):
        return self.request(method, path, json.dumps(payload).encode(), "application/json")

    def upload(self, xpi: Path) -> dict:
        """The .xpi sent as an unlisted upload (multipart, made here)."""
        bound = uuid.uuid4().hex
        parts = [f"--{bound}\r\nContent-Disposition: form-data; name=\"channel\"\r\n\r\nunlisted\r\n".encode(),
                 (f"--{bound}\r\nContent-Disposition: form-data; name=\"upload\"; filename=\"{xpi.name}\"\r\n"
                  "Content-Type: application/x-xpinstall\r\n\r\n").encode() + xpi.read_bytes() + b"\r\n",
                 f"--{bound}--\r\n".encode()]
        return self.request("POST", "addons/upload/", b"".join(parts), f"multipart/form-data; boundary={bound}")


class _HttpFailed(Failed):
    def __init__(self, code: int, text: str):
        super().__init__(text)
        self.code = code


def _wait(what: str, ask, done, say=print) -> dict:
    """ASK() until DONE(its answer), every EVERY seconds, WAIT at most."""
    start = time.monotonic()
    while True:
        answer = ask()
        if done(answer):
            return answer
        if time.monotonic() - start > WAIT:
            raise Failed(f"addons.mozilla.org: {what} took more than {WAIT // 60} minutes")
        say(f"  (waiting for addons.mozilla.org: {what})", flush=True)
        time.sleep(EVERY)


def manifest_of(xpi: Path) -> dict:
    with zipfile.ZipFile(xpi) as z:
        return json.loads(z.read("manifest.json"))


def sign(xpi: Path, output: Path, amo: Amo | None = None, say=print) -> Path:
    """XPI signed by Mozilla, written to OUTPUT."""
    manifest = manifest_of(xpi)
    guid = manifest["browser_specific_settings"]["gecko"]["id"]
    version = manifest["version"]
    amo = amo or Amo(*keys())
    # Si AMO ya tiene esta versión (una publicación repetida), se baja la que firmó entonces
    try:
        found = amo.request("GET", f"addons/addon/{guid}/versions/v{version}/")
        say(f"addons.mozilla.org already has {version}: its signed file is downloaded", flush=True)
    except _HttpFailed as e:
        if e.code not in (401, 403, 404):
            raise
        found = None
    if found is None:
        say(f"Sending {xpi.name} to addons.mozilla.org (unlisted)", flush=True)
        sent = amo.upload(xpi)
        checked = _wait("checking the upload", lambda: amo.request("GET", f"addons/upload/{sent['uuid']}/"),
                        lambda a: a.get("processed"), say)
        if not checked.get("valid"):
            messages = [m.get("message", "") for m in (checked.get("validation") or {}).get("messages", [])
                        if m.get("type") == "error"]
            raise Failed("addons.mozilla.org refused the extension: " + ("; ".join(messages) or "not valid"))
        # La primera vez se crea la extensión en AMO; luego, cada versión es una versión nueva de ella
        try:
            amo.request("GET", f"addons/addon/{guid}/")
            found = amo.json("POST", f"addons/addon/{guid}/versions/", {"upload": sent["uuid"]})
        except _HttpFailed as e:
            if e.code not in (401, 403, 404):
                raise
            found = amo.json("POST", "addons/addon/", {"version": {"upload": sent["uuid"]}})["version"]
    found = _wait("signing", lambda: amo.request("GET", f"addons/addon/{guid}/versions/{found['id']}/"),
                  lambda a: (a.get("file") or {}).get("status") == "public" and (a.get("file") or {}).get("url"),
                  say)
    data = amo.request("GET", found["file"]["url"], raw=True)
    # (un .xpi firmado lleva la firma de Mozilla dentro: META-INF/mozilla.rsa)
    output.parent.mkdir(parents=True, exist_ok=True)
    part = output.with_name(output.name + ".part")
    part.write_bytes(data)
    with zipfile.ZipFile(part) as z:
        if not any(n.startswith("META-INF/") and n.endswith(".rsa") for n in z.namelist()):
            part.unlink()
            raise Failed("the file addons.mozilla.org gave is not signed")
    part.replace(output)
    say(f"Signed by Mozilla: {output}", flush=True)
    return output


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tools/amo.py", description="Have Mozilla sign the Firefox extension "
                                "(unlisted on addons.mozilla.org), or check that the API keys are there.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sign", help="send an .xpi, wait for the signature, download the signed file")
    s.add_argument("xpi", type=Path)
    s.add_argument("-o", "--output", type=Path, required=True)
    sub.add_parser("check-keys", help="whether the API keys are found (nothing is shown of them)")
    a = p.parse_args(argv)
    try:
        if a.command == "check-keys":
            keys()
            print("The addons.mozilla.org API keys are there.")
            return 0
        sign(a.xpi, a.output)
    except Failed as e:
        print(f"tools/amo.py: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
