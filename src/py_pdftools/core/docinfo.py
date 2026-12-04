"""What File > PDF properties shows of a document: its metadata and what it is (the PDF version, its pages
and their size, the file, encryption, permissions, whether it is tagged or linearized, has a form, layers,
attachments, signatures), and the fonts it uses. Nothing here uses Qt.

Each item of properties() is (heading, label, value), the label and the heading in English, to be translated
where they are shown; the values are written as the window shows them (dates, sizes)."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from .interface import N_, ntr, tr

DOCUMENT, FILE, CONTENTS, SECURITY = N_("Document"), N_("File"), N_("Contents"), N_("Security")
# (the permissions of PDF, with their names: those a document without them doesn't allow are shown as such)
PERMISSIONS = [(pymupdf.PDF_PERM_PRINT, N_("Print")), (pymupdf.PDF_PERM_PRINT_HQ, N_("Print in high quality")),
               (pymupdf.PDF_PERM_COPY, N_("Copy text and pictures")),
               (pymupdf.PDF_PERM_ANNOTATE, N_("Add comments and fill in forms")),
               (pymupdf.PDF_PERM_FORM, N_("Fill in forms")), (pymupdf.PDF_PERM_ASSEMBLE, N_("Insert, delete and turn pages")),
               (pymupdf.PDF_PERM_MODIFY, N_("Change the document in other ways"))]
_SUBSET = re.compile(r"^[A-Z]{6}\+")  # (el prefijo de una fuente reducida a los caracteres usados: ABCDEF+)


def pdf_date(value: str) -> str:
    """A date of PDF (D:20261121111434-05'00') as 2026-11-21 11:14:34 −05:00; as it is if it can't be read."""
    m = re.match(r"D?:?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Zz+-])?(\d{2})?'?(\d{2})?", value or "")
    if not m:
        return value or ""
    y, mo, d, h, mi, s, sign, oh, om = m.groups()
    text = "-".join(p for p in (y, mo, d) if p)
    if h:
        text += f" {h}:{mi or '00'}:{s or '00'}"
        if sign in ("Z", "z"):
            text += " UTC"
        elif sign:
            text += f" {sign.replace('-', '−')}{oh or '00'}:{om or '00'}"
    return text


def file_size(size: int) -> str:
    """SIZE in bytes as 2.3 MB, 840 KB or 512 bytes."""
    if size >= 1024 * 1024:
        return f"{size / 1024 / 1024:.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return ntr("{count} byte", "{count} bytes", size)


# Los nombres del papel, como los muestra la ventana (las medidas, las de la imposición: impose/units.py)
PAPER_NAMES = {"a0": "A0", "a1": "A1", "a2": "A2", "a3": "A3", "a4": "A4", "a5": "A5", "a6": "A6", "b4": "B4",
               "b5": "B5", "sra3": "SRA3", "letter": "US Letter", "legal": "US Legal", "tabloid": "Tabloid",
               "executive": "Executive", "statement": "Statement"}
SIZES_LISTED = 4  # (when the pages differ: the commonest sizes, with how many pages have each)


def paper_name(width: float, height: float) -> tuple[str, bool]:
    """The name of the paper of a page WIDTH × HEIGHT points ('' if it has none), and whether it lies across
    (landscape). Within two points, as sizes are often rounded."""
    from ..impose.units import PAPER_SIZES

    for key, name in PAPER_NAMES.items():
        w, h = PAPER_SIZES[key]
        if abs(width - w) <= 2 and abs(height - h) <= 2:
            return name, False
        if abs(width - h) <= 2 and abs(height - w) <= 2:
            return name, True
    return "", False


def _inch(points: float) -> str:
    return f"{points / 72:.2f}".rstrip("0").rstrip(".")  # (8.5, 11, 8.27)


def page_size(rect: pymupdf.Rect) -> str:
    """The size of a page as A4 (210 × 297 mm), US Letter (8.5 × 11 in), or 200 × 300 mm (7.87 × 11.81 in)."""
    w, h = rect.width, rect.height
    mm = f"{w * 25.4 / 72:.0f} × {h * 25.4 / 72:.0f} mm"
    inches = f"{_inch(w)} × {_inch(h)} in"
    name, across = paper_name(w, h)
    if not name:
        return f"{mm} ({inches})"
    name = tr("{paper}, landscape", paper=name) if across else name
    # (los papeles de América, en pulgadas; los demás, en milímetros)
    return f"{name} ({inches if name.startswith(('US', 'Tabloid', 'Executive', 'Statement')) else mm})"


def page_sizes(doc: pymupdf.Document) -> str:
    """The size of the pages of DOC; when they differ, the commonest, each with how many pages have it."""
    found: dict[tuple[int, int], list] = {}
    for page in doc:
        r = page.rect
        found.setdefault((round(r.width), round(r.height)), [r, 0])[1] += 1
    if len(found) == 1:
        return page_size(next(iter(found.values()))[0])
    ranked = sorted(found.values(), key=lambda item: -item[1])
    parts = [ntr("{size}: {count} page", "{size}: {count} pages", count, size=page_size(r))
             for r, count in ranked[:SIZES_LISTED]]
    rest = sum(count for _, count in ranked[SIZES_LISTED:])
    if rest:
        parts.append(ntr("others: {count} page", "others: {count} pages", rest))
    return "; ".join(parts)


def licence(xmp: str) -> str:
    """The licence a document declares in its XMP (XMP): its rights (dc:rights), its terms of use
    (xmpRights:UsageTerms) and the address of the licence (xmpRights:WebStatement, or Creative Commons'
    cc:license); '' if it declares none."""
    import xml.etree.ElementTree as ET

    if not xmp.strip():
        return ""
    try:
        root = ET.fromstring(xmp.encode("utf-8") if isinstance(xmp, str) else xmp)
    except ET.ParseError:
        return ""
    found: list[str] = []

    def texts(tag: str) -> list[str]:
        out = []
        for el in root.iter():
            if el.tag.endswith("}" + tag):
                # (un texto propio, o los de su lista: rdf:Alt de idiomas, rdf:Bag...)
                out += [t.strip() for t in [el.text or "", *(li.text or "" for li in el.iter() if li is not el)]
                        if t and t.strip()]
                for key, value in el.attrib.items():
                    if key.endswith("}resource") and value.strip():
                        out.append(value.strip())
            for key, value in el.attrib.items():
                if key.endswith("}" + tag) and value.strip():
                    out.append(value.strip())
        return out

    for tag in ("rights", "UsageTerms", "WebStatement", "license"):
        for text in texts(tag):
            if text not in found:
                found.append(text)
    return " · ".join(found)


# Los espacios de nombres XMP de las normas ISO que un PDF declara seguir
NS_PDFA = "http://www.aiim.org/pdfa/ns/id/"
NS_PDFX = "http://www.npes.org/pdfx/ns/id/"
NS_PDFUA = "http://www.aiim.org/pdfua/ns/id/"
NS_PDFE = "http://www.aiim.org/pdfe/ns/id/"


def _xmp_values(xmp: str) -> dict[tuple[str, str], str]:
    """{(namespace, name): value} of the simple properties of XMP, written as elements or as attributes."""
    import xml.etree.ElementTree as ET

    found: dict[tuple[str, str], str] = {}
    try:
        root = ET.fromstring(xmp.encode("utf-8"))
    except ET.ParseError:
        return found
    for el in root.iter():
        # (rdf:Description pdfaid:part="2"..., o <pdfaid:part>2</pdfaid:part>)
        for key, value in el.attrib.items():
            if key.startswith("{"):
                ns, name = key[1:].split("}", 1)
                found.setdefault((ns, name), value.strip())
        if el.tag.startswith("{") and (el.text or "").strip() and not len(el):
            ns, name = el.tag[1:].split("}", 1)
            found.setdefault((ns, name), el.text.strip())
    return found


def standards(doc: pymupdf.Document) -> list[str]:
    """The ISO standards DOC says it follows, as their names: PDF/A-2b, PDF/X-4, PDF/UA-1, PDF/E-1. Said, not
    checked: a file can claim one and not conform."""
    if not doc.is_pdf:
        return []
    try:
        xmp = doc.get_xml_metadata() or ""
    except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):
        xmp = ""
    values = _xmp_values(xmp) if xmp.strip() else {}
    found = []
    part = values.get((NS_PDFA, "part"), "")
    if part:
        # (PDF/A-4 puede no llevar nivel: e o f, o ninguno)
        found.append(f"PDF/A-{part}{values.get((NS_PDFA, 'conformance'), '').lower()}")
    # PDF/X: en el XMP, o (PDF/X-1a, X-3) solo en el diccionario Info del archivo
    pdfx = values.get((NS_PDFX, "GTS_PDFXVersion"), "")
    if not pdfx:
        try:
            kind, xref = doc.xref_get_key(-1, "Info")
            if kind == "xref":
                kind, value = doc.xref_get_key(int(xref.split()[0]), "GTS_PDFXVersion")
                if kind == "string":
                    pdfx = value.strip()
        except (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase):  # (an Info that MuPDF can't read)
            pass
    if pdfx:
        found.append(pdfx)
    if values.get((NS_PDFUA, "part")):
        found.append(f"PDF/UA-{values[(NS_PDFUA, 'part')]}")
    if values.get((NS_PDFE, "ISO_PDFEVersion")):
        found.append(values[(NS_PDFE, "ISO_PDFEVersion")])
    return found


def _catalog_has(doc: pymupdf.Document, key: str) -> str:
    """The value of KEY in the catalog of DOC ('' if it hasn't it)."""
    kind, value = doc.xref_get_key(doc.pdf_catalog(), key)
    return "" if kind == "null" else value


def properties(doc: pymupdf.Document, path: str | Path | None = None) -> list[tuple[str, str, str]]:
    """[(heading, label, value)] of DOC (opened from PATH, if given)."""
    meta = doc.metadata or {}
    yes, no = tr("Yes"), tr("No")
    items = [(DOCUMENT, N_("Title"), meta.get("title", "")), (DOCUMENT, N_("Subject"), meta.get("subject", "")),
             (DOCUMENT, N_("Author"), meta.get("author", "")), (DOCUMENT, N_("Keywords"), meta.get("keywords", "")),
             (DOCUMENT, N_("Made with"), meta.get("creator", "")),
             (DOCUMENT, N_("Turned into PDF by"), meta.get("producer", "")),
             (DOCUMENT, N_("Created"), pdf_date(meta.get("creationDate", ""))),
             (DOCUMENT, N_("Last changed"), pdf_date(meta.get("modDate", "")))]
    # (la licencia que declara su XMP: la de los artículos de los repositorios abiertos, por ejemplo)
    if doc.is_pdf:
        try:
            declared = licence(doc.get_xml_metadata() or "")
        except (RuntimeError, ValueError):
            declared = ""
        if declared:
            items.append((DOCUMENT, N_("Licence"), declared))
    if path is not None:
        p = Path(path)
        items.append((FILE, N_("Name"), p.name))
        items.append((FILE, N_("Folder"), str(p.parent)))
        try:
            items.append((FILE, N_("Size"), file_size(p.stat().st_size)))
        except OSError:
            pass
    items.append((FILE, N_("PDF version"), (meta.get("format") or "").replace("PDF ", "")))
    pdf = doc.is_pdf
    if pdf:
        # (lo que el archivo dice seguir, no lo comprobado: Herramientas > Comprobar el archivo, o la conversión)
        items.append((FILE, N_("Standards it claims"), ", ".join(standards(doc)) or tr("None")))
    items.append((FILE, N_("Linearized (fast web view)"), yes if pdf and doc.is_fast_webaccess else no))
    items.append((CONTENTS, N_("Pages"), str(doc.page_count)))
    if doc.page_count:
        items.append((CONTENTS, N_("Page size"), page_sizes(doc)))
    if pdf:
        items.append((CONTENTS, N_("Tagged (structure for accessibility)"),
                      yes if "/Marked true" in _catalog_has(doc, "MarkInfo") or _catalog_has(doc, "StructTreeRoot")
                      else no))
        items.append((CONTENTS, N_("Form fields"), yes if doc.is_form_pdf else no))
        layers = doc.layer_ui_configs() or []
        items.append((CONTENTS, N_("Layers"), str(len(layers)) if layers else no))
        items.append((CONTENTS, N_("Attached files"), str(doc.embfile_count()) if doc.embfile_count() else no))
        signed = any(w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE and w.field_value
                     for page in doc for w in page.widgets() or [])
        items.append((CONTENTS, N_("Digital signatures"), yes if signed else no))
        toc = doc.get_toc(simple=True)
        items.append((CONTENTS, N_("Bookmarks"), str(len(toc)) if toc else no))
    encryption = meta.get("encryption")
    items.append((SECURITY, N_("Encrypted"), encryption or no))
    if pdf and doc.permissions != -1:
        refused = [tr(name) for flag, name in PERMISSIONS if not doc.permissions & flag]
        items.append((SECURITY, N_("Not allowed"), ", ".join(refused) if refused else tr("Nothing")))
    return items


def fonts(doc: pymupdf.Document) -> list[dict]:
    """The fonts DOC uses: [{'name', 'type', 'encoding', 'embedded', 'subset', 'pages'}], by name; 'pages' is
    the list of the page numbers (from 1) that use it."""
    found: dict[int, dict] = {}
    for page in doc:
        for xref, ext, kind, base, _, encoding, *_ in page.get_fonts(full=True):
            font = found.get(xref)
            if font is None:
                name = base or ""
                font = found[xref] = {"name": _SUBSET.sub("", name) or tr("(no name)"), "type": kind,
                                      "encoding": encoding, "embedded": ext not in ("n/a", ""),
                                      "subset": bool(_SUBSET.match(name)), "pages": []}
            if page.number + 1 not in font["pages"]:
                font["pages"].append(page.number + 1)
    # Una misma fuente puede estar varias veces en el archivo (un subconjunto por página, o por capítulo):
    # se muestra una vez, con todas sus páginas.
    merged: dict[tuple, dict] = {}
    for font in found.values():
        key = (font["name"], font["type"], font["encoding"], font["embedded"], font["subset"])
        if key in merged:
            merged[key]["pages"] = sorted(set(merged[key]["pages"]) | set(font["pages"]))
        else:
            merged[key] = font
    return sorted(merged.values(), key=lambda f: (f["name"].lower(), f["type"]))


def page_ranges(pages: list[int]) -> str:
    """[1, 2, 3, 7, 9, 10] as 1-3, 7, 9-10."""
    parts, start = [], None
    for i, n in enumerate(pages):
        if start is None:
            start = n
        if i + 1 == len(pages) or pages[i + 1] != n + 1:
            parts.append(str(start) if start == n else f"{start}-{n}")
            start = None
    return ", ".join(parts)
