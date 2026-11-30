"""Una fórmula de LaTeX como sello, como la herramienta de LaTeX de Xournal++: el texto (con o sin $) se compone
con LuaLaTeX, o pdflatex si no está, en la clase standalone, con amsmath y amssymb y en el color del sello; de la
página que sale se toma solo lo dibujado, sobre fondo transparente, como los sellos propios (mystamps.py). El
texto de LaTeX queda en la anotación (su contenido), para volver a hacerla."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import pymupdf

from ..core.interface import tr

ENGINES = ("lualatex", "pdflatex", "xelatex")
TIMEOUT = 60  # seconds
DPI = 300  # (the picture of the formula: sharp when zoomed in)
TEMPLATE = r"""\documentclass[border=1pt,varwidth=30cm]{standalone}
\usepackage{amsmath,amssymb}
\usepackage{xcolor}
\begin{document}
\color[HTML]{%(colour)s}%(body)s
\end{document}
"""


class FormulaError(Exception):
    pass


def engine() -> str | None:
    from ..core.programs import find

    # (el camino del programa: el de Configuración > Programas, o el del PATH)
    return next((path for e in ENGINES if (path := find(e))), None)


def available() -> bool:
    return engine() is not None


def body(source: str) -> str:
    """SOURCE ready for the page: as it is if it has its own $ or environments, else in display maths."""
    text = source.strip()
    if "$" in text or "\\begin{" in text or "\\[" in text:
        return text
    return f"$\\displaystyle {text}$"


def _error(log: str) -> str:
    """The first error of LaTeX's LOG, in one line ('! Undefined control sequence. l.5 \\fracc')."""
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("!"):
            where = next((l.strip() for l in lines[i + 1:i + 8] if l.startswith("l.")), "")
            return (line[1:].strip() + (" " + where if where else "")).strip()
    return tr("LaTeX made no page")


def render(source: str, colour: str = "#000000") -> tuple[bytes, tuple[float, float]]:
    """The formula SOURCE in COLOUR, as a PNG with a transparent background, and its size in points."""
    if not source.strip():
        raise FormulaError(tr("The formula is empty"))
    exe = engine()
    if exe is None:
        raise FormulaError(tr("A formula needs LaTeX (lualatex or pdflatex): TeX Live is not installed"))
    hexed = colour.lstrip("#").upper()[:6].ljust(6, "0")
    with tempfile.TemporaryDirectory(prefix="py-pdftools-formula-") as folder:
        tex = Path(folder) / "formula.tex"
        tex.write_text(TEMPLATE % {"colour": hexed, "body": body(source)}, encoding="utf-8")
        try:
            subprocess.run([exe, "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", tex.name],
                           cwd=folder, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise FormulaError(tr("LaTeX took too long")) from None
        except OSError as e:
            raise FormulaError(str(e)) from None
        pdf = tex.with_suffix(".pdf")
        if not pdf.is_file():
            log = tex.with_suffix(".log")
            raise FormulaError(_error(log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""))
        from .mystamps import painted

        with pymupdf.open(pdf) as doc:
            page = doc[0]
            drawn = painted(page) or page.rect
            pix = page.get_pixmap(dpi=DPI, alpha=True, clip=drawn)
            return pix.tobytes("png"), (drawn.width, drawn.height)
