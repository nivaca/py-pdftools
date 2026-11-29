"""Lo que hay dentro de un PDF, como el inspector de objetos de PDF4QT y mutool audit: cuántos objetos de cada
clase tiene y cuántos bytes ocupan (Estadísticas), y cada objeto con sus claves, para recorrerlo como un árbol
(gui/inspector.py). Se lee con pikepdf, sin cambiar nada."""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from pathlib import Path

import pikepdf

from .interface import N_, tr

PREVIEW = 64 * 1024  # bytes of a stream shown at most
# (clave, nombre): las clases de objetos de las estadísticas, en este orden
KINDS = [("page", N_("Pages")), ("content", N_("Content of the pages")), ("image", N_("Pictures")),
         ("form", N_("Forms (groups of drawings)")), ("font", N_("Fonts")), ("fontfile", N_("Embedded fonts")),
         ("annot", N_("Annotations")), ("structure", N_("Structure (tags)")),
         ("xref", N_("Cross-reference and object streams")), ("stream", N_("Other streams")),
         ("other", N_("Other objects"))]


class InspectError(Exception):
    pass


def open_pdf(path: Path, password: str = "") -> pikepdf.Pdf:
    try:
        return pikepdf.open(path, password=password)
    except pikepdf.PasswordError:
        raise InspectError(tr("{path}: wrong password", path=path)) from None
    except (pikepdf.PdfError, OSError) as e:
        raise InspectError(tr("{path} cannot be read: {error}", path=path, error=e)) from None


@dataclasses.dataclass
class Stats:
    """The objects of a PDF by kind: {kind: [count, bytes of their streams as stored]}."""
    kinds: dict[str, list[int]]
    objects: int
    size: int
    version: str
    encrypted: bool


def _name(obj, key: str) -> str:
    try:
        value = obj.get(key)
    except (pikepdf.PdfError, AttributeError, TypeError):
        return ""
    return str(value) if isinstance(value, pikepdf.Name) else ""


def stats(path: Path, password: str = "") -> Stats:
    """How many objects of each kind PATH has, and the bytes of their streams."""
    with open_pdf(path, password) as pdf:
        contents, fontfiles = set(), set()
        for page in pdf.pages:
            found = page.obj.get("/Contents")
            for c in (found if isinstance(found, pikepdf.Array) else [found] if found is not None else []):
                if c.is_indirect:
                    contents.add(c.objgen)
        kinds = {k: [0, 0] for k, _ in KINDS}
        total = 0
        for obj in pdf.objects:
            if not isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
                continue
            total += 1
            if _name(obj, "/Type") == "/FontDescriptor":
                for key in ("/FontFile", "/FontFile2", "/FontFile3"):
                    if key in obj and obj[key].is_indirect:
                        fontfiles.add(obj[key].objgen)
        for obj in pdf.objects:
            if not isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
                continue
            kind = _kind(obj, contents, fontfiles)
            kinds[kind][0] += 1
            if isinstance(obj, pikepdf.Stream):
                try:
                    kinds[kind][1] += int(obj.stream_dict.get("/Length", 0))
                except (TypeError, ValueError, pikepdf.PdfError):
                    pass
        return Stats(kinds, total, path.stat().st_size, str(pdf.pdf_version), pdf.is_encrypted)


def _kind(obj, contents: set, fontfiles: set) -> str:
    kind, sub = _name(obj, "/Type"), _name(obj, "/Subtype")
    if obj.objgen in contents:
        return "content"
    if obj.objgen in fontfiles:
        return "fontfile"
    if kind == "/Page":
        return "page"
    if sub == "/Image":
        return "image"
    if sub == "/Form":
        return "form"
    if kind in ("/Font", "/FontDescriptor"):
        return "font"
    if kind == "/Annot" or (sub and "/Rect" in obj and "/P" in obj):
        return "annot"
    if kind in ("/StructElem", "/StructTreeRoot", "/MCR", "/OBJR") or "/K" in obj and "/S" in obj:
        return "structure"
    if kind in ("/XRef", "/ObjStm"):
        return "xref"
    return "stream" if isinstance(obj, pikepdf.Stream) else "other"


# ----------------------------------------------------------------- objects, one by one

def kind_of(obj) -> str:
    """The kind of OBJ, as a word to show (Dictionary, Array, Stream, Name...)."""
    if isinstance(obj, pikepdf.Stream):
        return tr("Stream")
    if isinstance(obj, pikepdf.Dictionary):
        return tr("Dictionary")
    if isinstance(obj, pikepdf.Array):
        return tr("Array")
    if isinstance(obj, pikepdf.Name):
        return tr("Name")
    if isinstance(obj, (pikepdf.String, str, bytes)):
        return tr("String")
    if isinstance(obj, bool):
        return tr("Boolean")
    if isinstance(obj, (int, float, Decimal)):
        return tr("Number")
    if obj is None:
        return tr("Null")
    return type(obj).__name__


def summary(obj, most: int = 80) -> str:
    """OBJ in one short line: its value, or its type and size (with /Type and /Subtype, if it has them)."""
    if isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
        words = [w for w in (_name(obj, "/Type"), _name(obj, "/Subtype")) if w]
        size = len(obj.keys())
        text = " ".join(words) + (" " if words else "") + tr("({count} keys)", count=size)
        if isinstance(obj, pikepdf.Stream):
            text += ", " + tr("{bytes} bytes", bytes=obj.stream_dict.get("/Length", "?"))
        return text
    if isinstance(obj, pikepdf.Array):
        return tr("[{count} items]", count=len(obj))
    if isinstance(obj, pikepdf.String):
        try:
            text = str(obj)
        except UnicodeDecodeError:
            text = bytes(obj).hex()
        text = "(" + text + ")"
    elif isinstance(obj, pikepdf.Name):
        text = str(obj)
    elif isinstance(obj, bool):
        text = "true" if obj else "false"
    elif obj is None:
        text = "null"
    else:
        text = str(obj)
    return text if len(text) <= most else text[:most - 1] + "…"


def children(obj) -> list[tuple[str, object]]:
    """The parts of OBJ: (key, value) of a dictionary or a stream's dictionary, (index, value) of an array."""
    if isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
        return [(k, obj.get(k)) for k in sorted(obj.keys())]
    if isinstance(obj, pikepdf.Array):
        return [(str(i), v) for i, v in enumerate(obj)]
    return []


def has_children(obj) -> bool:
    return isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream, pikepdf.Array)) and len(children(obj)) > 0


def text_of(obj) -> str:
    """OBJ written as in the file (the references inside it not followed), for the details."""
    try:
        if not hasattr(obj, "unparse"):
            return summary(obj, 10000)
        # (de un flujo, su diccionario: unparse daría solo la referencia)
        body = obj.stream_dict if isinstance(obj, pikepdf.Stream) else obj
        # (resolved: el objeto mismo, no su referencia; las referencias dentro de él quedan como tales)
        text = body.unparse(resolved=True).decode("latin-1")
    except (pikepdf.PdfError, TypeError, ValueError):
        return summary(obj, 10000)
    if isinstance(obj, pikepdf.Stream):
        text += "\nstream … endstream"
    if getattr(obj, "is_indirect", False):
        text = f"{obj.objgen[0]} {obj.objgen[1]} obj\n{text}\nendobj"
    return text


def stream_data(obj: pikepdf.Stream) -> tuple[bytes, bool]:
    """The data of the stream OBJ: decoded if pikepdf can (else as stored), and whether it was decoded."""
    try:
        return obj.read_bytes(), True
    except (pikepdf.PdfError, NotImplementedError, ValueError):
        return obj.read_raw_bytes(), False


def readable(data: bytes) -> str | None:
    """DATA as text, if it is mostly text (a page's content, a script); else None."""
    sample = data[:PREVIEW]
    if not sample:
        return ""
    printable = sum(1 for b in sample if 32 <= b < 127 or b in (9, 10, 13))
    if printable / len(sample) < 0.9:
        return None
    return sample.decode("latin-1") + ("\n…" if len(data) > PREVIEW else "")


def hex_dump(data: bytes, most: int = 4096) -> str:
    """The first bytes of DATA, sixteen to a line, in hexadecimal and as characters."""
    lines = []
    for at in range(0, min(len(data), most), 16):
        row = data[at:at + 16]
        lines.append(f"{at:08x}  {row.hex(' '):<47}  " + "".join(chr(b) if 32 <= b < 127 else "." for b in row))
    if len(data) > most:
        lines.append("…")
    return "\n".join(lines)
