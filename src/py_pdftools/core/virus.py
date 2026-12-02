"""El examen de un archivo con ClamAV antes de abrirlo (los PDF bajados de la web, si Configuración > Documentos lo
pide): clamdscan si el servicio de ClamAV corre (rápido: su base ya está cargada), si no clamscan (carga la base
cada vez: unos segundos). Tres resultados: limpio, infectado (con el nombre de lo hallado) o no examinado (sin
ClamAV, o un error suyo), que nunca se toma por limpio."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from . import programs
from .interface import tr

TIMEOUT = 600  # seconds: clamscan loads its whole database first


class ScanError(Exception):
    """The file could not be scanned (no ClamAV, or ClamAV failed): it is not taken as clean."""


def _run(command: list[str], path: Path) -> tuple[int, str]:
    try:
        done = subprocess.run([*command, "--no-summary", str(path)], capture_output=True, text=True,
                              timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ScanError(tr("ClamAV took more than {seconds} s", seconds=TIMEOUT)) from None
    except OSError as e:
        raise ScanError(str(e)) from None
    return done.returncode, (done.stdout + done.stderr).strip()


def scan(path: str) -> str | None:
    """What ClamAV found in the file at PATH (its name, e.g. 'Pdf.Exploit.CVE_2018_4993-1'), or None if it is
    clean. ScanError if it could not be scanned."""
    target = Path(path)
    tried = []
    # El servicio primero (--fdpass: el servicio, otro usuario, lee el archivo por el descriptor que se le pasa)
    daemon = shutil.which("clamdscan")
    if daemon:
        code, said = _run([daemon, "--fdpass"], target)
        if code in (0, 1):
            return _found(code, said)
        tried.append(said)  # (2: the service doesn't run, or failed: clamscan, by itself)
    scanner = programs.find("clamscan")
    if scanner is None:
        if tried:
            raise ScanError(tried[-1])
        raise ScanError(tr("ClamAV is not installed (on Fedora: sudo dnf install clamav clamav-update, then "
                           "sudo freshclam)"))
    code, said = _run([scanner], target)
    if code in (0, 1):
        return _found(code, said)
    raise ScanError(said or tr("clamscan ended with {code}", code=code))


def _found(code: int, said: str) -> str | None:
    """None when clean (0); the name of what was found when infected (1), from 'FILE: NAME FOUND'."""
    if code == 0:
        return None
    for line in said.splitlines():
        if line.endswith(" FOUND"):
            return line.rsplit(":", 1)[-1].removesuffix(" FOUND").strip()
    return tr("a threat")
