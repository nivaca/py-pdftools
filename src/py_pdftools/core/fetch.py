"""Un PDF de la web: la dirección se baja a la carpeta de descargas, con un nombre que diga algo (el que da el
servidor, o el de la dirección), y se comprueba que sea de verdad un PDF (o un libro de los que el programa abre)
antes de abrirlo. Una página web en su lugar (la de un inicio de sesión, casi siempre) se dice, en lugar de abrir
un archivo roto. Corre en un proceso aparte (gui/redact/background.py), que lo puede cancelar."""

from __future__ import annotations

import email.message
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .. import __version__
from . import progress
from .replacing import replace
from .interface import tr

TIMEOUT = 60  # seconds without an answer from the server
# (para probe: la pestaña de Firefox espera la respuesta, así que menos)
PROBE_TIMEOUT = 20
CHUNK = 1 << 16
# (los primeros bytes de un PDF pueden llevar basura antes de %PDF: la norma admite 1024)
HEAD = 1024
# (la dirección pedida, que puede no ser la final tras una redirección: con ella se halla una copia ya bajada)
ASKED = "user.py-pdftools.url"
ORIGIN = "user.xdg.origin.url"  # where it came from, as browsers keep it
LIMIT = 2 << 30  # bytes: more than this is not downloaded (a server that never ends would fill the disk)
NAME_BYTES = 200  # (a name longer than this, in UTF-8, is cut: most file systems take 255)


class FetchError(Exception):
    pass


class _WebOnly(urllib.request.HTTPRedirectHandler):
    """Redirections followed only to http and https: urllib also follows them to ftp, and a page should not send a
    download anywhere else. Nor from https to http (where anyone on the way could change what comes)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_url(newurl):
            raise FetchError(tr("The address sent the download elsewhere: {url}", url=newurl))
        # De una conexión cifrada a otra que no lo es: no.
        if (urllib.parse.urlsplit(req.full_url).scheme == "https"
                and urllib.parse.urlsplit(newurl.strip()).scheme != "https"):
            raise FetchError(tr("The address sent the download elsewhere: {url}", url=newurl))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener() -> urllib.request.OpenerDirector:
    """Only http and https (no file:, ftp: or data:), with redirections kept to them, and the certificates checked
    (urllib checks them by default; the context is given so that it stays so)."""
    import ssl

    return urllib.request.build_opener(_WebOnly(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))


def is_url(text: str) -> bool:
    """Whether TEXT is an address of the web (http or https, with a host)."""
    try:
        parts = urllib.parse.urlsplit(text.strip())
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def _name(url: str, disposition: str | None) -> str:
    """The name to save it as: the one the server gives, else the last part of the address, else download.pdf."""
    name = ""
    if disposition:
        # (email.message entiende filename* con su codificación, RFC 6266)
        header = email.message.Message()
        header["content-disposition"] = disposition
        name = header.get_filename() or ""
    if not name:
        name = urllib.parse.unquote(Path(urllib.parse.urlsplit(url).path).name)
    # Sin carpetas ni caracteres que los sistemas de archivos no admiten
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return _shortened(name) or "download.pdf"


def _shortened(name: str) -> str:
    """NAME cut to NAME_BYTES bytes of UTF-8, keeping its extension (a short one) and whole characters."""
    if len(name.encode("utf-8")) <= NAME_BYTES:
        return name
    suffix = Path(name).suffix
    if len(suffix.encode("utf-8")) > 16:  # (no es una extensión de verdad)
        suffix = ""
    stem = name[: len(name) - len(suffix)] if suffix else name
    room = NAME_BYTES - len(suffix.encode("utf-8"))
    # (errors="ignore": sin el carácter que quedaría partido por la mitad)
    stem = stem.encode("utf-8")[:room].decode("utf-8", errors="ignore").rstrip(" .")
    return stem + suffix


def unique(folder: Path, name: str) -> Path:
    """FOLDER/NAME, or NAME (1), NAME (2)… if it is taken, as browsers do."""
    target = folder / name
    stem, suffix = target.stem, target.suffix
    n = 1
    while target.exists():
        target = folder / f"{stem} ({n}){suffix}"
        n += 1
    return target


def _kind(head: bytes, name: str) -> str:
    """'pdf', 'other' (a book or document the program opens, by its name), or 'page' (a web page)."""
    if b"%PDF-" in head[:HEAD]:
        return "pdf"
    from .formats import openable

    if Path(name).suffix.lower() != ".pdf" and openable(name):
        return "other"
    text = head[:512].lstrip().lower()
    return "page" if text.startswith((b"<!doctype html", b"<html", b"<?xml", b"<head")) else "unknown"


def probe(url: str) -> bool:
    """Whether URL gives a PDF to anyone (no cookies, no login): its first bytes only are asked for (a range, which
    a server may ignore: then reading stops after them). False also when it asks to log in (401, 403); FetchError
    if it can't be reached."""
    if not is_url(url):
        raise FetchError(tr("That is not a web address: {url}", url=url))
    request = urllib.request.Request(url, headers={"User-Agent": f"py-pdftools/{__version__}",
                                                   "Accept": "application/pdf, */*;q=0.5",
                                                   "Range": f"bytes=0-{HEAD - 1}"})
    try:
        with _opener().open(request, timeout=PROBE_TIMEOUT) as answer:
            head = answer.read(HEAD)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):  # (asks to log in: only the browser has the login)
            return False
        raise FetchError(tr("The address answered with an error: {code} {reason}", code=e.code,
                            reason=e.reason)) from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise FetchError(tr("The address could not be reached: {error}", error=getattr(e, "reason", e))) from None
    return b"%PDF-" in head


def download(url: str, folder: str, pdf_only: bool = False) -> str:
    """Download URL into FOLDER and return the path of the file (a PDF, or a book the program opens; only a PDF
    with PDF_ONLY, for addresses that come from elsewhere: the command line, Firefox). Written first to a tmp….pdf
    beside it, removed if the work is cancelled. FetchError says what went wrong."""
    if not is_url(url):
        raise FetchError(tr("That is not a web address: {url}", url=url))
    folder_path = Path(folder)
    folder_path.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": f"py-pdftools/{__version__}",
                                                   "Accept": "application/pdf, */*;q=0.5"})
    try:
        answer = _opener().open(request, timeout=TIMEOUT)
    except urllib.error.HTTPError as e:
        raise FetchError(tr("The address answered with an error: {code} {reason}", code=e.code,
                            reason=e.reason)) from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        raise FetchError(tr("The address could not be reached: {error}", error=reason)) from None
    with answer:
        name = _name(answer.geturl(), answer.headers.get("Content-Disposition"))
        try:
            total = int(answer.headers.get("Content-Length") or 0)
        except ValueError:
            total = 0
        if total > LIMIT:
            raise FetchError(tr("The file is larger than {size} GB: it was not downloaded", size=LIMIT >> 30))
        handle, part = tempfile.mkstemp(prefix="tmp", suffix=".pdf", dir=folder_path)
        done = 0
        head = b""
        try:
            with os.fdopen(handle, "wb") as out:
                while True:
                    chunk = answer.read(CHUNK)
                    if not chunk:
                        break
                    if len(head) < HEAD:
                        head += chunk[: HEAD - len(head)]
                    before, done = done, done + len(chunk)
                    if done > LIMIT:  # (un servidor que no dijo el tamaño, o que mintió)
                        raise OSError(tr("larger than {size} GB", size=LIMIT >> 30))
                    out.write(chunk)
                    # (cuánto lleva, en kilobytes: el diálogo lo muestra como una cuenta y una barra)
                    if total:
                        progress.report(done >> 10, total >> 10, tr("{done} of {total} KB", done=done >> 10,
                                                                       total=total >> 10))
                    elif before >> 20 != done >> 20:  # (sin el tamaño, un aviso por megabyte: report no los espacia)
                        progress.report(0, 0, tr("{done} KB", done=done >> 10))
        except OSError as e:
            Path(part).unlink(missing_ok=True)
            raise FetchError(tr("The download stopped: {error}", error=e)) from None
    kind = _kind(head, name)
    # Lo que llega de fuera solo se abre si es un PDF: un documento se convertiría en uno.
    if pdf_only and kind == "other":
        kind = "unknown"
    if kind in ("page", "unknown"):
        Path(part).unlink(missing_ok=True)
        if kind == "page":
            raise FetchError(tr("The address gives a web page, not a PDF (perhaps the site asks to log in "
                                "first: then open the PDF in the browser and save it)"))
        raise FetchError(tr("The address doesn't give a PDF"))
    if kind == "pdf" and Path(name).suffix.lower() != ".pdf":
        name += ".pdf"  # (un PDF sin la extensión: download.php, o una dirección que no la lleva)
    try:
        target = unique(folder_path, name)
        # Los permisos de un archivo nuevo, no los 0600 de mkstemp
        replace(part, target)
    except OSError as e:
        # (un nombre que el sistema de archivos no admite, o la carpeta que ya no se puede escribir)
        Path(part).unlink(missing_ok=True)
        raise FetchError(tr("The download stopped: {error}", error=e)) from None
    # De dónde vino, como lo guardan los navegadores (un atributo del archivo; donde no se puede, nada)
    for key, value in ((ORIGIN, answer.geturl()), (ASKED, url)):
        try:
            os.setxattr(target, key, value.encode())
        except (AttributeError, OSError):
            pass
    return str(target)


def already(url: str, folder: str) -> Path | None:
    """The newest file in FOLDER downloaded from URL (the address asked for, or the one it ended at), by the
    attributes download leaves; None if there is none, or the file system keeps no attributes."""
    if not hasattr(os, "getxattr"):
        return None
    wanted = url.strip().encode()
    found = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return None
    for entry in entries:
        if not entry.is_file() or entry.name.startswith("tmp"):  # (tmp…: a download still under way)
            continue
        for key in (ASKED, ORIGIN):
            try:
                if os.getxattr(entry.path, key) == wanted:
                    found.append((entry.stat().st_mtime, Path(entry.path)))
                    break
            except OSError:
                continue
    return max(found)[1] if found else None
