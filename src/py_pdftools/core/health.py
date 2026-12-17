"""Revisión de la configuración (Configuración > General > Revisar la configuración): qué tiene py-pdftools
para trabajar y si sus ajustes están bien. Revisa la versión de Python y de las bibliotecas, pyHanko (las
firmas), el archivo de configuración (si se lee, si la carpeta admite escribir, qué valores no valen o no se
conocen), tesseract y los idiomas del OCR, Ghostscript (PDF/A y PDF/X), Pandoc (los documentos), LaTeX (los sellos
de fórmulas), los demás programas de fuera (core/programs.py), los motores que dibujan las páginas y el espacio de la
carpeta temporal.
Cada revisión da un Check: su estado, lo que se revisó, lo que se halló y, si algo falla, qué hacer. La
ventana añade las suyas (los atajos repetidos: véase gui/health_dialog.py)."""

from __future__ import annotations

import dataclasses
import os
import shutil
import sys
import tempfile
from importlib import metadata

from . import config
from .interface import N_, tr

OK, INFO, WARNING, ERROR = "ok", "info", "warning", "error"
STATUS = {OK: N_("Fine"), INFO: N_("Note"), WARNING: N_("Warning"), ERROR: N_("Problem")}
PYTHON = (3, 14)
# (the name shown, the module; the version is the module's own: PySide6 is installed as PySide6_Essentials)
LIBRARIES = (("PyMuPDF", "pymupdf"), ("pikepdf", "pikepdf"), ("reportlab", "reportlab"), ("PySide6", "PySide6"))
TEMP_FREE = 1 << 30  # (menos de 1 GB libre en la carpeta temporal: los documentos grandes no caben)


@dataclasses.dataclass(frozen=True)
class Check:
    status: str  # OK, INFO, WARNING or ERROR
    title: str  # what was checked
    detail: str  # what was found
    fix: str = ""  # what to do about it, if anything


def worst(checks: list[Check]) -> str:
    """The most serious status of CHECKS."""
    order = [OK, INFO, WARNING, ERROR]
    return max((c.status for c in checks), key=order.index, default=OK)


def python() -> Check:
    v = sys.version_info
    found = f"{v.major}.{v.minor}.{v.micro}"
    if v[:2] >= PYTHON:
        return Check(OK, tr("Python"), found)
    return Check(ERROR, tr("Python"), found, tr("py-pdftools needs Python {version} or later",
                                                version=".".join(map(str, PYTHON))))


def libraries() -> list[Check]:
    out = []
    import importlib

    for name, module in LIBRARIES:
        try:
            loaded = importlib.import_module(module)
        except ModuleNotFoundError:
            out.append(Check(ERROR, name, tr("Not installed"), tr("Install py-pdftools again")))
            continue
        except ImportError as e:  # (instalada, pero no se carga: una biblioteca del sistema que falta)
            out.append(Check(ERROR, name, tr("It can't be loaded: {error}", error=e), tr("Install py-pdftools again")))
            continue
        version = getattr(loaded, "__version__", "") or getattr(loaded, "VersionBind", "") or \
            getattr(loaded, "Version", "")
        out.append(Check(OK, name, str(version) or tr("Installed")))
    return out


def signatures() -> Check:
    from .userpackages import install_hint, reach

    title = tr("pyHanko (digital signatures)")
    reach("pyhanko")  # (también en los paquetes del usuario, si este Python no los mira: el RPM)
    try:
        return Check(OK, title, metadata.version("pyHanko"))
    except metadata.PackageNotFoundError:
        return Check(INFO, title, tr("Not installed: documents can't be signed, nor their signatures checked"),
                     install_hint("pyhanko"))


def known(name: str) -> bool:
    """Whether NAME is a setting of the configuration file (of config.py or of annotate/settings.py)."""
    from ..annotate import settings

    if name in config.SETTINGS or name in ("author", "categories", "ocr_language", "pen_pressure", "pen_curve",
                                           "pen_button", "autosave"):
        return True
    if name.startswith("shortcut_"):
        return name[len("shortcut_"):] in settings.SHORTCUTS
    if name.startswith("palette_"):
        n, _, field = name[len("palette_"):].partition("_")
        return n.isdigit() and 1 <= int(n) <= settings.PALETTE_SIZE and field in ("color", "meaning")
    # Un campo de estilo puede llevar a su vez un guion bajo (font_size): se prueban todas las particiones
    return any(ch == "_" and name[:i] in settings.ANNOTATING and name[i + 1:] in settings.STYLE_FIELDS
               for i, ch in enumerate(name))


def valid(name: str, value) -> bool:
    """Whether VALUE is a value the program takes for the setting NAME (else it uses the usual one)."""
    from ..annotate import settings

    if name in config.SETTINGS:
        usual = config.SETTINGS[name]
        # bool antes que int: True también es un int
        if isinstance(usual, bool):
            return isinstance(value, bool)
        if isinstance(usual, int):
            return isinstance(value, int) and not isinstance(value, bool)
        if name == "interface":
            from . import interface

            return value in interface.names()
        if name == "memory":
            from ..gui.performance import LIMITS

            return value in LIMITS
        if name == "pen_steady":  # (see gui/canvas.py, STEADY)
            return value in ("off", "some", "more")
        if name in ("lookup", "snippets", "custom_colors"):  # (lists of texts: gui/lookup.py, the page menu, colors.py)
            return isinstance(value, list) and all(isinstance(v, str) for v in value)
        if name in ("command_keys", "programs"):  # (tables of texts: gui/commandkeys.py, core/programs.py)
            return isinstance(value, dict) and all(isinstance(v, str) for v in value.values())
        return isinstance(value, str)
    if name.startswith("shortcut_"):
        return settings.valid("shortcut", value)
    if name.startswith("palette_"):
        return settings.valid("color" if name.endswith("_color") else "meaning", value)
    if name in ("author", "categories", "ocr_language", "pen_pressure", "pen_curve", "pen_button", "autosave"):
        return settings.valid(name, value)
    for i, ch in enumerate(name):
        if ch == "_" and name[:i] in settings.ANNOTATING and name[i + 1:] in settings.STYLE_FIELDS:
            return settings.valid(name[i + 1:], value) and settings.relevant(name[:i], name[i + 1:])
    return False


def configuration() -> list[Check]:
    """The configuration file: whether it can be read and written, and its values."""
    path = config.config_path()
    title = tr("Configuration file")
    out = []
    try:
        data = config.read()
    except config.ConfigError as e:
        return [Check(ERROR, title, tr("It can't be read: {error}", error=e),
                      tr("The usual values are used meanwhile. Correct the file, or delete it to start afresh"))]
    folder = path.parent
    # La carpeta (o la primera que exista por encima) tiene que admitir escribir: si no, nada se guarda.
    there = folder
    while not there.exists() and there != there.parent:
        there = there.parent
    if not os.access(there, os.W_OK):
        out.append(Check(ERROR, title, tr("{folder} can't be written to: no setting will be kept", folder=folder),
                         tr("Give your user permission to write in that folder")))
    elif not path.exists():
        out.append(Check(OK, title, tr("{path} (not made yet: every setting has its usual value)", path=path)))
    else:
        out.append(Check(OK, title, str(path)))
    params = data.get("parameters", {}) if isinstance(data, dict) else {}
    if not isinstance(params, dict):
        out.append(Check(WARNING, tr("Settings"), tr("[parameters] is not a table: every setting has its usual "
                                                    "value"), tr("Correct the file, or delete it")))
        return out
    unknown = sorted(n for n in params if not known(n))
    wrong = sorted(n for n in params if known(n) and not valid(n, params[n]))
    if wrong:
        out.append(Check(WARNING, tr("Settings"),
                         tr("Values that aren't valid, replaced by the usual ones: {names}",
                            names=", ".join(f"{n} = {params[n]!r}" for n in wrong)),
                         tr("Set them again in Settings, or correct them in the file")))
    if unknown:
        out.append(Check(INFO, tr("Settings"), tr("Settings this version doesn't know, left alone: {names}",
                                                  names=", ".join(unknown)),
                         tr("They may come from another version; they do no harm")))
    if not wrong and not unknown:
        out.append(Check(OK, tr("Settings"), tr("{count} settings changed, all valid", count=len(params))))
    return out


def ocr() -> list[Check]:
    """tesseract, and the languages chosen for OCR."""
    from ..annotate import settings as user_settings
    from . import ocr as tesseract

    title = tr("tesseract (OCR)")
    if not tesseract.available():
        return [Check(WARNING, title, tr("Not found: the text of scanned pages can't be read"),
                      tr("Install tesseract (tesseract on Fedora, tesseract-ocr on Debian and Ubuntu)"))]
    out = [Check(OK, title, f"{tesseract.version()} ({tesseract.program()})")]
    have = set(tesseract.languages())
    # (not ocr.parse_languages: it raises for a language not installed, which is what this check reports)
    wanted = [n.strip() for n in user_settings.load().ocr_language.split("+") if n.strip()]
    missing = [n for n in wanted if n not in have]
    if missing:
        out.append(Check(WARNING, tr("Languages of OCR"),
                         tr("Chosen but not installed: {names}", names=", ".join(missing)),
                         tr("Add them in the mode OCR, with Languages…")))
    else:
        out.append(Check(OK, tr("Languages of OCR"), tr("{chosen} (installed: {count})",
                                                        chosen="+".join(wanted), count=len(have))))
    return out


def ghostscript() -> Check:
    """Whether PDF/A and PDF/X can be made."""
    from ..annotate import settings as user_settings
    from . import conform

    title = tr("Ghostscript (PDF/A and PDF/X)")
    given = user_settings.load().pdfconform
    if given:
        found = conform.command(given)
        if found is None:
            return Check(ERROR, tr("pdf2iso"), tr("{path} is not there", path=given),
                         tr("Choose it again in Settings, or leave the field empty to use the one of py-pdftools"))
        return Check(OK, tr("pdf2iso"), " ".join(found))
    why = conform.ghostscript()
    if why:
        return Check(WARNING, title, why, tr("Install Ghostscript (9.5 or later)"))
    from . import pdf2iso

    return Check(OK, title, pdf2iso.find_ghostscript())


def documents() -> list[Check]:
    """Pandoc (documents exported as Word, ODT, EPUB, HTML or LaTeX, and made PDFs), and what makes its PDFs."""
    from . import pandoc

    title = tr("Pandoc (Word, ODT, EPUB, LaTeX)")
    if not pandoc.available():
        return [Check(INFO, title, tr("Not found: text and annotations can't be exported as documents, nor "
                                      "documents made PDFs"),
                      tr("Install pandoc (pandoc on Fedora, Debian and Ubuntu)"))]
    out = [Check(OK, title, f"{pandoc.version()} ({pandoc.program()})")]
    maker = pandoc.engine()
    what = tr("PDFs from documents")
    if maker is None:
        out.append(Check(INFO, what, tr("No program to make them"),
                         tr("Install LuaLaTeX (texlive-luatex) or Typst")))
    else:
        font = pandoc.serif_font() if maker in ("lualatex", "xelatex") else None
        out.append(Check(OK, what, maker + (f" ({font})" if font else "")))
    # Los .doc los lee LibreOffice (de la distribución o de Flathub) antes que Pandoc
    office = pandoc.libreoffice()
    word97 = tr("Word 97-2003 documents (.doc)")
    if office is None:
        out.append(Check(INFO, word97, tr("Not found: Word 97-2003 documents (.doc) can't be made PDFs"),
                         tr("Install LibreOffice (libreoffice-writer on Fedora, or from Flathub)")))
    else:
        out.append(Check(OK, word97, " ".join(office)))
    return out


def latex() -> Check:
    """LuaLaTeX, XeLaTeX and pdfLaTeX: where each is (formula stamps, PDFs made by Pandoc)."""
    from .programs import LATEX, PROGRAMS, find

    title = tr("LaTeX (formula stamps, PDFs from documents)")
    found = [(PROGRAMS[n][0], find(n)) for n in LATEX]
    here = [f"{name} ({path})" for name, path in found if path]
    if not here:
        return Check(INFO, title, tr("Not found: formulas can't be stamped, and Pandoc needs Typst for its PDFs"),
                     tr("Install TeX Live (texlive-luatex), or say where it is in Settings > Programs"))
    return Check(OK, title, "; ".join(here))


def programs() -> list[Check]:
    """The smaller outside programs (veraPDF, ddjvu, synctex), and any path set in Settings > Programs
    where there is no program."""
    from .programs import PROGRAMS, find, given_but_missing

    out = []
    for ident in ("verapdf", "ddjvu", "synctex"):
        name, _names, use = PROGRAMS[ident]
        path = find(ident)
        out.append(Check(OK, f"{name} ({tr(use)})", path) if path else
                   Check(INFO, f"{name} ({tr(use)})", tr("Not found"),
                         tr("Install it, or say where it is in Settings > Programs")))
    for ident, (name, _names, _use) in PROGRAMS.items():
        wrong = given_but_missing(ident)
        if wrong:
            out.append(Check(WARNING, tr("{name}, as set in Settings > Programs", name=name),
                             tr("{path} is not there: the one of the PATH is used", path=wrong),
                             tr("Choose it again in Settings > Programs, or leave the field empty")))
    return out


def engines() -> Check:
    """The engines that can draw the pages here (Settings > Performance), and the one chosen."""
    from . import backends

    try:
        chosen = config.get("backend")
    except config.ConfigError:
        chosen = backends.MUPDF
    here = [f"{tr(backends.NAMES[b])} ({backends.detail(b)})" for b in backends.available()]
    missing = [b for b in backends.BACKENDS if backends.why_not(b)]
    title = tr("Engines that draw the pages")
    if chosen not in backends.available():
        return Check(WARNING, title, tr("{name} is chosen, but it isn't here: MuPDF draws the pages",
                                        name=tr(backends.NAMES.get(chosen, chosen))), backends.why_not(chosen))
    if missing:
        return Check(INFO, title, ", ".join(here), "; ".join(backends.why_not(b) for b in missing))
    return Check(OK, title, ", ".join(here))


def temporary() -> Check:
    folder = tempfile.gettempdir()
    title = tr("Temporary folder")
    try:
        free = shutil.disk_usage(folder).free
    except OSError as e:
        return Check(ERROR, title, tr("{folder} can't be used: {error}", folder=folder, error=e))
    gb = f"{free / (1 << 30):.1f}"
    if free < TEMP_FREE:
        return Check(WARNING, title, tr("{folder}: {gb} GB free", folder=folder, gb=gb),
                     tr("Large documents may not fit while they are edited; free some space"))
    return Check(OK, title, tr("{folder}: {gb} GB free", folder=folder, gb=gb))


def run() -> list[Check]:
    """Every check, in the order they are shown."""
    return [python(), *libraries(), signatures(), *configuration(), *ocr(), ghostscript(), *documents(), latex(),
            *programs(), engines(), temporary()]


def report(checks: list[Check]) -> str:
    """CHECKS as plain text, to copy (into a message asking for help, for example)."""
    from .. import __version__

    lines = [f"py-pdftools {__version__}, {sys.platform}", ""]
    for c in checks:
        lines.append(f"[{tr(STATUS[c.status])}] {c.title}: {c.detail}")
        if c.fix:
            lines.append(f"    → {c.fix}")
    return "\n".join(lines) + "\n"
