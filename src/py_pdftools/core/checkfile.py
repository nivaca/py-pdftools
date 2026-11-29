"""Revisar si un PDF está dañado y hacer una copia reparada. MuPDF repara sin decir nada una tabla de
referencias rota al abrir el archivo (is_repaired), y lo que se cambie en él puede salir mal; qpdf, por medio de
pikepdf, revisa su estructura (como «qpdf --check») y lo escribe de nuevo, con la tabla rehecha. Si qpdf no puede
abrirlo, lo intenta MuPDF, que guarda lo que pudo leer (sin el filtro de contenido)."""

from __future__ import annotations

import dataclasses
import os
import tempfile
from pathlib import Path

import pikepdf
import pymupdf

from ..core.interface import tr
from ..core.replacing import replace


class CheckError(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Report:
    problems: tuple[str, ...]  # what qpdf (and MuPDF) found, as they say it
    repaired: bool  # whether MuPDF had to repair the file to open it
    readable: bool  # whether it can be opened at all

    @property
    def damaged(self) -> bool:
        return self.repaired or bool(self.problems) or not self.readable


def _clean(text: str, path: Path) -> str:
    # (qpdf empieza cada aviso con «WARNING: archivo:»; el nombre ya se sabe)
    text = str(text).strip()
    for head in ("WARNING: ", "ERROR: "):
        if text.startswith(head):
            text = text[len(head):]
    name = str(path) + ":"
    return text[len(name):].strip() if text.startswith(name) else text.replace(str(path), path.name)


def mupdf_repaired(path: Path, password: str = "") -> bool | None:
    """Whether MuPDF had to repair the file at PATH to open it (None if it can't open it)."""
    try:
        with pymupdf.open(path) as doc:
            if doc.needs_pass:
                doc.authenticate(password)
            return bool(doc.is_repaired)
    except (pymupdf.FileNotFoundError, pymupdf.FileDataError, RuntimeError):
        return None


def check(path: Path, password: str = "") -> Report:
    """What is wrong with the structure of the PDF at PATH."""
    if not Path(path).exists():
        raise CheckError(tr("{path} not found", path=path))
    repaired = mupdf_repaired(path, password)
    problems: list[str] = []
    readable = repaired is not None
    try:
        with pikepdf.open(path, password=password) as pdf:
            problems = [_clean(p, Path(path)) for p in pdf.check_pdf_syntax()]
            problems += [_clean(w, Path(path)) for w in pdf.get_warnings()]
            readable = True
    except pikepdf.PasswordError:
        raise CheckError(tr("{path} is protected by a password", path=path)) from None
    except (pikepdf.PdfError, OSError) as e:
        problems.append(_clean(e, Path(path)))
    # (sin repetir el mismo aviso)
    return Report(tuple(dict.fromkeys(problems)), bool(repaired), readable)


def repair(source: Path, target: Path, password: str = "") -> None:
    """SOURCE written again as TARGET (which may be SOURCE), its structure rebuilt: by qpdf, or by MuPDF if qpdf
    can't read it; its protection kept."""
    fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=Path(target).parent)
    os.close(fd)
    try:
        try:
            with pikepdf.open(source, password=password) as pdf:
                pdf.save(tmp, encryption=True if pdf.is_encrypted else None)
        except pikepdf.PasswordError:
            raise CheckError(tr("{path} is protected by a password", path=source)) from None
        except (pikepdf.PdfError, OSError):
            # Lo que MuPDF pudo leer, sin pasar por su filtro de contenido (garbage solo quita lo que sobra)
            try:
                with pymupdf.open(source) as doc:
                    if doc.needs_pass and not doc.authenticate(password):
                        raise CheckError(tr("{path} is protected by a password", path=source))
                    doc.save(tmp, garbage=1)
            except (pymupdf.FileNotFoundError, pymupdf.FileDataError, RuntimeError) as e:
                raise CheckError(tr("{path} cannot be repaired: {error}", path=source, error=e)) from None
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    replace(tmp, target)
