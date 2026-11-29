"""La accesibilidad de un PDF, como la revisión de PDFCraft: unas reglas en grupos (el documento, el contenido,
los formularios, el texto alternativo, las tablas, las listas, los títulos, la navegación), cada una cumplida,
incumplida o por revisar a mano; un informe en HTML; y arreglos rápidos para lo sencillo (el idioma, el título que
se muestra, el orden de tabulación). No etiqueta el documento: eso es otro trabajo.

Se lee con pikepdf (la estructura) y PyMuPDF (el texto y las fuentes de las páginas)."""

from __future__ import annotations

import dataclasses
import html
from pathlib import Path

import pikepdf
import pymupdf

from .interface import N_, tr

PASS, FAIL, MANUAL, NONE = "pass", "fail", "manual", "none"  # (none: the rule doesn't apply)
GROUPS = [("document", N_("Document")), ("content", N_("Content")), ("forms", N_("Forms")),
          ("alt", N_("Alternative text")), ("tables", N_("Tables")), ("lists", N_("Lists")),
          ("headings", N_("Headings")), ("navigation", N_("Navigation"))]
STATES = {PASS: N_("Passed"), FAIL: N_("Failed"), MANUAL: N_("Check by hand"), NONE: N_("Does not apply")}
MOST_NODES = 100_000  # (elements of the structure looked at, at most)
LONG = 20  # pages: a document this long should have bookmarks


class AccessibilityError(Exception):
    pass


@dataclasses.dataclass
class Result:
    rule: str  # key
    group: str
    title: str  # (in English: tr() when shown)
    state: str
    detail: str = ""  # (already in the language of the interface)
    fix: str = ""  # the key of a quick fix (see FIXES), if there is one


def _name(value) -> str:
    return str(value) if isinstance(value, pikepdf.Name) else ""


def _elements(pdf: pikepdf.Pdf) -> list[tuple[str, pikepdf.Dictionary, int]]:
    """The elements of the structure tree, as (standard type, element, depth), in order; [] if there is none."""
    root = pdf.Root.get("/StructTreeRoot")
    if not isinstance(root, pikepdf.Dictionary):
        return []
    roles = root.get("/RoleMap") if isinstance(root.get("/RoleMap"), pikepdf.Dictionary) else {}

    def standard(kind: str) -> str:
        # (un tipo propio se lleva al estándar por /RoleMap, a veces en cadena)
        seen = set()
        while kind in roles and kind not in seen:
            seen.add(kind)
            kind = _name(roles[kind]) or kind
        return kind

    out: list[tuple[str, pikepdf.Dictionary, int]] = []
    stack = [(root.get("/K"), 0)]
    seen: set = set()
    while stack and len(out) < MOST_NODES:
        node, depth = stack.pop()
        if isinstance(node, pikepdf.Array):
            stack.extend((k, depth) for k in reversed(list(node)))
            continue
        if not isinstance(node, pikepdf.Dictionary) or "/S" not in node:
            continue
        if node.is_indirect:
            if node.objgen in seen:
                continue
            seen.add(node.objgen)
        out.append((standard(_name(node.get("/S"))), node, depth))
        if "/K" in node:
            stack.append((node.get("/K"), depth + 1))
    return out


def _kids(node: pikepdf.Dictionary) -> list[pikepdf.Dictionary]:
    found = node.get("/K")
    items = list(found) if isinstance(found, pikepdf.Array) else [found]
    return [k for k in items if isinstance(k, pikepdf.Dictionary) and "/S" in k]


def check(path: Path, password: str = "") -> list[Result]:
    """The rules, checked on the PDF at PATH."""
    try:
        pdf = pikepdf.open(path, password=password)
    except pikepdf.PasswordError:
        raise AccessibilityError(tr("{path}: wrong password", path=path)) from None
    except (pikepdf.PdfError, OSError) as e:
        raise AccessibilityError(tr("{path} cannot be read: {error}", path=path, error=e)) from None
    try:
        doc = pymupdf.open(path)
        if doc.needs_pass:
            doc.authenticate(password)
    except (RuntimeError, ValueError) as e:
        pdf.close()
        raise AccessibilityError(tr("{path} cannot be read: {error}", path=path, error=e)) from None
    with pdf, doc:
        return _rules(pdf, doc)


def _rules(pdf: pikepdf.Pdf, doc: pymupdf.Document) -> list[Result]:
    out: list[Result] = []

    def add(rule, group, title, ok, detail="", fix="", why=""):
        """A rule's result; WHY: the detail only if it fails."""
        state = ok if isinstance(ok, str) else (PASS if ok else FAIL)
        out.append(Result(rule, group, title, state, detail or (why if state == FAIL else ""),
                          fix if state == FAIL else ""))

    root = pdf.Root
    elements = _elements(pdf)
    kinds = [k for k, _, _ in elements]
    mark = root.get("/MarkInfo")
    marked = isinstance(mark, pikepdf.Dictionary) and bool(mark.get("/Marked", False))
    tagged = "/StructTreeRoot" in root and bool(elements)

    # -- El documento
    add("tagged", "document", N_("The document is tagged (it has a structure)"), tagged and marked,
        "" if tagged else tr("Without tags, a screen reader can only guess the order and the roles of the text"))
    lang = str(root.get("/Lang", "")).strip()
    add("language", "document", N_("The language of the document is set"), bool(lang),
        tr("Language: {lang}", lang=lang) if lang else tr("Screen readers and reading aloud need it"),
        fix="language")
    title = (doc.metadata or {}).get("title", "").strip()
    add("title", "document", N_("The document has a title"), bool(title),
        title if title else tr("Set it in File > Document properties"))
    prefs = root.get("/ViewerPreferences")
    shows = isinstance(prefs, pikepdf.Dictionary) and bool(prefs.get("/DisplayDocTitle", False))
    add("display-title", "document", N_("The window shows the title, not the file's name"), shows,
        fix="display-title", why=tr("Viewers show the file's name instead"))
    permissions = pdf.allow
    add("permissions", "document", N_("Assistive technology may read the text"),
        bool(getattr(permissions, "accessibility", True) or getattr(permissions, "extract", True)),
        why=tr("The protection of the file forbids it"))
    xmp = ""
    try:
        with pdf.open_metadata() as meta:
            xmp = str(meta.get("pdfuaid:part", ""))
    except Exception:  # (XMP dañado: no cuenta)
        pass
    add("pdfua", "document", N_("It says it follows PDF/UA"), PASS if xmp else MANUAL,
        tr("PDF/UA-{part}", part=xmp) if xmp else tr("Not claimed: needed only where PDF/UA is required"))

    # -- El contenido
    scanned = [n + 1 for n, page in enumerate(doc) if not page.get_text().strip() and page.get_images()]
    add("text", "content", N_("The pages have text, not only pictures of it"), not scanned,
        tr("Pages without text: {pages} (OCR can read them)", pages=_pages(scanned)) if scanned else "")
    unembedded, broken = set(), 0
    for page in doc:
        for font in page.get_fonts():
            if font[1] == "n/a" and font[2] in ("Type1", "TrueType", "Type0", "CIDFontType2", "CIDFontType0"):
                if font[3] and font[3].split("+")[-1] not in ("Helvetica", "Times-Roman", "Courier", "Symbol",
                                                                "ZapfDingbats"):
                    unembedded.add(font[3].split("+")[-1])
        broken += page.get_text().count("�")
    add("fonts", "content", N_("The fonts are embedded"), not unembedded,
        ", ".join(sorted(unembedded)[:8]) if unembedded else "")
    add("unicode", "content", N_("The text can be read as Unicode"), broken == 0,
        tr("{count} characters can't be read (fonts without a ToUnicode map)", count=broken) if broken else "")

    # -- Formularios
    fields = [w for page in doc for w in (page.widgets() or [])]
    if not fields:
        add("field-names", "forms", N_("Form fields have a description"), NONE)
    else:
        bare = [w.field_name for w in fields if not (w.field_label or "").strip()]
        add("field-names", "forms", N_("Form fields have a description"), not bare,
            tr("Without one: {names}", names=", ".join(bare[:8])) if bare else "")
    with_annots = [n for n, page in enumerate(pdf.pages) if page.obj.get("/Annots")]
    unordered = [n + 1 for n in with_annots if _name(pdf.pages[n].obj.get("/Tabs")) != "/S"]
    add("tab-order", "forms", N_("The tab order follows the structure"),
        NONE if not with_annots else not unordered,
        tr("Pages: {pages}", pages=_pages(unordered)) if unordered else "", fix="tab-order")

    # -- Texto alternativo
    figures = [e for k, e, _ in elements if k == "/Figure"]
    if not figures:
        pictures = any(page.get_images() for page in doc)
        add("figures", "alt", N_("Figures have alternative text"),
            MANUAL if pictures and not tagged else NONE,
            tr("The pictures are not tagged as figures") if pictures and not tagged else "")
    else:
        missing = sum(1 for f in figures if not str(f.get("/Alt", "")).strip())
        add("figures", "alt", N_("Figures have alternative text"), missing == 0,
            tr("{count} of {total} without it", count=missing, total=len(figures)) if missing else "")
    link_count = sum(len(page.get_links()) for page in doc)
    if not link_count:
        add("links", "alt", N_("Links are described"), NONE)
    else:
        described = sum(1 for k, _, _ in elements if k == "/Link")
        add("links", "alt", N_("Links are described"), PASS if described >= link_count else MANUAL,
            tr("{count} links; {tagged} tagged as links", count=link_count, tagged=described))

    # -- Tablas
    tables = [e for k, e, _ in elements if k == "/Table"]
    if not tables:
        add("tables", "tables", N_("Tables have header cells"), NONE)
    else:
        headless = 0
        for table in tables:
            cells = [k for k, e, _ in _elements_below(table)]
            headless += "/TH" not in cells
        add("tables", "tables", N_("Tables have header cells"), headless == 0,
            tr("{count} of {total} without any", count=headless, total=len(tables)) if headless else "")

    # -- Listas
    lists = [e for k, e, _ in elements if k == "/L"]
    if not lists:
        add("lists", "lists", N_("Lists are made of list items"), NONE)
    else:
        # (una lista sin elementos LI no dice nada al lector de pantalla)
        wrong = sum(1 for lst in lists if not any(_name(k.get("/S")) == "/LI" for k in _kids(lst)))
        add("lists", "lists", N_("Lists are made of list items"), wrong == 0,
            tr("{count} of {total} without items", count=wrong, total=len(lists)) if wrong else "")

    # -- Títulos
    levels = [int(k[2]) for k in kinds if len(k) == 3 and k.startswith("/H") and k[2].isdigit()]
    if not tagged:
        add("headings", "headings", N_("Headings go in order"), NONE)
    elif not levels:
        add("headings", "headings", N_("Headings go in order"), MANUAL if len(doc) > 2 else NONE,
            tr("No headings are tagged"))
    else:
        skips = [f"H{a}→H{b}" for a, b in zip([0] + levels, levels) if b > a + 1]
        add("headings", "headings", N_("Headings go in order"), not skips, ", ".join(skips[:6]))

    # -- Navegación
    outline = doc.get_toc(simple=True)
    add("bookmarks", "navigation", N_("A long document has bookmarks"),
        NONE if len(doc) < LONG else bool(outline),
        tr("{count} pages, no bookmarks", count=len(doc)) if len(doc) >= LONG and not outline else "")
    return out


def _elements_below(node: pikepdf.Dictionary) -> list[tuple[str, pikepdf.Dictionary, int]]:
    out, stack = [], [(node.get("/K"), 0)]
    while stack and len(out) < MOST_NODES:
        item, depth = stack.pop()
        if isinstance(item, pikepdf.Array):
            stack.extend((k, depth) for k in item)
        elif isinstance(item, pikepdf.Dictionary) and "/S" in item:
            out.append((_name(item.get("/S")), item, depth))
            stack.append((item.get("/K"), depth + 1))
    return out


def _pages(numbers: list[int]) -> str:
    text = ", ".join(str(n) for n in numbers[:12])
    return text + ("…" if len(numbers) > 12 else "")


# ----------------------------------------------------------------- quick fixes

FIXES = {"language": N_("Set the language…"), "display-title": N_("Show the title"),
         "tab-order": N_("Order the tabs by the structure")}


def fix(pdf: pikepdf.Pdf, key: str, language: str = "") -> None:
    """The quick fix KEY applied to PDF (pikepdf, changed in place)."""
    if key == "language":
        if not language.strip():
            raise AccessibilityError(tr("No language was given"))
        pdf.Root.Lang = pikepdf.String(language.strip())
    elif key == "display-title":
        if not isinstance(pdf.Root.get("/ViewerPreferences"), pikepdf.Dictionary):
            pdf.Root.ViewerPreferences = pikepdf.Dictionary()
        pdf.Root.ViewerPreferences.DisplayDocTitle = True
    elif key == "tab-order":
        for page in pdf.pages:
            if page.obj.get("/Annots"):
                page.obj.Tabs = pikepdf.Name.S
    else:
        raise AccessibilityError(f"unknown fix: {key}")


# ----------------------------------------------------------------- the report

COLOURS = {PASS: "#2e7d32", FAIL: "#c62828", MANUAL: "#b26a00", NONE: "#757575"}


def counts(results: list[Result]) -> dict[str, int]:
    return {s: sum(1 for r in results if r.state == s) for s in STATES}


def report_html(results: list[Result], name: str) -> str:
    """RESULTS as a page of HTML (in the language of the interface), for NAME."""
    found = counts(results)
    rows = []
    for key, group in GROUPS:
        mine = [r for r in results if r.group == key]
        if not mine:
            continue
        rows.append(f"<tr><th colspan='3'>{html.escape(tr(group))}</th></tr>")
        for r in mine:
            rows.append(f"<tr><td style='color:{COLOURS[r.state]};font-weight:bold'>{html.escape(tr(STATES[r.state]))}"
                        f"</td><td>{html.escape(tr(r.title))}</td><td>{html.escape(r.detail)}</td></tr>")
    summary = " · ".join(f"{tr(STATES[s])}: {found[s]}" for s in (PASS, FAIL, MANUAL))
    return ("<!DOCTYPE html>\n<html><head><meta charset='utf-8'>"
            f"<title>{html.escape(tr('Accessibility of {name}', name=name))}</title>"
            "<style>body{font-family:sans-serif;max-width:60em;margin:2em auto;padding:0 1em}"
            "table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:.4em;"
            "text-align:left;vertical-align:top}th{background:#eee}</style></head><body>"
            f"<h1>{html.escape(tr('Accessibility of {name}', name=name))}</h1><p>{html.escape(summary)}</p>"
            f"<table>{''.join(rows)}</table></body></html>\n")
