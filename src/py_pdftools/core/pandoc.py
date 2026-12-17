"""Pandoc, el programa que convierte documentos de un formato a otro, para
exportar e importar documentos que no son PDF. Es opcional, como tesseract y
Ghostscript: sin él, las entradas que lo usan quedan desactivadas.

Exportar: el informe de las anotaciones, el aparato crítico y el texto del
documento se hacen en Markdown (véanse annotate/exchange.py y pages/export.py)
y Pandoc los convierte en Word (.docx), ODT, EPUB, HTML o LaTeX. Las imágenes
que el Markdown nombra van dentro del archivo (Word, ODT, EPUB, HTML) o en una
carpeta junto a él (LaTeX, que las cita).

Importar: un documento en Markdown, Word, ODT, HTML, EPUB, LaTeX u otro de los
que Pandoc lee se convierte en un PDF nuevo. Pandoc no escribe PDF por sí
mismo: lo hace con otro programa, el primero que haya de ENGINES (LuaLaTeX,
XeLaTeX, Typst...). El aspecto es el de Pandoc, no el del original (los
márgenes, las fuentes y los estilos de un archivo de Word no se conservan).

Todo corre en una carpeta temporal propia: los archivos auxiliares de LaTeX
y las imágenes sacadas de un .docx no quedan junto a los documentos.

Un documento que llega de fuera no debe poder leer otros archivos ni la red al
convertirse. Por eso se convierte en dos pasos: Pandoc lo lee primero con
--sandbox (sin incluir otros archivos, como hacen LaTeX, Org o RST, ni traer
iframes o imágenes de la red) y da su árbol en JSON; aquí se le quita el código
en crudo (TeX, HTML, Typst), las fórmulas con órdenes de TeX que abren archivos
o crean otras, y las imágenes que no estén junto al documento (las que sí, se
copian a la carpeta temporal). Solo entonces hace Pandoc el PDF, del árbol ya
limpio. LaTeX no puede ejecutar programas ni escribir fuera de su carpeta.
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from contextlib import nullcontext
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote

from .interface import N_, tr

COMMAND = "Pandoc"
# (the formats written: extension -> (Pandoc's name, the name shown))
OUTPUTS = {"docx": ("docx", N_("Word documents (*.docx)")), "odt": ("odt", N_("OpenDocument texts (*.odt)")),
           "epub": ("epub3", N_("E-books (*.epub)")), "html": ("html5", N_("Web pages (*.html)")),
           "tex": ("latex", N_("LaTeX documents (*.tex)"))}
# (the formats read, by extension: those Pandoc tells from the name; .txt is read as Markdown)
INPUTS = {"md": "markdown", "markdown": "markdown", "txt": "markdown", "docx": "docx", "odt": "odt",
          "html": "html", "htm": "html", "epub": "epub", "tex": "latex", "rst": "rst", "org": "org",
          "rtf": "rtf", "fb2": "fb2", "ipynb": "ipynb", "typ": "typst", "textile": "textile",
          "dokuwiki": "dokuwiki", "muse": "muse", "opml": "opml",
          # (Word 97-2003: Pandoc no lo lee; LibreOffice lo pasa antes a .docx, ver word97_to_docx)
          "doc": "doc"}
# Los programas que hacen el PDF, en el orden en que se prueban: LuaLaTeX y XeLaTeX leen Unicode y las fuentes
# del sistema; Typst es mucho más liviano; pdflatex, el último de los LaTeX.
ENGINES = ("lualatex", "xelatex", "typst", "pdflatex", "weasyprint", "wkhtmltopdf")
LATEX = ("lualatex", "xelatex", "pdflatex")
TIMEOUT = 600  # seconds (a long document through LaTeX takes a while)


class PandocError(Exception):
    """A conversion that could not be made."""


@functools.cache
def program() -> str | None:
    """Where Pandoc is (None if it isn't installed)."""
    from .programs import find

    return find("pandoc")


def available() -> bool:
    return program() is not None


def _engine_path(name: str) -> str:
    """Where the engine NAME is (Settings > Programs, or the PATH): Pandoc takes a path as well as a name."""
    from .programs import PROGRAMS, find

    return (find(name) if name in PROGRAMS else shutil.which(name)) or name


@functools.cache
def version() -> str:
    exe = program()
    if exe is None:
        return ""
    try:
        out = _run([exe, "--version"], timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.splitlines()[0] if out else ""


@functools.cache
def engine() -> str | None:
    """The program that makes the PDFs (None if there is none)."""
    from .programs import PROGRAMS, find

    # (los de Configuración > Programas también; los demás, por su nombre en el PATH)
    return next((name for name in ENGINES if (find(name) if name in PROGRAMS else shutil.which(name))), None)


# Fuentes con griego, cirílico y los signos de las ediciones, que la de LaTeX (Latin Modern) no tiene: la
# primera que esté instalada (preguntado a fontconfig; donde no lo hay, Windows o macOS, la de LaTeX).
SERIF_FONTS = ("Libertinus Serif", "Noto Serif", "DejaVu Serif", "FreeSerif", "Linux Libertine O")


@functools.cache
def serif_font() -> str | None:
    """The font of the PDFs made through LuaLaTeX or XeLaTeX (None: LaTeX's own)."""
    exe = shutil.which("fc-list")
    if exe is None:
        return None
    try:
        out = _run([exe, ":", "family"], timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    have = {name.strip() for line in out.splitlines() for name in line.split(",")}
    return next((name for name in SERIF_FONTS if name in have), None)


def input_kind(path: Path) -> str | None:
    """How Pandoc reads PATH (by its extension), or None if it can't."""
    return INPUTS.get(path.suffix.lower().lstrip("."))


def _run(args: list[str], timeout: float = TIMEOUT, **kw) -> subprocess.CompletedProcess:
    # En Windows, sin la consola que se abriría un instante para cada orden.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=timeout, creationflags=flags, **kw)


def _convert(args: list[str], cwd: Path, text: str | None = None, env: dict[str, str] | None = None) -> None:
    exe = program()
    if exe is None:
        raise PandocError(tr("Needs {command}: install it", command=COMMAND))
    try:
        r = _run([exe, *args], cwd=cwd, input=text, env=env)
    except subprocess.TimeoutExpired:
        raise PandocError(tr("{command} took too long, and was stopped", command=COMMAND)) from None
    except OSError as e:
        raise PandocError(tr("{command} could not be run: {error}", command=COMMAND, error=e)) from None
    if r.returncode != 0:
        # Las últimas líneas: el error, no las páginas de LaTeX que lo preceden.
        lines = [line for line in (r.stderr or r.stdout).splitlines() if line.strip()]
        raise PandocError(tr("{command} failed: {error}", command=COMMAND,
                             error="\n".join(lines[-6:]) or str(r.returncode)))


def output_kind(target: Path) -> str:
    """The format of TARGET (by its extension: see OUTPUTS)."""
    ext = target.suffix.lower().lstrip(".")
    if ext not in OUTPUTS:
        raise PandocError(tr("{path}: not a format that can be written", path=target.name))
    return ext


def from_markdown(text: str, target: Path, title: str = "", resources: Path | None = None) -> None:
    """The Markdown TEXT written as TARGET, in the format of its extension (see OUTPUTS). RESOURCES: the folder
    where the pictures the text names are. A LaTeX file gets its pictures in a folder beside it,
    NAME_files."""
    ext = output_kind(target)
    with tempfile.TemporaryDirectory(prefix="py-pdftools-pandoc-") as tmp:
        work = Path(tmp)
        out = work / f"out.{ext}"
        # (markdown sin las extensiones que tomarían por fórmulas o atributos lo que un PDF trae como texto)
        args = ["--from", "markdown-tex_math_dollars-raw_tex-raw_attribute", "--to", OUTPUTS[ext][0],
                "--standalone", "--output", str(out)]
        if title:
            args += ["--metadata", f"title={title}"]
        if resources is not None:
            args += ["--resource-path", str(resources)]
        if ext == "html":
            args.append("--embed-resources")
        elif ext == "tex" and resources is not None:
            args.append(f"--extract-media={target.stem}_files")
        _convert(args, work, text)
        try:
            if ext == "tex" and (work / f"{target.stem}_files").is_dir():
                media = target.with_name(f"{target.stem}_files")
                shutil.rmtree(media, ignore_errors=True)
                shutil.copytree(work / f"{target.stem}_files", media)
            _place(out, target)
        except OSError as e:
            raise PandocError(tr("{path} cannot be written: {error}", path=target, error=e)) from None


def _place(made: Path, target: Path) -> None:
    """MADE put as TARGET (a copy of its own first, in TARGET's folder: a file half written never replaces the
    good one)."""
    fd, tmp = tempfile.mkstemp(suffix=target.suffix, dir=target.parent)
    os.close(fd)
    try:
        shutil.copyfile(made, tmp)
        # Los permisos del que se reemplaza (mkstemp da 0600); si es nuevo, los de costumbre (umask).
        try:
            mode = stat.S_IMODE(target.stat().st_mode)
        except FileNotFoundError:
            mode = 0o666 & ~_umask()
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _umask() -> int:
    """The umask of this process: read in /proc where there is one (setting it, even for an instant, would
    change it for the other threads too)."""
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            for line in f:
                if line.startswith("Umask:"):
                    return int(line.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    # Elsewhere, set and put back at once
    mask = os.umask(0o022)
    os.umask(mask)
    return mask


@functools.cache
def _extensions(kind: str) -> frozenset[str]:
    """The extensions of Pandoc's reader KIND (with or without a sign: raw_tex, raw_html...)."""
    try:
        out = _run([program() or "pandoc", f"--list-extensions={kind}"], timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return frozenset()
    return frozenset(line.strip().lstrip("+-") for line in out.splitlines() if line.strip())


def _reader(kind: str) -> str:
    """KIND without the extensions that let code in crude pass to LaTeX (where the reader has them)."""
    have = _extensions(kind)
    return kind + "".join(f"-{ext}" for ext in ("raw_tex", "raw_attribute") if ext in have)


# Órdenes de TeX que una fórmula no puede traer: las que leen o escriben archivos, corren Lua o crean otras
# órdenes (y con ellas cualquiera de las primeras). Por partes del nombre, en minúsculas...
_UNSAFE_PARTS = ("input", "include", "csname", "catcode", "lua", "dump", "mdfive", "file", "scantokens",
                 "scantext", "expl", "makeat", "usename", "csuse", "expandargs", "special", "literal", "open",
                 "write", "immediate", "shell", "image", "graphic", "package", "documentclass", "font",
                 "command", "environment", "primitive", "everyeof", "endlinechar", "lccode", "uccode", "readline",
                 "newread", "def", "pdf", "xetex", "picture", "attach", "resource", "jobname")
# ...and whole names (these as parts would catch \bullet or \triangleleft).
_UNSAFE_NAMES = frozenset({"let", "glet", "futurelet", "read", "cs", "uppercase", "lowercase", "endinput",
                           "afterassignment", "string"})
# Entornos de fórmulas: \begin{NAME} llama a la orden NAME (\begin{input} sería \input).
_MATH_ENVIRONMENTS = re.compile(r"(?:[pbBvV]?|small)matrix|array|subarray|cases|[dr]cases|aligned|alignedat|"
                                r"gathered|split|align|alignat|gather|multline|equation|eqnarray|CD")


def _safe_math(text: str) -> bool:
    """Whether the formula TEXT can go to LaTeX as it is (see _UNSAFE_PARTS)."""
    if "^^" in text:  # (^^5c is a backslash for TeX)
        return False
    for name in re.findall(r"\\([A-Za-z@]+)", text):
        low = name.lower()
        if low in _UNSAFE_NAMES or any(part in low for part in _UNSAFE_PARTS):
            return False
    for env in re.findall(r"\\(?:begin|end)\s*\{([^}]*)\}", text):
        if not _MATH_ENVIRONMENTS.fullmatch(env.strip().rstrip("*")):
            return False
    # Un \begin o \end sin llaves claras ({ hecho de otro modo): fuera también.
    return len(re.findall(r"\\(?:begin|end)\b", text)) == len(re.findall(r"\\(?:begin|end)\s*\{[^}]*\}", text))


_DROP = object()  # (what _Cleaner.clean gives for a piece left out)


class _Cleaner:
    """The tree of a document (Pandoc's JSON) made safe to turn into a PDF: no code in crude, no unsafe
    formulas, and only the pictures beside the source (copied into WORK) or taken out of it by Pandoc."""

    def __init__(self, folder: Path, work: Path):
        self.folder = folder.resolve()
        self.work = work.resolve()
        self.copies: dict[Path, str] = {}

    def picture(self, src: str) -> str | None:
        """Where the picture SRC is for the second step (in WORK), or None if it can't be used."""
        if src.startswith("data:"):
            return src  # (inside the document itself)
        # Nada de URL (http:, file:...) ni de rutas absolutas o que suban de carpeta.
        if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", src) or src.startswith(("/", "\\")):
            return None
        for name in dict.fromkeys((src, unquote(src))):
            parts = PureWindowsPath(name).parts if "\\" in name else PurePosixPath(name).parts
            if not parts or any(p in ("..", "") or p.startswith(".") for p in parts):
                continue
            # Lo que Pandoc sacó de un .docx o un .epub (en WORK/media) se queda donde está.
            extracted = (self.work / Path(*parts)).resolve()
            if extracted.is_relative_to(self.work / "media") and extracted.is_file():
                return extracted.relative_to(self.work).as_posix()
            beside = (self.folder / Path(*parts)).resolve()
            if beside.is_relative_to(self.folder) and beside.is_file():
                if beside not in self.copies:
                    folder = self.work / "pictures"
                    folder.mkdir(exist_ok=True)
                    copy = folder / f"{len(self.copies) + 1}{beside.suffix.lower()}"
                    shutil.copyfile(beside, copy)
                    self.copies[beside] = copy.relative_to(self.work).as_posix()
                return self.copies[beside]
        return None

    def clean(self, node):
        """NODE (any piece of the tree) made safe; _DROP to leave it out."""
        if isinstance(node, list):
            # (JSON's null is a value of its own: the short caption missing, for one)
            return [c for c in (self.clean(n) for n in node) if c is not _DROP]
        if not isinstance(node, dict):
            return node
        kind = node.get("t")
        if kind in ("RawBlock", "RawInline"):
            return _DROP
        if kind == "Math":
            _style, text = node["c"]
            if not _safe_math(text):
                # (the formula shown as code, as it was written)
                return {"t": "Code", "c": [["", [], []], text]}
        if kind == "Image":
            attr, alt, (src, title) = node["c"]
            where = self.picture(src)
            if where is None:
                return {"t": "Span", "c": [["", [], []], self.clean(alt)]}
            return {"t": "Image", "c": [attr, self.clean(alt), [where, title]]}
        return {k: self.clean(v) for k, v in node.items()}


# Lo que obliga a LaTeX a una segunda pasada: referencias a etiquetas, citas, un índice. Sin nada de eso, la
# segunda pasada que Pandoc hace por "Label(s) may have changed" no cambia nada, y una pasada basta (la mitad del
# tiempo: 4,6 s contra 9,1 en un .docx de nueve páginas); los marcadores del PDF salen ya en la primera.
_CROSS = re.compile(r"\\(?:ref|pageref|eqref|autoref|nameref|cref|Cref|cite\w*|tableofcontents|listof\w+)\b"
                    r"|\\hyperref\[")
# (the check of the labels, at the end of the document, made to say nothing)
_ONE_RUN = "\\makeatletter\\def\\@testdef#1#2#3{}\\makeatother\n"


def needs_second_run(tex: str) -> bool:
    """Whether the LaTeX TEX refers to labels, citations or a contents list, which only a second run fills."""
    return _CROSS.search(tex) is not None


# LibreOffice, de la distribución o de Flathub: lo que convierte un .doc en .docx
LIBREOFFICE_FLATPAK = "org.libreoffice.LibreOffice"


def libreoffice() -> list[str] | None:
    """How LibreOffice is started (its command, or flatpak run of its app); None if it is not installed."""
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return [found]
    flatpak = shutil.which("flatpak")
    if flatpak:
        try:
            if _run([flatpak, "info", LIBREOFFICE_FLATPAK], timeout=30).returncode == 0:
                return [flatpak, "run", LIBREOFFICE_FLATPAK]
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def word97_to_docx(source: Path, folder: Path) -> Path:
    """The Word 97-2003 document SOURCE as a .docx in FOLDER, made by LibreOffice (Pandoc reads no .doc).
    FOLDER is under the user's cache, not in /tmp: LibreOffice from Flathub doesn't see the system's /tmp."""
    office = libreoffice()
    if office is None:
        raise PandocError(tr("{path}: a Word 97-2003 document is read with LibreOffice, which is not installed",
                             path=source.name))
    # (una copia con un nombre sencillo: la de LibreOffice sale con el mismo, y .docx)
    copy = folder / "in.doc"
    shutil.copyfile(source, copy)
    # Un perfil propio, en la caché: LibreOffice abierto con el del usuario no deja convertir, y se queja
    profile = _cache_dir() / "libreoffice"
    try:
        r = _run([*office, "--headless", "--norestore", "--nolockcheck", f"-env:UserInstallation={profile.as_uri()}",
                  "--convert-to", "docx", "--outdir", str(folder), str(copy)], cwd=folder)
    except subprocess.TimeoutExpired:
        raise PandocError(tr("{command} took too long, and was stopped", command="LibreOffice")) from None
    except OSError as e:
        raise PandocError(tr("{command} could not be run: {error}", command="LibreOffice", error=e)) from None
    made = folder / "in.docx"
    if r.returncode != 0 or not made.is_file() or made.stat().st_size == 0:
        lines = [line for line in (r.stderr or r.stdout).splitlines() if line.strip()]
        raise PandocError(tr("{command} failed: {error}", command="LibreOffice",
                             error="\n".join(lines[-4:]) or str(r.returncode)))
    return made


def _cache_dir() -> Path:
    # (la caché del usuario: ~/.cache/py-pdftools en Linux)
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    folder = Path(base) / "py-pdftools"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _engine_env() -> dict[str, str]:
    """The environment of the program that makes the PDF: TeX writes only in its folder, and runs nothing."""
    return {**os.environ, "openin_any": "p", "openout_any": "p", "shell_escape": "f"}


def to_pdf(source: Path, target: Path) -> str:
    """The document SOURCE made a PDF, as TARGET, with the first program of ENGINES there is. Returns that
    program's name."""
    kind = input_kind(source)
    if kind is None:
        raise PandocError(tr("{path}: not a kind of document {command} can read", path=source.name,
                             command=COMMAND))
    maker = engine()
    if maker is None:
        raise PandocError(tr("Needs a program to make the PDF: LuaLaTeX, XeLaTeX or Typst; install one"))
    with (tempfile.TemporaryDirectory(prefix="py-pdftools-pandoc-") as tmp,
          tempfile.TemporaryDirectory(prefix="doc-", dir=_cache_dir()) if kind == "doc" else nullcontext() as office):
        work = Path(tmp)
        if kind == "doc":  # (un .doc: primero un .docx, por LibreOffice; las imágenes, junto al original)
            folder = source.parent
            source, kind = word97_to_docx(source, Path(office)), "docx"
        else:
            folder = source.parent
        out = work / "out.pdf"
        # Primer paso, en la caja de arena: el documento leído, como árbol (las imágenes de un .docx, un .odt o
        # un .epub, sacadas aquí).
        tree = work / "tree.json"
        _convert(["--sandbox", "--from", _reader(kind), str(source.resolve()), "--to", "json",
                  "--output", str(tree), "--extract-media=media"], work)
        try:
            doc = json.loads(tree.read_text(encoding="utf-8"))
            tree.write_text(json.dumps(_Cleaner(folder, work).clean(doc)), encoding="utf-8")
        except (OSError, ValueError, TypeError, KeyError) as e:
            raise PandocError(tr("{command} failed: {error}", command=COMMAND, error=e)) from None
        # Segundo paso: el PDF, del árbol limpio; las imágenes, las de la carpeta temporal.
        args = ["--from", "json", str(tree), "--standalone", "--output", str(out),
                f"--pdf-engine={_engine_path(maker)}", "--resource-path", "."]
        if maker == "lualatex":
            args.append("--pdf-engine-opt=--nosocket")
        elif maker == "wkhtmltopdf":
            # Sin JavaScript ni archivos locales, salvo los de la carpeta temporal.
            args += ["--pdf-engine-opt=--disable-javascript", "--pdf-engine-opt=--disable-local-file-access",
                     "--pdf-engine-opt=--allow", f"--pdf-engine-opt={work}"]
        if maker in LATEX:
            # Márgenes razonables (los de LaTeX son anchos), y los enlaces en color, no en recuadros.
            args += ["--variable", "geometry:margin=2.5cm", "--variable", "colorlinks=true"]
            font = serif_font() if maker != "pdflatex" else None
            if font:
                args += ["--variable", f"mainfont={font}"]
            # El LaTeX, primero (un instante): sin referencias que llenar, LaTeX corre una sola vez.
            tex = work / "check.tex"
            _convert(["--from", "json", str(tree), "--standalone", "--to", "latex", "--output", str(tex)], work)
            if not needs_second_run(tex.read_text(encoding="utf-8", errors="replace")):
                (work / "one-run.tex").write_text(_ONE_RUN, encoding="utf-8")
                args += ["--include-in-header", "one-run.tex"]
        title = _title(source, kind)
        if title:
            args += ["--metadata", f"pagetitle={title}"]
        _convert(args, work, env=_engine_env())
        # (un documento vacío deja un PDF de cero bytes: LaTeX no hizo ninguna página)
        if not out.is_file() or out.stat().st_size == 0:
            raise PandocError(tr("{command} failed: {error}", command=COMMAND, error=tr("no PDF was made")))
        try:
            _place(out, target)
        except OSError as e:
            raise PandocError(tr("{path} cannot be written: {error}", path=target, error=e)) from None
    return maker


def _title(source: Path, kind: str) -> str:
    # (the name of the file, for the PDF's title, when the document gives none; HTML asks for one)
    return re.sub(r"[_-]+", " ", source.stem).strip() if kind == "html" else ""
