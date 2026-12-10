"""SyncTeX: del PDF que hizo LaTeX a la línea de su fuente, y de la línea al PDF, como en Zathura, Sioyek y Skim.

Las dos búsquedas las hace el programa synctex de TeX Live (synctex edit, synctex view), que lee el archivo
.synctex.gz que deja pdflatex, xelatex o lualatex con -synctex=1. Ir a la fuente abre el editor con la orden
de la configuración (Configuración > Documentos), en la que {file} y {line} se cambian por el archivo y la línea.
Del editor al PDF: py-pdftools-gui "documento.pdf#src:LÍNEA:archivo.tex" (o --synctex-forward), que pasa al
programa que ya corre."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

TIMEOUT = 15  # seconds

# Órdenes conocidas de los editores; {file} y {line} se reemplazan (la orden no pasa por una shell)
EDITORS = {
    "code": "code --goto {file}:{line}",
    "codium": "codium --goto {file}:{line}",
    "emacs": "emacsclient --no-wait +{line} {file}",
    "gvim": "gvim --remote-silent +{line} {file}",
    "kate": "kate --line {line} {file}",
    "texstudio": "texstudio --line {line} {file}",
    "texmaker": "texmaker {file} -line {line}",
    "gedit": "gedit +{line} {file}",
}


class SyncTexError(Exception):
    pass


@dataclass(frozen=True)
class Spot:
    """A place in the PDF: the page (from 0) and a box on it, in points from its top left."""
    page: int
    rect: tuple[float, float, float, float]


@dataclass(frozen=True)
class Source:
    """A place in a source file: its path and its line (from 1)."""
    file: Path
    line: int
    column: int = -1


def program() -> str | None:
    from .programs import find

    return find("synctex")


def sync_file(pdf: Path) -> Path | None:
    """The SyncTeX file of PDF (doc.synctex.gz or doc.synctex, beside it), if there is one."""
    for suffix in (".synctex.gz", ".synctex"):
        found = pdf.with_suffix(suffix)
        if found.is_file():
            return found
    return None


def available(pdf: Path | None) -> bool:
    """Whether PDF can be synchronized: the program synctex is there, and its SyncTeX file."""
    return pdf is not None and program() is not None and sync_file(pdf) is not None


def _run(args: list[str], cwd: Path) -> dict[str, list[str]]:
    exe = program()
    if exe is None:
        raise SyncTexError("synctex is not installed (it comes with TeX Live)")
    try:
        done = subprocess.run([exe, *args], capture_output=True, text=True, timeout=TIMEOUT, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SyncTexError(str(e)) from None
    # (cada línea "Clave:valor" entre "SyncTeX result begin" y "end"; algunas claves se repiten, una por caja)
    found: dict[str, list[str]] = {}
    for line in done.stdout.splitlines():
        key, sep, value = line.partition(":")
        if sep and key and " " not in key:
            found.setdefault(key, []).append(value)
    return found


def to_source(pdf: Path, page: int, x: float, y: float) -> Source | None:
    """The source line that made the point (X, Y) of PAGE (from 0) of PDF, in points from the page's top left;
    None if SyncTeX doesn't know."""
    found = _run(["edit", "-o", f"{page + 1}:{x:.2f}:{y:.2f}:{pdf.name}"], pdf.parent)
    try:
        file = found["Input"][0]
        line = int(found["Line"][0])
    except (KeyError, IndexError, ValueError):
        return None
    if line <= 0 or not file:
        return None
    column = int(found.get("Column", ["-1"])[0]) if found.get("Column", [""])[0].lstrip("-").isdigit() else -1
    # (synctex escribe la ruta con "./" en medio: se normaliza)
    path = Path(os.path.normpath(Path(pdf.parent, file)))
    # Only an existing file of this computer goes to the editor: the .synctex.gz may name one of another
    # (//host/share, or /ssh:host:/x.tex, which an editor would reach through the network).
    if _remote(file) or _remote(str(path)) or _TRAMP.match(path.as_posix()[len(path.drive):]) \
            or not path.is_file():
        raise SyncTexError(f"the source file is not there: {file}")
    return Source(path, line, column)


# Una ruta remota de Emacs (TRAMP): /método:máquina:/ruta, que emacsclient abriría por la red.
_TRAMP = re.compile(r"/[^/|:][^/|]*:")


def _remote(name: str) -> bool:
    """Whether NAME starts as a path on another computer (two slashes or more, of either kind)."""
    return len(name) - len(name.lstrip("/\\")) >= 2


def to_pdf(pdf: Path, source: Path, line: int, column: int = 0) -> list[Spot]:
    """The boxes of PDF that LINE of the file SOURCE made (the first page found first); [] if none."""
    found = _run(["view", "-i", f"{line}:{max(column, 0)}:{source}", "-o", pdf.name], pdf.parent)
    spots = []
    keys = ("Page", "h", "v", "W", "H")
    if not all(k in found for k in keys):
        return []
    for page, h, v, w, height in zip(*(found[k] for k in keys)):
        try:
            p, h, v, w, height = int(page), float(h), float(v), float(w), float(height)
        except ValueError:
            continue
        # (h: el borde izquierdo; v: la línea base; H: la altura sobre ella)
        spots.append(Spot(p - 1, (h, v - height, h + w, v)))
    if not spots:
        return []
    first = spots[0].page
    return [s for s in spots if s.page == first]


def editor_command(template: str, source: Source) -> list[str]:
    """The command of TEMPLATE (a known editor's name, or a command with {file} and {line}) for SOURCE."""
    template = EDITORS.get(template.strip(), template.strip())
    if not template:
        raise SyncTexError("no editor is set (Settings > Documents > Editor for SyncTeX)")
    try:
        parts = shlex.split(template, posix=os.name != "nt")
    except ValueError as e:
        raise SyncTexError(str(e)) from None
    # (en Windows, shlex deja las comillas alrededor de una parte: se quitan, o el editor las recibiría)
    parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "'\"" else p for p in parts]
    return [p.replace("{file}", str(source.file)).replace("{line}", str(source.line))
            .replace("{column}", str(max(source.column, 0))) for p in parts]


def open_editor(template: str, source: Source) -> None:
    """SOURCE opened in the editor of TEMPLATE (not waited for)."""
    command = editor_command(template, source)
    if shutil.which(command[0]) is None and not Path(command[0]).is_file():
        raise SyncTexError(f"the editor's program is not there: {command[0]}")
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=os.name != "nt")
    except OSError as e:
        raise SyncTexError(str(e)) from None


def guess_editor() -> str:
    """A known editor that is installed (the first of EDITORS), or ''."""
    return next((name for name in EDITORS if shutil.which(EDITORS[name].split()[0])), "")


PLACE = re.compile(r"src:(\d+)(?::(\d+))?(?::|\s*)(.+)$")


def parse_place(fragment: str) -> tuple[int, int, str] | None:
    """'src:LINE:FILE', 'src:LINE:COLUMN:FILE' or Okular's 'src:LINE FILE' as (line, column, file)."""
    m = PLACE.match(fragment.strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2) or 0), m.group(3).strip()
