"""Recognising the text of scanned pages (OCR) with the tesseract program.

Each page is drawn at DPI and read by tesseract in a process of its own,
several at once (see run): the words come back with where they are on the
page as it is shown, and how sure tesseract is of each (its confidence, from
0 to 100); those below DOUBTFUL are doubtful, and come with a small picture
of themselves, to be checked (see the window's review). write_words then
puts them on the page as invisible text, where the picture shows them, so
that they can be found, copied and marked.

A page scanned sideways or upside down can be turned first (ROTATE): its
orientation is found with tesseract's own model for it (osd), which may have
to be downloaded.

The languages are tesseract's: those installed with it (its tessdata
folder), and the more accurate models of tessdata_best, which download puts
in py-pdftools' own folder (own_tessdata). For each run, a folder of links
gives tesseract, for each language asked for, the better model if there is
one, else the installed one (see tessdata_for).
"""

from __future__ import annotations

import csv
import dataclasses
import functools
import io
import math
import multiprocessing
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

import pymupdf

from .interface import N_, tr
from .once import once

DPI = 300  # (at which the pages are read; Settings > OCR can change it)
DPIS = (200, 300, 400, 600)
# how tesseract cuts a page into lines (its --psm): the usual one, and others for pages that read badly with it
LAYOUTS = {3: N_("Automatic: the page as it comes (columns, paragraphs)"), 4: N_("A single column of text"),
           6: N_("A single block of text"), 11: N_("Scattered text, in no order (labels, tables, maps)")}
DOUBTFUL = 60  # words read with a confidence below this are doubtful
OSD_DPI = 150  # (at which the orientation of a page is found)
OSD_CONFIDENCE = 2.0  # below this, tesseract's guess of the orientation is not trusted
TIMEOUT = 600  # seconds for one page
BEST_URL = "https://github.com/tesseract-ocr/tessdata_best/raw/main/{name}.traineddata"
# Un código de idioma de Tesseract: letras, cifras y guiones bajos (chi_sim, deu_latf, script/Latin no).
LANGUAGE = re.compile(r"[A-Za-z0-9_]+")


# The languages of tessdata_best, by the names tesseract gives them (the English name of each, for the
# lists; languages not here are shown by their code)
NAMES = {
    "afr": N_("Afrikaans"), "amh": N_("Amharic"), "ara": N_("Arabic"), "asm": N_("Assamese"),
    "aze": N_("Azerbaijani"), "bel": N_("Belarusian"), "ben": N_("Bengali"), "bod": N_("Tibetan"),
    "bos": N_("Bosnian"), "bre": N_("Breton"), "bul": N_("Bulgarian"), "cat": N_("Catalan"), "ceb": N_("Cebuano"),
    "ces": N_("Czech"), "chi_sim": N_("Chinese (simplified)"), "chi_tra": N_("Chinese (traditional)"),
    "chr": N_("Cherokee"), "cos": N_("Corsican"), "cym": N_("Welsh"), "dan": N_("Danish"), "deu": N_("German"),
    "deu_latf": N_("German (Fraktur)"), "div": N_("Dhivehi"), "dzo": N_("Dzongkha"), "ell": N_("Greek"),
    "eng": N_("English"), "enm": N_("Middle English"), "epo": N_("Esperanto"), "equ": N_("Equations"),
    "est": N_("Estonian"), "eus": N_("Basque"), "fao": N_("Faroese"), "fas": N_("Persian"), "fil": N_("Filipino"),
    "fin": N_("Finnish"), "fra": N_("French"), "frm": N_("Middle French"), "fry": N_("Frisian"),
    "gla": N_("Scottish Gaelic"), "gle": N_("Irish"), "glg": N_("Galician"), "grc": N_("Ancient Greek"),
    "guj": N_("Gujarati"), "hat": N_("Haitian"), "heb": N_("Hebrew"), "hin": N_("Hindi"), "hrv": N_("Croatian"),
    "hun": N_("Hungarian"), "hye": N_("Armenian"), "iku": N_("Inuktitut"), "ind": N_("Indonesian"),
    "isl": N_("Icelandic"), "ita": N_("Italian"), "ita_old": N_("Old Italian"), "jav": N_("Javanese"),
    "jpn": N_("Japanese"), "jpn_vert": N_("Japanese (vertical)"), "kan": N_("Kannada"), "kat": N_("Georgian"),
    "kat_old": N_("Old Georgian"), "kaz": N_("Kazakh"), "khm": N_("Khmer"), "kir": N_("Kyrgyz"),
    "kmr": N_("Kurmanji"), "kor": N_("Korean"), "kor_vert": N_("Korean (vertical)"), "lao": N_("Lao"),
    "lat": N_("Latin"), "lav": N_("Latvian"), "lit": N_("Lithuanian"), "ltz": N_("Luxembourgish"),
    "mal": N_("Malayalam"), "mar": N_("Marathi"), "mkd": N_("Macedonian"), "mlt": N_("Maltese"),
    "mon": N_("Mongolian"), "mri": N_("Maori"), "msa": N_("Malay"), "mya": N_("Burmese"), "nep": N_("Nepali"),
    "nld": N_("Dutch"), "nor": N_("Norwegian"), "oci": N_("Occitan"), "ori": N_("Odia"),
    "osd": N_("Orientation and script (osd)"), "pan": N_("Punjabi"), "pol": N_("Polish"), "por": N_("Portuguese"),
    "pus": N_("Pashto"), "que": N_("Quechua"), "ron": N_("Romanian"), "rus": N_("Russian"), "san": N_("Sanskrit"),
    "sin": N_("Sinhala"), "slk": N_("Slovak"), "slv": N_("Slovenian"), "snd": N_("Sindhi"), "spa": N_("Spanish"),
    "spa_old": N_("Old Spanish"), "sqi": N_("Albanian"), "srp": N_("Serbian"), "srp_latn": N_("Serbian (Latin)"),
    "sun": N_("Sundanese"), "swa": N_("Swahili"), "swe": N_("Swedish"), "syr": N_("Syriac"), "tam": N_("Tamil"),
    "tat": N_("Tatar"), "tel": N_("Telugu"), "tgk": N_("Tajik"), "tha": N_("Thai"), "tir": N_("Tigrinya"),
    "ton": N_("Tongan"), "tur": N_("Turkish"), "uig": N_("Uyghur"), "ukr": N_("Ukrainian"), "urd": N_("Urdu"),
    "uzb": N_("Uzbek"), "uzb_cyrl": N_("Uzbek (Cyrillic)"), "vie": N_("Vietnamese"), "yid": N_("Yiddish"),
    "yor": N_("Yoruba"),
}


class OcrError(Exception):
    """OCR that can't be done, or failed."""


@dataclasses.dataclass(frozen=True)
class Word:
    text: str
    rect: tuple[float, float, float, float]  # in points, on the page as it is shown (turned, if it was)
    confidence: float  # 0 to 100
    line: tuple[int, int, int]  # (block, paragraph, line), for the reading order
    crop: bytes = b""  # a PNG of the word (only of doubtful words)


@dataclasses.dataclass(frozen=True)
class PageResult:
    number: int  # 0-based
    rotate: int  # degrees (clockwise) the page was turned before it was read (0: as it was)
    words: tuple[Word, ...]

    def doubtful(self, below: float = DOUBTFUL) -> list[Word]:
        return [w for w in self.words if w.confidence < below]

    def quality(self, below: float = DOUBTFUL) -> float:
        """The share of the words of the page read with confidence (not doubtful), 0 to 1: a mark of how well the
        page was read, as OCRmyPDF's; 1 for a page without words."""
        return 1.0 - len(self.doubtful(below)) / len(self.words) if self.words else 1.0


POOR = 0.8  # (a page with fewer of its words read with confidence than this was read poorly: see PageResult.quality)


def poor_pages(results: list[PageResult], below: float = DOUBTFUL) -> list[int]:
    """The pages (0-based) of RESULTS read poorly (see POOR), to check them, or to read them again."""
    return [r.number for r in results if r.quality(below) < POOR]


# ----------------------------------------------------------------- tesseract and its languages

# ----------------------------------------------------------------- the user's own words

WORDS_FILE = "ocr-words.txt"  # (in the folder of the configuration: one word on each line)
_EDGES = "\"'“”‘’«»()[]{}.,;:!?¡¿-–—*"  # (what is taken off a word before it is looked up)


def words_path() -> Path:
    from .config import config_dir

    return config_dir() / WORDS_FILE


def user_words() -> list[str]:
    """The user's own words (Settings > OCR), as they were written."""
    try:
        text = words_path().read_text(encoding="utf-8")
    except OSError:
        return []
    return [w for w in (line.strip() for line in text.splitlines()) if w]


def save_user_words(words: list[str]) -> None:
    """WORDS kept as the user's own (each once, in their order); none: the file goes."""
    seen, out = set(), []
    for w in (" ".join(str(w).split()) for w in words):
        if w and w not in seen:
            seen.add(w)
            out.append(w)
    path = words_path()
    if not out:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def add_user_words(words: list[str]) -> None:
    save_user_words(user_words() + list(words))


def known(text: str, words: set[str]) -> bool:
    """Whether TEXT, without its punctuation around it and its case, is one of WORDS (folded the same)."""
    return text.strip(_EDGES).casefold() in words


def _folded(words) -> set[str]:
    return {w.strip(_EDGES).casefold() for w in words}


def setting(name: str, usual: int) -> int:
    """A number of Settings > OCR (the configuration file), USUAL if it is missing or wrong."""
    from .config import get

    try:
        value = int(get(name))
    except (TypeError, ValueError, KeyError):
        return usual
    return value if value >= 0 else usual


@functools.cache
def program() -> str | None:
    """The tesseract program (None if it is not installed)."""
    from .programs import find

    return find("tesseract")


@functools.cache
def version() -> str:
    """Tesseract's version ('5.5.4'), '' if it is not installed."""
    exe = program()
    if exe is None:
        return ""
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"tesseract\s+v?([\d.]+)", out)
    return m.group(1) if m else ""


def available() -> bool:
    return program() is not None and system_tessdata() is not None


@once
def system_tessdata() -> Path | None:
    """The folder of the languages installed with tesseract (as it says, or TESSDATA_PREFIX)."""
    exe = program()
    if exe is None:
        return None
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    # 'List of available languages in "/usr/share/tesseract/tessdata/" (3):'
    m = re.search(r'in "([^"]+)"', out.stdout + out.stderr)
    if m and Path(m.group(1)).is_dir():
        return Path(m.group(1))
    prefix = os.environ.get("TESSDATA_PREFIX")
    return Path(prefix) if prefix and Path(prefix).is_dir() else None


def own_tessdata() -> Path:
    """py-pdftools' own folder of models (those downloaded): LOCALAPPDATA on Windows, else
    XDG_DATA_HOME or ~/.local/share, py-pdftools/tessdata."""
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "py-pdftools" / "tessdata"


def _models(folder: Path | None) -> dict[str, Path]:
    if folder is None or not folder.is_dir():
        return {}
    return {p.stem: p for p in folder.glob("*.traineddata")}


def models() -> dict[str, Path]:
    """Each model there is ({name: its file}): the downloaded ones over those installed with tesseract."""
    return {**_models(system_tessdata()), **_models(own_tessdata())}


def languages() -> list[str]:
    """The languages tesseract can read here ('eng', 'lat', 'spa'...), without osd (not a language)."""
    return sorted(name for name in models() if name != "osd")


def installed(name: str) -> bool:
    """Whether NAME came with tesseract (in its own folder: removed only with the system's packages)."""
    return name in _models(system_tessdata())


def remove(name: str) -> None:
    """Remove the downloaded (better) model of NAME; the one installed with tesseract, if any, is used
    again. OcrError if it wasn't downloaded."""
    target = own_tessdata() / f"{name}.traineddata"
    if not LANGUAGE.fullmatch(name) or not target.exists():
        raise OcrError(tr("{name} was not downloaded", name=name))
    try:
        target.unlink()
    except OSError as e:
        raise OcrError(str(e)) from None


def better(name: str) -> bool:
    """Whether the more accurate model of NAME has been downloaded."""
    return name in _models(own_tessdata())


def has_osd() -> bool:
    """Whether the orientation of pages can be found (tesseract's osd model is there)."""
    return "osd" in models()


def parse_languages(spec: str) -> list[str]:
    """'lat+spa' as ['lat', 'spa'], each one there (else OcrError)."""
    names = [s.strip() for s in spec.split("+") if s.strip()]
    if not names:
        raise OcrError(tr("no language given"))
    there = models()
    for name in names:
        if not LANGUAGE.fullmatch(name) or name == "osd":
            raise OcrError(tr("{name} is not a language of tesseract", name=name))
        if name not in there:
            raise OcrError(tr("the language {name} is not installed (tesseract has {names}; better models can be "
                              "downloaded with the settings, or py-pdftools ocr --download {name})",
                              name=name, names=", ".join(languages()) or "none"))
    return names


def tessdata_for(names: list[str], folder: Path, osd: bool = False) -> Path:
    """FOLDER made a tessdata folder for NAMES (and osd, if OSD): a link (or a copy, where links can't be
    made) to the better model of each, if downloaded, else the installed one."""
    there = models()
    folder.mkdir(parents=True, exist_ok=True)
    for name in [*names, *(["osd"] if osd else [])]:
        if name not in there:
            raise OcrError(tr("the language {name} is not installed", name=name))
        link = folder / f"{name}.traineddata"
        try:
            link.symlink_to(there[name])
        except OSError:  # (Windows, without the right to make links)
            shutil.copyfile(there[name], link)
    return folder


# ----------------------------------------------------------------- reading a page (in a process of its own)

def _env() -> dict[str, str]:
    # Un hilo por proceso: ya se leen varias páginas a la vez, y los hilos de cada tesseract solo estorbarían.
    return {**os.environ, "OMP_THREAD_LIMIT": "1"}


def _tesseract(image: bytes, args: list[str]) -> str:
    try:
        r = subprocess.run([program() or "tesseract", "stdin", "stdout", *args], input=image, capture_output=True,
                           timeout=TIMEOUT, env=_env())
    except subprocess.TimeoutExpired:
        raise OcrError(tr("tesseract took too long")) from None
    except OSError as e:
        raise OcrError(str(e)) from None
    if r.returncode != 0:
        raise OcrError(tr("tesseract failed: {error}", error=r.stderr.decode(errors="replace").strip()[-300:]))
    return r.stdout.decode("utf-8", errors="replace")


def orientation(page: pymupdf.Page, tessdata: str) -> int:
    """The degrees (clockwise) PAGE, as it is shown, must turn for its text to stand upright (0 if it does,
    or if tesseract is not sure)."""
    image = page.get_pixmap(dpi=OSD_DPI, colorspace=pymupdf.csGRAY).tobytes("png")
    try:
        out = _tesseract(image, ["--psm", "0", "--tessdata-dir", tessdata])
    except OcrError:  # (too little text to tell, for instance)
        return 0
    found = dict(re.findall(r"^([A-Za-z ]+):\s*([-\d.]+)\s*$", out, flags=re.M))
    try:
        turn, sure = int(found.get("Rotate", 0)), float(found.get("Orientation confidence", 0))
    except ValueError:
        return 0
    return turn % 360 if sure >= OSD_CONFIDENCE else 0


INK = 0.0008  # (a page with less than this share of dark pixels is blank: a few specks, a stain)
TILT = 5.0  # degrees: the largest tilt looked for when a page is straightened
TILT_STEP = 0.25


# ----------------------------------------------------------------- the page cleaned before it is read (PDFCraft)

def tilt(image) -> float:
    """The small tilt of the lines of IMAGE (a Pillow picture in grey), in degrees counterclockwise to turn it
    upright; 0 if it is straight or can't be told. The angle whose rows of pixels differ most from one to the
    next: lines of text across, gaps between them."""
    from PIL import Image

    small = image.copy()
    small.thumbnail((700, 700))
    best, angle = None, 0.0
    steps = int(TILT / TILT_STEP)
    for i in range(-steps, steps + 1):
        a = i * TILT_STEP
        turned = small.rotate(a, resample=Image.BILINEAR, fillcolor=255)
        column = turned.resize((1, turned.height), Image.BOX)
        # (get_flattened_data en Pillow 12 y después; getdata, que se retira, antes)
        rows = list(column.get_flattened_data() if hasattr(column, "get_flattened_data") else column.getdata())
        score = sum((rows[k + 1] - rows[k]) ** 2 for k in range(len(rows) - 1))
        if best is None or score > best:
            best, angle = score, a
    # (un ángulo muy pequeño no vale el giro: lo deja como está)
    return angle if abs(angle) >= TILT_STEP else 0.0


def otsu(image) -> int:
    """The grey that best parts ink from paper in IMAGE (Otsu's method, on its histogram)."""
    hist = image.histogram()[:256]
    total = sum(hist)
    weighted = sum(i * h for i, h in enumerate(hist))
    back = back_sum = 0.0
    best, level = -1.0, 128
    for t, h in enumerate(hist):
        back += h
        if not back or back == total:
            continue
        back_sum += t * h
        mb = back_sum / back
        mf = (weighted - back_sum) / (total - back)
        between = back * (total - back) * (mb - mf) ** 2
        if between > best:
            best, level = between, t
    return level


def cleaned(png: bytes, deskew: bool, despeckle: bool, binarize: bool) -> tuple[bytes, float]:
    """The page PNG (grey) cleaned for tesseract: straightened (DESKEW), its specks taken out (DESPECKLE), made
    black and white (BINARIZE). The new PNG, and the degrees it was turned (to put the words back)."""
    try:
        from PIL import Image, ImageFilter
    except ImportError:  # (sin Pillow: la página tal cual)
        return png, 0.0
    image = Image.open(io.BytesIO(png)).convert("L")
    angle = tilt(image) if deskew else 0.0
    if angle:
        image = image.rotate(angle, resample=Image.BICUBIC, fillcolor=255)
    if despeckle:
        image = image.filter(ImageFilter.MedianFilter(3))
    if binarize:
        level = otsu(image)
        image = image.point(lambda v: 255 if v > level else 0)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), angle


def back_from_turn(box: tuple, angle: float, width: int, height: int) -> tuple:
    """BOX (x0, y0, x1, y1, pixels of a picture turned ANGLE degrees counterclockwise about its centre) as it
    is on the picture before it was turned: the box around its four corners turned back."""
    if not angle:
        return box
    t = math.radians(angle)
    cos, sin = math.cos(t), math.sin(t)
    cx, cy = width / 2, height / 2
    xs, ys = [], []
    for x, y in ((box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])):
        u, v = x - cx, y - cy
        xs.append(u * cos - v * sin + cx)
        ys.append(u * sin + v * cos + cy)
    return min(xs), min(ys), max(xs), max(ys)


def read_area(path: Path, password: str, number: int, clip: tuple, language: str,
              doubtful: float = DOUBTFUL) -> PageResult:
    """Only the area CLIP of page NUMBER of the PDF at PATH read, in LANGUAGE (which may be another than that of
    the rest of the page: a quotation in Greek), with the user's words and the resolution of the settings; the
    words placed on the page. (In this process: an area is quick.)"""
    if not available():
        raise OcrError(tr("tesseract is not installed: there is no OCR"))
    names = parse_languages(language)
    with tempfile.TemporaryDirectory(prefix="py-pdftools-tessdata-") as folder:
        tessdata = str(tessdata_for(names, Path(folder)))
        words = ""
        if user_words():
            words = str(Path(folder) / WORDS_FILE)
            Path(words).write_text("\n".join(user_words()) + "\n", encoding="utf-8")
        # (más resolución que la página entera: una zona pequeña, a menudo una letra distinta)
        return read_page(str(path), password, number, "+".join(names), tessdata, False,
                         max(setting("ocr_dpi", DPI), 400), doubtful, 6, words, False, clip)


def invisible_only(page: pymupdf.Page, clip: tuple) -> bool:
    """Whether the text of PAGE in CLIP is all invisible (the text an earlier OCR wrote), or there is none."""
    area = pymupdf.Rect(clip)
    for span in page.get_texttrace():
        # (type 3: texto invisible; los demás se dibujan)
        if span.get("type") != 3 and pymupdf.Rect(span["bbox"]).intersects(area) and \
                any(c[0] > 32 for c in span.get("chars", ())):
            return False
    return True


def clear_area(page: pymupdf.Page, clip: tuple) -> None:
    """The text in CLIP of PAGE taken out (only the text: pictures and drawings stay), before it is read again."""
    page.add_redact_annot(pymupdf.Rect(clip) * page.derotation_matrix)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)


def blank(page: pymupdf.Page) -> bool:
    """Whether PAGE is blank: hardly any dark pixel, on a small drawing of it (in grey)."""
    pix = page.get_pixmap(matrix=pymupdf.Matrix(0.5, 0.5), colorspace=pymupdf.csGRAY, alpha=False)
    data = pix.samples
    # (oscuro: por debajo de la mitad; el papel amarillento de un escaneo no cuenta)
    dark = sum(1 for v in data if v < 128)
    return dark < INK * max(1, len(data))


def read_page(path: str, password: str, number: int, language: str, tessdata: str, rotate: bool = False,
              dpi: int = DPI, doubtful: float = DOUBTFUL, psm: int = 3, words: str = "",
              skip_blank: bool = False, clip: tuple | None = None, clean: tuple = (False, False, False)) -> PageResult:
    """Page NUMBER of the PDF at PATH read by tesseract in LANGUAGE ('lat+spa'), with the models of TESSDATA;
    turned first, if ROTATE and it lies sideways or upside down. (Run in a process of its own: see run.)"""
    doc = pymupdf.open(path)
    try:
        if doc.needs_pass:
            doc.authenticate(password)
        page = doc[number]
        if skip_blank and blank(page):
            return PageResult(number, 0, ())  # (nothing to read: tesseract isn't asked)
        turn = orientation(page, tessdata) if rotate else 0
        if turn:
            # (only in this copy, to read it upright; write_words turns the page of the document too)
            page.set_rotation((page.rotation + turn) % 360)
        # CLIP: solo esa zona (x0 y0 x1 y1, como se muestra la página); las cajas se llevan luego a la página
        area = pymupdf.Rect(clip) & page.rect if clip is not None else None
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, clip=area)
        dx, dy = (area.x0, area.y0) if area is not None else (0.0, 0.0)
        # (the table of words asked for with -c, not with the config file 'tsv': that one is in tesseract's own
        # tessdata folder, not in the folder of links given with --tessdata-dir)
        # Las palabras del usuario (WORDS, un archivo): tesseract las prefiere, y no cuentan como dudosas
        mine = _folded(Path(words).read_text(encoding="utf-8").splitlines()) if words else set()
        extra = ["--user-words", words] if words else []
        # Limpia antes, si se pidió (CLEAN: enderezar, quitar motas, blanco y negro); el giro se deshace abajo
        image, angle = cleaned(pix.tobytes("png"), *clean) if any(clean) else (pix.tobytes("png"), 0.0)
        tsv = _tesseract(image, ["-l", language, "--tessdata-dir", tessdata, "--psm", str(psm),
                                 *extra, "-c", "tessedit_create_tsv=1"])
        scale = 72 / dpi
        words = []
        for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
            text = (row.get("text") or "").strip()
            try:
                level, confidence = int(row["level"]), float(row["conf"])
                left, top, width, height = (int(row[k]) for k in ("left", "top", "width", "height"))
                line = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
            except (KeyError, TypeError, ValueError):
                continue
            # Nivel 5: una palabra. Una confianza de -1 marca bloques sin texto.
            if level != 5 or not text or confidence < 0:
                continue
            if mine and known(text, mine):
                confidence = max(confidence, 100.0)  # (one of the user's own: never doubtful)
            if angle:
                # (la caja, del dibujo enderezado al de la página como está)
                x0, y0, x1, y1 = back_from_turn((left, top, left + width, top + height), angle, pix.width,
                                                pix.height)
                left, top, width, height = int(x0), int(y0), int(x1 - x0), int(y1 - y0)
            crop = b""
            if confidence < doubtful:
                # (the word with a margin around it, as it is on the page: to be checked)
                box = pymupdf.IRect(left - 12, top - 8, left + width + 12, top + height + 8) & pix.irect
                if not box.is_empty:
                    part = pymupdf.Pixmap(pymupdf.csGRAY, box, False)
                    part.copy(pix, box)
                    crop = part.tobytes("png")
            words.append(Word(text, (dx + left * scale, dy + top * scale, dx + (left + width) * scale,
                                     dy + (top + height) * scale), confidence, line, crop))
        return PageResult(number, turn, tuple(words))
    finally:
        doc.close()


def processes(count: int) -> int:
    """How many pages run() reads at once, of COUNT: as Settings > OCR says, or half the processors (tesseract
    uses two threads of its own)."""
    return max(1, min(count, setting("ocr_workers", 0) or (os.cpu_count() or 2) // 2))


def run(path: Path, password: str, pages: list[int], language: str, *, rotate: bool = False,
        doubtful: float = DOUBTFUL, workers: int | None = None, dpi: int | None = None, psm: int | None = None,
        progress: Callable[[int, int], bool] | None = None) -> list[PageResult]:
    """Read PAGES (0-based) of the PDF at PATH (see read_page), several at once, in processes of their
    own. PROGRESS(done, of), if given, is told often (also while a page is being read), and stops it all by
    returning False (OcrError). DPI, PSM, WORKERS: as Settings > OCR says, if not given. The results, in the
    order of the pages."""
    dpi, psm, workers = (dpi or setting("ocr_dpi", DPI), psm or setting("ocr_psm", 3),
                         workers or setting("ocr_workers", 0) or None)
    from .config import get as config_get

    skip_blank = bool(config_get("ocr_skip_blank"))
    clean = (bool(config_get("ocr_deskew")), bool(config_get("ocr_despeckle")), bool(config_get("ocr_binarize")))
    # (un valor escrito a mano fuera de lo que tesseract entiende: el de siempre)
    dpi = dpi if 72 <= dpi <= 1200 else DPI
    psm = psm if psm in LAYOUTS else 3
    if not available():
        raise OcrError(tr("tesseract is not installed: there is no OCR"))
    names = parse_languages(language)
    if rotate and not has_osd():
        raise OcrError(tr("the orientation of the pages can't be found: tesseract's osd model is not there "
                          "(it can be downloaded with the settings, or py-pdftools ocr --download osd)"))
    if not pages:
        return []
    workers = workers or processes(len(pages))
    results: dict[int, PageResult] = {}
    with tempfile.TemporaryDirectory(prefix="py-pdftools-tessdata-") as folder:
        tessdata = str(tessdata_for(names, Path(folder), osd=rotate))
        # (las palabras del usuario, en una copia junto a los modelos: los procesos la leen de allí)
        words = ""
        if user_words():
            words = str(Path(folder) / WORDS_FILE)
            Path(words).write_text("\n".join(user_words()) + "\n", encoding="utf-8")
        # Spawn, not fork: the program may have Qt running, whose state a forked child would inherit.
        pool = ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))
        try:
            futures = {pool.submit(read_page, str(path), password, n, "+".join(names), tessdata, rotate,
                                   dpi, doubtful, psm, words, skip_blank, None, clean): n for n in pages}
            waiting = set(futures)
            while waiting:
                if progress is not None and not progress(len(results), len(pages)):
                    raise OcrError(tr("Stopped"))
                done, waiting = wait(waiting, timeout=0.1, return_when=FIRST_COMPLETED)
                for future in done:
                    try:
                        results[futures[future]] = future.result()
                    except OcrError:
                        raise
                    except Exception as e:  # (a process that died, a page that can't be drawn)
                        raise OcrError(tr("page {page} could not be read: {error}", page=futures[future] + 1,
                                          error=e)) from None
            if progress is not None:
                progress(len(results), len(pages))
        finally:
            # (stopped or failed: the pages not yet read are not read; those being read end with their process)
            pool.shutdown(wait=True, cancel_futures=True)
    return [results[n] for n in sorted(results)]


# ----------------------------------------------------------------- the text, on the page

def scanned(page: pymupdf.Page) -> bool:
    """Whether PAGE is a scan: it has images, and no text."""
    # Las imágenes primero: mirarlas es barato, y una página sin imágenes no es un escaneo; leer el texto de
    # cada página de un libro hecho de texto costaba casi medio segundo cada mil páginas al entrar al modo OCR.
    return bool(page.get_images()) and not page.get_text("text").strip()


def read_before(page: pymupdf.Page) -> bool:
    """Whether PAGE is a scan read before: it has images, and text, but all of it invisible (an earlier OCR, of
    this program or another). Such a page can be read again (see to_read); one with visible text never is."""
    if not page.get_images() or not page.get_text("text").strip():
        return False
    return invisible_only(page, tuple(page.rect))


def to_read(page: pymupdf.Page, again: bool = False, force: bool = False) -> bool:
    """Whether OCR reads PAGE: a scan without text; with AGAIN, also one read before (see read_before); with
    FORCE, any page, also one with visible text (made a picture of itself first: see write_words)."""
    return force or scanned(page) or (again and read_before(page))


def visible_text(page: pymupdf.Page) -> bool:
    """Whether PAGE has text that is drawn (not only the invisible text of an OCR)."""
    return bool(page.get_text("text").strip()) and not invisible_only(page, tuple(page.rect))


def write_words(page: pymupdf.Page, result: PageResult, corrections: dict[int, str] | None = None,
                force: bool = False) -> int:
    """Put the words of RESULT on PAGE, invisible, where its picture shows them (turning the page first,
    as it was turned to be read). CORRECTIONS: {index of a word: its text as corrected ('' leaves it
    out)}. Returns how many words were written."""
    # Forzada, una página con texto visible se vuelve antes una imagen de sí misma, como hace OCRmyPDF: su texto no
    # puede quitarse sin quitar lo que se ve; sus anotaciones y campos quedan encima, como estaban
    if force and visible_text(page):
        from ..pages.rasterize import Options, rasterize_page

        doc, number = page.parent, page.number
        rasterize_page(doc, number, Options(dpi=setting("ocr_dpi", 300), fmt="jpg", quality=90),
                       keep_annotations=True)
        page = doc[number]
    # Leída otra vez: el texto invisible de antes sale primero, o estaría dos veces (una página con texto visible
    # no llega aquí sin FORCE: see to_read)
    if read_before(page):
        clear_area(page, tuple(page.rect))
    if result.rotate:
        page.set_rotation((page.rotation + result.rotate) % 360)
    from . import hiddentext

    words = []
    for i, word in enumerate(result.words):
        text = (corrections or {}).get(i, word.text).strip()
        if not text:
            continue
        x0, y0, x1, y1 = word.rect
        # Un 85 % de la altura de la caja se acerca al cuerpo de la letra; la línea base queda a un 20 % del fondo.
        words.append((text, word.rect, max((y1 - y0) * 0.85, 1)))
    # Invisible (render mode 3), searchable and copyable, as wide as in the picture; in a font that has every
    # script, not the PDF's Helvetica, which turned Greek or Cyrillic into dots (see hiddentext.py)
    return hiddentext.write(page, words)


# ----------------------------------------------------------------- better models

def download(names: list[str], progress: Callable[[int, int], bool] | None = None) -> list[Path]:
    """Download the most accurate models (tessdata_best) of NAMES ('lat', 'osd'...) into own_tessdata.
    PROGRESS(bytes so far, bytes in all, or 0 if not known), if given, stops it by returning False."""
    import urllib.request  # (aquí: cargarlo cuesta unos milisegundos a cada arranque de la ventana)

    folder = own_tessdata()
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for name in names:
        if not LANGUAGE.fullmatch(name):
            raise OcrError(tr("{name} is not a language of tesseract", name=name))
        target = folder / f"{name}.traineddata"
        part = target.with_suffix(".part")
        try:
            # (a plain request: nothing about the user goes with it)
            request = urllib.request.Request(BEST_URL.format(name=name), headers={"User-Agent": "py-pdftools"})
            with urllib.request.urlopen(request, timeout=60) as answer, part.open("wb") as out:
                total, done = int(answer.headers.get("Content-Length") or 0), 0
                while chunk := answer.read(1 << 16):
                    out.write(chunk)
                    done += len(chunk)
                    if progress is not None and not progress(done, total):
                        raise OcrError(tr("Stopped"))
            os.replace(part, target)
        except OcrError:
            part.unlink(missing_ok=True)
            raise
        except OSError as e:  # (urllib's errors are OSErrors: no such language, no connection)
            part.unlink(missing_ok=True)
            reason = tr("there is no such language") if "404" in str(e) else str(e)
            raise OcrError(tr("{name} could not be downloaded: {error}", name=name, error=reason)) from None
        made.append(target)
    return made


def downloaded_at(name: str) -> float | None:
    """When the model NAME was downloaded (a time of time.time()), None if it wasn't."""
    target = own_tessdata() / f"{name}.traineddata"
    return target.stat().st_mtime if target.exists() else None

