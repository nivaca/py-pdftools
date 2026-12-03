"""Los programas de fuera que el programa usa (LaTeX, Pandoc, Tesseract, Ghostscript...): dónde está cada uno. Se
busca primero el que se fijó en Configuración > Programas (una ruta, si se quiere otro que el del PATH), y si no,
los nombres de siempre en el PATH (que core/searchpath.py completa con lo que añade el intérprete de órdenes). La
revisión de la configuración dice, de cada uno, dónde se halló."""

from __future__ import annotations

import os
import shutil
import sys

from . import config
from .interface import N_

SETTING = "programs"  # (a table of the configuration: id = path)

# id: (name shown, the names of its command, what it is for)
PROGRAMS: dict[str, tuple[str, tuple[str, ...], str]] = {
    "lualatex": ("LuaLaTeX", ("lualatex",), N_("formula stamps, PDFs made by Pandoc")),
    "xelatex": ("XeLaTeX", ("xelatex",), N_("formula stamps, PDFs made by Pandoc")),
    "pdflatex": ("pdfLaTeX", ("pdflatex",), N_("formula stamps")),
    "typst": ("Typst", ("typst",), N_("PDFs made by Pandoc")),
    "pandoc": ("Pandoc", ("pandoc",), N_("documents exported, PDFs made of documents")),
    "tesseract": ("Tesseract", ("tesseract",), N_("OCR")),
    "ghostscript": ("Ghostscript", ("gswin64c", "gswin32c", "gs") if os.name == "nt" else ("gs",),
                    N_("copies as PDF/A and PDF/X")),
    "verapdf": ("veraPDF", ("verapdf",), N_("checking PDF/A copies")),
    "pdftoppm": ("pdftoppm (Poppler)", ("pdftoppm",), N_("the drawing engine Poppler")),
    "ddjvu": ("ddjvu (DjVuLibre)", ("ddjvu",), N_("opening DjVu books")),
    "scanimage": ("scanimage (SANE)", ("scanimage",), N_("scanning")),
    "synctex": ("synctex", ("synctex",), N_("going from the PDF to the LaTeX source")),
    "k2pdfopt": ("k2pdfopt", ("k2pdfopt",), N_("scanned books set again for small screens")),
    "clamscan": ("ClamAV (clamscan)", ("clamscan",), N_("scanning PDFs from the web before they open")),
}
LATEX = ("lualatex", "xelatex", "pdflatex")


def chosen() -> dict[str, str]:
    """The paths set in Settings > Programs: {id: path}."""
    value = config.get(SETTING)
    if not isinstance(value, dict):
        return {}
    return {str(k): str(v) for k, v in value.items() if isinstance(v, str) and v.strip()}


def _runs(path: str) -> bool:
    # (en Windows todo archivo vale como ejecutable: basta con que exista)
    return os.path.isfile(path) and (sys.platform == "win32" or os.access(path, os.X_OK))


def find(ident: str) -> str | None:
    """Where the program IDENT is: the path set in Settings (if it is there), else the first of its names in the
    PATH; None if neither."""
    given = chosen().get(ident, "")
    if given:
        path = os.path.expanduser(given)
        if _runs(path):
            return path
        found = shutil.which(given)  # (a name, not a path: looked for in the PATH)
        if found:
            return found
    names = PROGRAMS[ident][1] if ident in PROGRAMS else (ident,)
    return next((p for p in map(shutil.which, names) if p), None)


def given_but_missing(ident: str) -> str:
    """The path set in Settings for IDENT if there is no program there ('' if none was set or it is there)."""
    given = chosen().get(ident, "")
    if not given or _runs(os.path.expanduser(given)) or shutil.which(given):
        return ""
    return given


def save(paths: dict[str, str]) -> None:
    """PATHS ({id: path}; empty: the one of the PATH) kept in the configuration, and the programs looked for
    again."""
    kept = {k: v.strip() for k, v in paths.items() if k in PROGRAMS and v.strip()}
    config.set(SETTING, kept or None)
    forget()


def forget() -> None:
    """The programs found before, forgotten (some lookups are kept for speed): the next use looks again."""
    from . import ocr, pandoc

    for function in (pandoc.program, pandoc.engine, pandoc.version, ocr.program):
        clear = getattr(function, "cache_clear", None)
        if clear is not None:
            clear()
    try:
        from . import backends

        backends._pdftoppm.cache_clear()
    except AttributeError:
        pass


# (Flatpak pone este archivo en cada caja, y FLATPAK_ID en el entorno)
FLATPAK_INFO = "/.flatpak-info"


def flatpak() -> str:
    """The id of the Flatpak this program runs in ('' outside one)."""
    if sys.platform.startswith("linux") and os.path.isfile(FLATPAK_INFO):
        return os.environ.get("FLATPAK_ID", "")
    return ""


def flatpak_run(command: str = "") -> list[str]:
    """How the host starts this Flatpak: flatpak run, with another of its commands if COMMAND is given."""
    return ["flatpak", "run"] + ([f"--command={command}"] if command else []) + [flatpak()]


def python() -> list[str]:
    """This Python, with the options it was started with that keep other packages out: the RPM runs python3 -sP,
    and a Python started from it without -s also reads ~/.local, where a PySide6 from pip --user may be (a
    shiboken6 6.12 beside the system's PySide6 6.11 aborts at once)."""
    # Las opciones que importan para lo que se importa: -I lo incluye todo; si no, -s, -P y -E una a una
    if sys.flags.isolated:
        return [sys.executable, "-I"]
    options = "".join(flag for flag, on in (("s", sys.flags.no_user_site), ("P", sys.flags.safe_path),
                                            ("E", sys.flags.ignore_environment)) if on)
    return [sys.executable] + ([f"-{options}"] if options else [])
