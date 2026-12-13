"""Una copia con todas sus fuentes incrustadas, como -embed-missing-fonts de cpdf: las que el documento solo nombra
(las 14 de siempre, o una del ordenador que lo hizo) las incrusta Ghostscript, que reescribe el PDF. Por eso la
copia se compara con el original antes de darla por buena (las mismas páginas, el mismo texto en cada una, las
mismas anotaciones), y se le devuelve lo que Ghostscript pudiera perder: los marcadores, las etiquetas de las
páginas y los datos del documento. Ghostscript no incrusta las 14 de siempre si no se le pide: su lista NeverEmbed
se vacía."""

from __future__ import annotations

import os
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path

import pikepdf
import pymupdf

from ..core import plaincopy
from ..core import progress as steps
from ..core.interface import tr
from ..core.replacing import replace


class EmbedError(ValueError):
    pass


def missing(doc: pymupdf.Document) -> list[str]:
    """The names of the fonts DOC uses but doesn't carry, each once."""
    from ..core.docinfo import fonts

    return sorted({f["name"] for f in fonts(doc) if not f["embedded"]})


def _texts(doc: pymupdf.Document) -> list[str]:
    # (el texto de cada página, sin espacios: Ghostscript puede partir o juntar los bloques de otro modo)
    return ["".join(page.get_text().split()) for page in doc]


def _annotations(doc: pymupdf.Document) -> int:
    return sum(len(list(page.annots())) for page in doc)


def _ghostscript() -> str:
    from ..core.pdf2iso import ConversionError, find_ghostscript

    try:
        return find_ghostscript()
    except ConversionError as e:
        raise EmbedError(str(e)) from None


def embed(source: Path, target: Path, password: str = "") -> tuple[list[str], list[str]]:
    """SOURCE saved as TARGET with its fonts embedded by Ghostscript: (the fonts embedded, those still missing).
    With a PASSWORD, the copy is protected by it."""
    try:
        before = pymupdf.open(source)
    except (pymupdf.FileDataError, RuntimeError) as e:
        raise EmbedError(tr("{path} cannot be read as a PDF: {error}", path=source, error=e)) from None
    if before.needs_pass and not before.authenticate(password):
        raise EmbedError(tr("{path} is protected by a password", path=source))
    with before:
        named = missing(before)
        if not named:
            raise EmbedError(tr("Every font of {name} is embedded already", name=Path(source).name))
        texts, annotations, count = _texts(before), _annotations(before), before.page_count
    gs = _ghostscript()
    # Tres pasos que no se pueden medir (Ghostscript no dice cuánto lleva): la ventana dice en cuál va
    steps.plan((tr("Ghostscript embeds the fonts"), 8), (tr("The copy compared with the original"), 1),
               (tr("The bookmarks and the page labels given back"), 1))
    steps.step(measured=False)
    with tempfile.TemporaryDirectory(prefix="py-pdftools-fonts-") as work, ExitStack() as stack:
        made = Path(work) / "embedded.pdf"
        # Ghostscript lee una copia ya descifrada (privada, borrada al final), no la contraseña en su línea
        # de comandos, que cualquiera vería con ps
        try:
            given = stack.enter_context(plaincopy.plain(source, password, prefix="py-pdftools-fonts-plain-"))
        except (pikepdf.PdfError, OSError) as e:
            raise EmbedError(tr("{path} cannot be read as a PDF: {error}", path=source, error=e)) from None
        cmd = [gs, "-dBATCH", "-dNOPAUSE", "-dSAFER", "-q", "-sDEVICE=pdfwrite", "-dEmbedAllFonts=true",
               "-dSubsetFonts=true", "-dAutoRotatePages=/None", "-dCompatibilityLevel=1.7",
               # (las imágenes como estaban: ni reducidas ni comprimidas de nuevo)
               "-dDownsampleColorImages=false", "-dDownsampleGrayImages=false", "-dDownsampleMonoImages=false",
               "-dPassThroughJPEGImages=true", "-dPassThroughJPXImages=true",
               f"-sOutputFile={made}",
               # (las 14 fuentes de siempre también: Ghostscript no las incrusta si no)
               "-c", "<< /NeverEmbed [ ] >> setdistillerparams", "-f", str(given)]
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        except OSError as e:
            raise EmbedError(tr("Ghostscript could not be run: {error}", error=e)) from None
        if done.returncode != 0 or not made.is_file() or made.stat().st_size == 0:
            raise EmbedError(tr("Ghostscript failed: {error}", error=(done.stdout + done.stderr).strip()[:400]))
        steps.step(measured=False)
        with pymupdf.open(made) as after:
            # Lo que Ghostscript no debe cambiar: si cambió, la copia no sirve
            if after.page_count != count:
                raise EmbedError(tr("Ghostscript changed the number of pages; nothing was saved"))
            if _texts(after) != texts:
                raise EmbedError(tr("Ghostscript changed the text of the pages; nothing was saved"))
            if _annotations(after) != annotations:
                raise EmbedError(tr("Ghostscript changed the annotations; nothing was saved"))
            still = missing(after)
        steps.step(measured=False)
        fixed = Path(work) / "fixed.pdf"
        _give_back(source, made, fixed, password)
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
        os.close(fd)
        try:
            Path(tmp).write_bytes(fixed.read_bytes())
        except OSError as e:
            Path(tmp).unlink(missing_ok=True)
            raise EmbedError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    # (with the permissions of the file it replaces)
    replace(tmp, target)
    return [n for n in named if n not in still], still


def _give_back(source: Path, made: Path, out: Path, password: str) -> None:
    """MADE (Ghostscript's) with what it may have lost of SOURCE: its page labels, document details, XMP and
    bookmarks; saved as OUT, protected by PASSWORD if there is one."""
    plain = out.with_suffix(".plain.pdf")
    with pikepdf.open(source, password=password) as old, pikepdf.open(made) as new:
        # (sin páginas dentro: se copian tal cual. Los marcadores sí apuntan a páginas: van abajo, por su título)
        for key in ("/PageLabels", "/Metadata", "/PageMode"):
            if key in old.Root and key not in new.Root:
                value = old.Root[key]
                if isinstance(value, pikepdf.Name):
                    new.Root[key] = pikepdf.Name(str(value))
                    continue
                if not value.is_indirect:  # (copy_foreign takes what is indirect: made so first)
                    value = old.make_indirect(value)
                new.Root[key] = new.copy_foreign(value)
        for k, v in old.docinfo.items():
            # (los datos son textos: como textos, no como objetos del otro archivo)
            new.docinfo[k] = pikepdf.String(str(v)) if isinstance(v, pikepdf.String) else new.copy_foreign(
                v if v.is_indirect else old.make_indirect(v))
        new.save(plain)
    with pymupdf.open(source) as old, pymupdf.open(plain) as new:
        if old.needs_pass:
            old.authenticate(password)
        toc = old.get_toc(simple=False)
        if toc and new.get_toc(simple=False) != toc:
            try:
                new.set_toc(toc)
            except (RuntimeError, ValueError):
                new.set_toc([entry[:3] for entry in toc])
        if password:
            new.save(out, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password)
        else:
            new.save(out, garbage=1)
    plain.unlink(missing_ok=True)
