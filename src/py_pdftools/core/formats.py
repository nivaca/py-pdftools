"""Los archivos que py-pdftools abre: los PDF; los libros electrónicos y otros documentos de páginas, que MuPDF (o
ddjvu) convierte en PDF (core/ebooks.py); y los documentos que Pandoc convierte en PDF (core/pandoc.py). De esta
lista salen el filtro del diálogo de abrir, lo que acepta la línea de comandos y lo que se suelta en la ventana, y
las asociaciones de “Abrir con” de cada sistema (el .desktop de Linux, el instalador de Windows, el Info.plist de
macOS; tests/test_formats.py comprueba que coincidan)."""

from __future__ import annotations

from pathlib import Path

# (extension, MIME type in freedesktop's shared-mime-info, or ''): what is offered in "Open with"
PDF = [("pdf", "application/pdf")]
EBOOKS = [("epub", "application/epub+zip"), ("mobi", "application/x-mobipocket-ebook"),
          ("fb2", "application/x-fictionbook+xml"), ("fbz", "application/x-zip-compressed-fb2"),
          ("cbz", "application/vnd.comicbook+zip"), ("xps", "application/vnd.ms-xpsdocument"),
          ("oxps", "application/oxps"), ("djvu", "image/vnd.djvu"), ("djv", "image/vnd.djvu")]
# (.txt is read too, as Markdown, but py-pdftools is not offered for every text file)
DOCUMENTS = [("md", "text/markdown"), ("markdown", "text/markdown"),
             ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
             ("doc", "application/msword"),
             ("odt", "application/vnd.oasis.opendocument.text"), ("html", "text/html"), ("htm", "text/html"),
             ("tex", "text/x-tex"), ("rst", "text/x-rst"), ("org", "text/org"), ("rtf", "application/rtf"),
             ("ipynb", "application/x-ipynb+json"), ("typ", ""), ("opml", "text/x-opml+xml")]
ASSOCIATED = PDF + EBOOKS + DOCUMENTS


def kind(path) -> str | None:
    """'pdf', 'ebook' (MuPDF or ddjvu make it a PDF) or 'document' (Pandoc does); None if it isn't opened."""
    from . import ebooks, pandoc

    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if ebooks.convertible(p):  # (EPUB y FB2 también los lee Pandoc: MuPDF los compone mejor en páginas)
        return "ebook"
    if pandoc.input_kind(p) is not None:
        return "document"
    return None


def openable(path) -> bool:
    return kind(path) is not None


def extensions(of: list) -> list[str]:
    return [ext for ext, _ in of]


def mime_types() -> list[str]:
    """The MIME types of ASSOCIATED, each once, in order (for MimeType= of the .desktop file)."""
    seen: list[str] = []
    for _, mime in ASSOCIATED:
        if mime and mime not in seen:
            seen.append(mime)
    return seen


def patterns(of: list) -> str:
    return " ".join(f"*.{ext}" for ext in extensions(of))
