"""El puente con Firefox: el programa al que la extensión «Abrir en py-pdftools» (carpeta firefox/) manda, por la
mensajería nativa de Firefox, la ruta de un PDF que el navegador ya bajó. Firefox lo arranca, le escribe un mensaje
(cuatro bytes de largo y un JSON) y lee la respuesta. Solo acepta la ruta de un archivo que existe y es de verdad un
PDF, por sus primeros bytes; nunca una orden. O la dirección de un PDF de la web: si el sitio lo da a cualquiera (se
piden solo sus primeros bytes, sin cookies), lo baja la ventana, con su avance; si no (una página de inicio de
sesión, casi siempre), la respuesta lo dice, y la extensión lo baja con Firefox, con las cookies del sitio. Lo examina con ClamAV si Configuración > Documentos lo
pide, como los PDF de Archivo > Abrir un PDF en línea, y lo da a la ventana (al programa que ya corre, si lo hay).

También escribe y quita el manifiesto que le dice a Firefox dónde está este programa, para quien no instaló el RPM o
el .deb (que lo traen para todos): py-pdftools firefox-bridge install."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
from pathlib import Path

from .interface import tr

NAME = "py_pdftools"  # the host's name, as the extension asks for it (only letters, digits, dots and _)
EXTENSION = "py-pdftools-bridge@nivaca.github.io"  # the only extension that may start it
LONGEST = 1 << 16  # bytes: a message longer than this is not a path
HEAD = 1024
LIMIT = 2 << 30  # (as core/fetch.py: nothing larger)


class BridgeError(Exception):
    pass


# --- Los mensajes: cuatro bytes de largo (en el orden de la máquina) y el JSON en UTF-8 ---

def read_message(stream) -> dict | None:
    """The next message on STREAM (bytes), or None at its end."""
    size = stream.read(4)
    if len(size) < 4:
        return None
    (length,) = struct.unpack("=I", size)
    if length > LONGEST:
        raise BridgeError(tr("The message is too long"))
    data = stream.read(length)
    try:
        message = json.loads(data.decode("utf-8"))
    # (RecursionError: listas dentro de listas, miles de veces)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise BridgeError(tr("The message is not JSON")) from None
    return message if isinstance(message, dict) else {}


def write_message(stream, message: dict) -> None:
    data = json.dumps(message).encode("utf-8")
    stream.write(struct.pack("=I", len(data)))
    stream.write(data)
    stream.flush()


# --- Lo que se acepta ---

def checked(message: dict) -> Path:
    """The file MESSAGE asks to open ({"open": "/absolute/path.pdf"}), checked: BridgeError if it is anything else."""
    if set(message) != {"open"} or not isinstance(message["open"], str):
        raise BridgeError(tr("The message asks for nothing this program does"))
    text = message["open"]
    # (una ruta absoluta y nada más: ni opciones, que empiezan por -, ni direcciones)
    if not text or "\0" in text or len(text) > 4096 or not os.path.isabs(text):
        raise BridgeError(tr("Not the path of a file: {path}", path=text[:200]))
    path = Path(text)
    # (la ventana abre por la extensión: un .md con %PDF- dentro se convertiría como documento)
    if path.suffix.lower() != ".pdf":
        raise BridgeError(tr("{name} is not a PDF", name=path.name))
    try:
        if not path.is_file():
            raise BridgeError(tr("There is no such file: {path}", path=text))
        if path.stat().st_size > LIMIT:
            raise BridgeError(tr("The file is larger than {size} GB", size=LIMIT >> 30))
        with path.open("rb") as f:
            head = f.read(HEAD)
    except OSError as e:
        raise BridgeError(str(e)) from None
    # Solo un PDF de verdad, por sus primeros bytes: de Firefox no llega otra cosa que abrir
    if b"%PDF-" not in head:
        raise BridgeError(tr("{name} is not a PDF", name=path.name))
    return path


def _scanned(path: Path) -> None:
    """ClamAV over PATH, if Settings > Documents asks for it: a threat deletes it; a file not scanned is not opened.
    BridgeError says which."""
    from . import config

    if not config.get("scan_downloads"):
        return
    from . import virus

    try:
        found = virus.scan(str(path))
    except virus.ScanError as e:
        raise BridgeError(tr("The file could not be scanned, so it was not opened. It is in {path}\n\n{error}",
                             path=str(path), error=e)) from None
    if found is not None:
        path.unlink(missing_ok=True)
        raise BridgeError(tr("ClamAV found {threat} in the file: it was deleted, not opened.", threat=found))


def window_command(path: Path | str) -> list[str]:
    """How the window is started with PATH (a file, or a web address): the AppImage by its own file (its mount ends
    with this program), else this same Python."""
    appimage = os.environ.get("APPIMAGE")
    if appimage and Path(appimage).is_file():
        return [appimage, str(path)]
    # (con las opciones de este Python: el RPM corre el puente con -sP, y sin -s la ventana leería ~/.local)
    from .programs import python

    return _safe_path(python()) + ["-m", "py_pdftools.gui", str(path)]


def _safe_path(command: list[str]) -> list[str]:
    """COMMAND (a Python and its options) with -P: without it, python -m looks first in the current folder,
    which is Firefox's (Downloads, perhaps), and a json.py there would run."""
    if any(part.startswith("-") and not part.startswith("--") and ("P" in part or "I" in part)
           for part in command[1:]):
        return command
    return [command[0], "-P", *command[1:]]


def open_in_window(path: Path | str) -> None:
    """The window with PATH (a file, or a web address it downloads), apart from this program (which Firefox ends
    once it answers): the one running takes it, else a new one starts."""
    options: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    # (la salida, nunca la de este programa: es la tubería de los mensajes con Firefox)
    # In the home folder, not in Firefox's: what lies there is not imported.
    subprocess.Popen(window_command(path), cwd=Path.home(), **options)  # noqa: S603


def web_address(message: dict) -> str:
    """The web address MESSAGE gives ({"url": "https://…"}), checked: BridgeError if it is anything else."""
    from .fetch import is_url

    url = message.get("url")
    if set(message) != {"url"} or not isinstance(url, str) or len(url) > 8192 or not is_url(url):
        raise BridgeError(tr("The message asks for nothing this program does"))
    # (una dirección que empieza por - no llega: is_url pide http o https, pero se comprueba igual)
    if url.startswith("-"):
        raise BridgeError(tr("The message asks for nothing this program does"))
    return url


def answer_url(message: dict) -> dict:
    """{"ok": true} if the window downloads it; {"ok": false, "fallback": true, "reason": "login" or "unreachable"}
    if the site doesn't give the PDF without the browser, or can't be reached from here (Firefox then downloads it,
    and says why); else {"ok": false, "error": why}."""
    from . import fetch

    try:
        url = web_address(message)
        if not fetch.probe(url):
            return {"ok": False, "fallback": True, "reason": "login"}
        open_in_window(url)
    except BridgeError as e:
        return {"ok": False, "error": str(e)}
    except fetch.FetchError:  # (unreachable from here, perhaps not from the browser: let it try)
        return {"ok": False, "fallback": True, "reason": "unreachable"}
    except OSError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True}


def answer(message: dict) -> dict:
    """What to answer MESSAGE: {"ok": true}, or {"ok": false, "error": why} (see answer_url for an address)."""
    if "url" in message:
        return answer_url(message)
    try:
        path = checked(message)
        _scanned(path)
        open_in_window(path)
    except BridgeError as e:
        return {"ok": False, "error": str(e)}
    except OSError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True}


def host(stdin=None, stdout=None) -> int:
    """The host: each message read, answered (Firefox starts it with the path of its manifest and the extension's
    ID, which are not needed: the manifest allows only this extension)."""
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    while True:
        try:
            message = read_message(stdin)
        except BridgeError as e:
            write_message(stdout, {"ok": False, "error": str(e)})
            return 1
        if message is None:
            return 0
        write_message(stdout, answer(message))


# --- El manifiesto para Firefox ---

def manifest(program: str) -> dict:
    """The manifest of the host, PROGRAM being the file Firefox runs."""
    return {"name": NAME, "description": "py-pdftools: open PDFs from Firefox", "path": program,
            "type": "stdio", "allowed_extensions": [EXTENSION]}


def _user_folder() -> Path:
    """Where Firefox looks for the manifests of the user's hosts."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Mozilla" / "NativeMessagingHosts"
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "py-pdftools" / "firefox"
    return Path.home() / ".mozilla" / "native-messaging-hosts"


def _launcher_text() -> tuple[str, str]:
    """(name, text) of the small program Firefox runs, which starts this module as it runs now."""
    appimage = os.environ.get("APPIMAGE")
    if os.name == "nt":
        # (-P y la carpeta del usuario: nada de la carpeta en que Firefox corre se importa)
        return "firefox-host.bat", (f'@echo off\r\ncd /d "%USERPROFILE%"\r\n'
                                    f'"{sys.executable}" -P -m py_pdftools.core.bridge %*\r\n')
    from .programs import flatpak, flatpak_run

    if flatpak():
        # Firefox lo corre fuera de la caja: entra con flatpak run, con el Python del Flatpak
        command = " ".join(flatpak_run("python3"))
        return "firefox-host", f'#!/bin/sh\nexec {command} -m py_pdftools.core.bridge "$@"\n'
    if appimage:
        # (la AppImage se monta en otra carpeta cada vez: se nombra el archivo, no la carpeta)
        return "firefox-host", f'#!/bin/sh\nexec "{appimage}" --firefox-host "$@"\n'
    from .programs import python

    # Con -P y desde la carpeta del usuario: python -m buscaría antes en la de Firefox.
    command = " ".join(f'"{part}"' for part in _safe_path(python()))
    return "firefox-host", f'#!/bin/sh\ncd "$HOME" || cd /\nexec {command} -m py_pdftools.core.bridge "$@"\n'


def _program_folder() -> Path:
    if os.name == "nt":
        return _user_folder()
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "py-pdftools"


def install() -> Path:
    """The launcher and the manifest of the user's host, written (again); the manifest's path."""
    name, text = _launcher_text()
    folder = _program_folder()
    folder.mkdir(parents=True, exist_ok=True)
    program = folder / name
    program.write_text(text, encoding="utf-8")
    program.chmod(0o755)
    target = _user_folder() / f"{NAME}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest(str(program)), indent=2) + "\n", encoding="utf-8")
    if os.name == "nt":  # (en Windows, Firefox lo halla por el registro)
        import winreg

        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Mozilla\NativeMessagingHosts\{NAME}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(target))
    return target


def uninstall() -> list[Path]:
    """The user's launcher and manifest removed; what was removed."""
    gone = []
    name, _text = _launcher_text()
    for path in (_user_folder() / f"{NAME}.json", _program_folder() / name):
        if path.is_file():
            path.unlink()
            gone.append(path)
    if os.name == "nt":
        import winreg

        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Mozilla\NativeMessagingHosts\{NAME}")
        except OSError:
            pass
    return gone


SYSTEM_FOLDERS = (Path("/usr/lib64/mozilla/native-messaging-hosts"), Path("/usr/lib/mozilla/native-messaging-hosts"),
                  Path("/Library/Application Support/Mozilla/NativeMessagingHosts"))


def installed() -> list[Path]:
    """The manifests of this host that Firefox would find: the user's, and those the RPM or the .deb put."""
    return [p for p in (_user_folder() / f"{NAME}.json", *(f / f"{NAME}.json" for f in SYSTEM_FOLDERS)) if p.is_file()]


if __name__ == "__main__":  # (as Firefox runs it: python -m py_pdftools.core.bridge MANIFEST EXTENSION)
    sys.exit(host())
