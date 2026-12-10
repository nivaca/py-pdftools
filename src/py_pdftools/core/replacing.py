"""Reemplazar un archivo por otro ya escrito (os.replace), también en Windows, donde falla con
PermissionError mientras otro proceso tiene abierto el archivo de destino: el antivirus, el indexador o los
procesos que dibujan las páginas, que lo leen un momento después de abrir el documento. Se reintenta unos
instantes antes de dar el error; en Linux y macOS, os.replace no falla por eso.

Antes de reemplazar, el archivo nuevo recibe los permisos del que reemplaza (o, si no había ninguno, los de
cualquier archivo nuevo: 0666 menos la umask). El temporal de mkstemp nace con 0600, y MuPDF lo vuelve a crear
con 0666 menos la umask: sin esto, guardar cambiaba los permisos del documento."""

from __future__ import annotations

import os
import stat
import sys
import threading
import time

TRIES = 20  # (unos dos segundos en total)
PAUSE = 0.1  # seconds between tries


_umask_lock = threading.Lock()


def umask() -> int:
    """The process's umask, without changing it for long."""
    # En Linux se lee de /proc, sin tocarla: otro hilo podría crear un archivo justo entonces
    try:
        with open("/proc/self/status", encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith("Umask:"):
                    return int(line.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    # Elsewhere (macOS): set and set back at once
    with _umask_lock:
        mask = os.umask(0o077)
        os.umask(mask)
    return mask


def keep_mode(source, target) -> None:
    """SOURCE given the permissions of TARGET, or those of a new file (0666 without the umask) if there is no
    TARGET yet. Nothing on Windows (it has only the read-only flag), nor where chmod can't be done."""
    if sys.platform == "win32":
        return
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode)
    except FileNotFoundError:
        mode = 0o666 & ~umask()
    except OSError:
        return
    try:
        os.chmod(source, mode)
    except OSError:
        pass  # (un sistema de archivos sin permisos: se queda como está)


def replace(source, target, keep: bool = True) -> None:
    """os.replace(SOURCE, TARGET), tried again for a moment on Windows if TARGET is held by another process.
    KEEP: SOURCE (a temporary file) takes the permissions of TARGET first (see keep_mode); False to move a
    file with its own (a renaming)."""
    if keep:
        keep_mode(source, target)
    for attempt in range(TRIES):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            # Solo en Windows tiene sentido esperar: en los demás sistemas es un permiso de verdad
            if sys.platform != "win32" or attempt == TRIES - 1:
                raise
            time.sleep(PAUSE)
