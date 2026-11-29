"""Un nombre de archivo que diga algo (como el de Stirling-PDF): los artículos descargados se llaman «download
(3).pdf» o «1-s2.0-S0010482518-main.pdf». Si el nombre del archivo no dice nada, se propone el título del documento
(el de sus metadatos, sin «Microsoft Word - …» ni extensiones) o, sin él, el título más grande de su primera
página. Guardar como y Renombrar lo ofrecen; un nombre que ya dice algo se deja."""

from __future__ import annotations

import re

import pymupdf

LONGEST = 80  # characters of a name proposed
# Palabras que no dicen nada en el nombre de una descarga
EMPTY_WORDS = {"download", "downloads", "document", "file", "untitled", "scan", "scanned", "print", "article",
               "paper", "fulltext", "full", "text", "pdf", "output", "out", "tmp", "temp", "new", "copy", "main",
               "view", "viewcontent", "content", "attachment", "doc", "image", "page", "sin", "titulo", "título",
               "documento", "archivo", "descarga", "nuevo", "copia"}
_WORD = re.compile(r"[^\W\d_]{3,}")
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def meaningless(stem: str) -> bool:
    """Whether the name STEM says nothing of the document: no word of three letters or more but the empty ones
    (download, document, scan, main...), as in download (3), 1-s2.0-S0010482518-main, scan_0012."""
    words = [w.lower() for w in _WORD.findall(stem)]
    return not [w for w in words if w not in EMPTY_WORDS]


def _clean_title(title: str) -> str:
    title = re.sub(r"^\s*Microsoft (Word|PowerPoint|Excel)\s*-\s*", "", title, flags=re.I)
    title = re.sub(r"\.(docx?|odt|pptx?|xlsx?|tex|pdf|rtf)\s*$", "", title, flags=re.I)
    return " ".join(title.split())


def _largest_heading(page: pymupdf.Page) -> str:
    """The text of the largest type on PAGE (the lines of that size, in order), if it is short enough."""
    spans = []
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            text = " ".join(s["text"].strip() for s in line["spans"] if s["text"].strip())
            size = max((s["size"] for s in line["spans"] if s["text"].strip()), default=0)
            if text:
                spans.append((round(size, 1), text))
    if not spans:
        return ""
    top = max(size for size, _ in spans)
    body = sorted(size for size, _ in spans)[len(spans) // 2]
    if top <= body * 1.15:  # (nothing larger than the body: no heading)
        return ""
    return " ".join(text for size, text in spans if size == top)[:200]


def safe(name: str) -> str:
    """NAME as a file name: no characters the systems refuse, at most LONGEST characters, cut at a word."""
    name = " ".join(_UNSAFE.sub(" ", name).split()).strip(" .")
    if len(name) > LONGEST:
        name = name[:LONGEST].rsplit(" ", 1)[0].rstrip(" .,;:-")
    return name


def suggested(doc: pymupdf.Document, stem: str) -> str:
    """The name (without extension) to propose for DOC, whose file is named STEM: STEM itself if it says
    something; else its title, or the largest heading of its first page; else STEM."""
    if not meaningless(stem):
        return stem
    title = _clean_title((doc.metadata or {}).get("title", "") or "")
    if not title or meaningless(title):
        try:
            title = _largest_heading(doc[0]) if doc.page_count else ""
        except (RuntimeError, ValueError):
            title = ""
    name = safe(title)
    return name if name and not meaningless(name) else stem
