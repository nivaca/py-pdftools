"""Una copia sin cifrar de un PDF protegido, para dársela a otro programa (pdf2iso, Ghostscript, k2pdfopt) sin
ponerle la contraseña en la línea de comandos, donde cualquier usuario del computador la vería (ps, /proc). La
copia la descifra pikepdf aquí mismo, en una carpeta temporal solo del usuario (0700) y en un archivo 0600, y
se borra al terminar, pase lo que pase."""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pikepdf


@contextlib.contextmanager
def plain(source: Path | str, password: str = "", prefix: str = "py-pdftools-plain-") -> Iterator[Path]:
    """SOURCE itself if it needs no PASSWORD (none given, or it isn't encrypted); else a copy without its
    encryption, in a private temporary folder removed at the end. Raises pikepdf.PdfError (PasswordError
    with a wrong password) and OSError."""
    if not password:
        yield Path(source)
        return
    # mkdtemp hace la carpeta con 0700: nadie más puede entrar en ella
    with tempfile.TemporaryDirectory(prefix=prefix) as folder:
        with pikepdf.open(source, password=password) as pdf:
            if not pdf.is_encrypted:
                # (nada que descifrar: el original sirve)
                copy = None
            else:
                copy = Path(folder) / "plain.pdf"
                # The file made 0600 before anything is written in it
                fd = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
                with os.fdopen(fd, "wb") as out:
                    pdf.save(out, encryption=False)
        yield Path(source) if copy is None else copy
