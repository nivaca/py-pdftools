"""Lo que se dice de un documento a abrir, en un argumento: el archivo y su lugar (libro.pdf#page=12), o una
dirección de la web. Se usa al arrancar, antes de saber si el programa ya corre en segundo plano y basta con
darle los archivos (gui/handoff.py): por eso no importa nada pesado (ni Qt ni PyMuPDF), solo la biblioteca
estándar."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit


def split_place(arg: str) -> tuple[str, dict]:
    """'book.pdf#page=12' as ('book.pdf', {'page': 12}); '#nameddest=intro' or '#intro' as {'name': 'intro'};
    without '#', (ARG, {}). (Only if what comes before '#' is a file: a name may have a '#' of its own.)"""
    head, sep, fragment = arg.rpartition("#")
    if not sep or not head or Path(arg).is_file() or not Path(head).is_file():
        return arg, {}
    if fragment.startswith("src:"):  # (SyncTeX: book.pdf#src:LINE:file.tex; see core/synctex.py)
        from .synctex import parse_place

        found = parse_place(unquote(fragment))
        return (head, {"src": found}) if found else (arg, {})
    params = {k.lower(): v[-1] for k, v in parse_qs(fragment).items()}
    if "page" in params and params["page"].isdigit():
        return head, {"page": int(params["page"])}
    name = params.get("nameddest") or (unquote(fragment) if "=" not in fragment else "")
    return head, ({"name": name} if name else {})


def is_url(text: str) -> bool:
    """Whether TEXT is an address of the web (http or https, with a host)."""
    try:
        parts = urlsplit(text.strip())
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)
