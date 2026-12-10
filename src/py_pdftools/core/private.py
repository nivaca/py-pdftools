"""Carpetas privadas del usuario: las que el programa hace para sí (los adjuntos abiertos, las páginas copiadas,
las imágenes arrastradas, el socket del programa en segundo plano), en la carpeta de caché del usuario o, si no
se puede, en la carpeta temporal del sistema. Antes de usar una se comprueba que sea de verdad una carpeta (no
un enlace), que sea del usuario y que nadie más pueda escribir en ella; si no, no se usa."""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path

APP = "py-pdftools"


def _uid() -> int | None:
    """The user's number (None on Windows, which has no such thing)."""
    return os.getuid() if hasattr(os, "getuid") else None


def cache_base() -> Path:
    """La carpeta del programa en la caché: LOCALAPPDATA en Windows, si no XDG_CACHE_HOME o ~/.cache."""
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / APP
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / APP


def checked(folder: Path, tighten: bool = True) -> bool:
    """Whether FOLDER is safe to keep files in: a real folder (no link), the user's own, that nobody else can
    write in. One of the user's that others can only read is closed to them (mode 0700) if TIGHTEN."""
    uid = _uid()
    try:
        info = os.lstat(folder)
    except OSError:
        return False
    if not stat.S_ISDIR(info.st_mode):  # (un enlace, o un archivo)
        return False
    if uid is None:  # (Windows: la carpeta del perfil ya es solo del usuario)
        return True
    if info.st_uid != uid:
        return False
    # Si otro pudo escribir en ella, ya pudo dejar algo dentro: no se usa
    if info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False
    if tighten and stat.S_IMODE(info.st_mode) != 0o700:
        try:
            os.chmod(folder, 0o700)
        except OSError:
            return False
    return True


def make(folder: Path) -> Path | None:
    """FOLDER, made if missing (mode 0700, its parents as usual) and checked (see checked); None if it is not
    safe or can't be made."""
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.mkdir(mode=0o700, exist_ok=True)
    except OSError:
        return None
    return folder if checked(folder) else None


def temp_root() -> Path | None:
    """The user's own folder in the system's temporary one (py-pdftools-UID), checked; None if it isn't safe
    (another user made it first, say)."""
    uid = _uid()
    name = f"{APP}-{uid}" if uid is not None else f"{APP}-{_user()}"
    return make(Path(tempfile.gettempdir()) / name)


def folder(name: str) -> Path | None:
    """The private folder NAME of the program: in the cache folder, else in the temporary one (see temp_root).
    None if neither is safe: then the caller does without it."""
    found = make(cache_base() / name)
    if found is not None:
        return found
    root = temp_root()
    return make(root / name) if root is not None else None


def write_new(path: Path, data: bytes) -> None:
    """DATA written to PATH, a file that must not exist yet and is no link (mode 0600). OSError if it can't."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def _user() -> str:
    import getpass

    try:
        return getpass.getuser()
    except (OSError, KeyError):
        return "user"
