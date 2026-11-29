"""Buscar en la web el texto seleccionado: un submenú del menú de la selección con los sitios de una lista
(diccionarios, catálogos, enciclopedias), cada uno con su dirección, en la que {q} es el texto buscado. La
lista se cambia en Configuración > Documentos; viene con unos sitios útiles para textos en latín, griego,
español e inglés. La idea es de Okular (sus atajos web), Sioyek y calibre."""

from __future__ import annotations

from urllib.parse import quote

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMenu

from ..core import config
from ..core.interface import tr

# (name | address: {q} is the text, quoted for an address; the order is that of the menu)
SITES = ["Wikipedia | https://en.wikipedia.org/w/index.php?search={q}",
         "Wiktionary | https://en.wiktionary.org/w/index.php?search={q}",
         "Logeion | https://logeion.uchicago.edu/{q}",
         "Perseus (Latin) | https://www.perseus.tufts.edu/hopper/morph?l={q}&la=la",
         "Perseus (Greek) | https://www.perseus.tufts.edu/hopper/morph?l={q}&la=greek",
         "DLE (RAE) | https://dle.rae.es/{q}",
         "WorldCat | https://search.worldcat.org/search?q={q}",
         "Google Books | https://www.google.com/search?tbm=bks&q={q}"]
LONGEST = 30  # (letters of the selection shown in the title of the submenu)


def parse(lines) -> list[tuple[str, str]]:
    """(name, address) of each of LINES ("name | address"); those without an address of the web are left out."""
    found = []
    for line in lines:
        name, sep, address = str(line).partition("|")
        name, address = name.strip(), address.strip()
        # Solo direcciones de la web: una lista cambiada a mano no debe poder abrir otra cosa
        if sep and name and address.lower().startswith(("https://", "http://")):
            found.append((name, address))
    return found


def sites() -> list[tuple[str, str]]:
    """The sites of the settings (SITES, if they were not changed)."""
    value = config.get("lookup")
    return parse(value if isinstance(value, list) else SITES)


def address(template: str, text: str) -> str:
    """TEMPLATE with TEXT (its spaces made one, quoted) in place of {q}; at its end, if it has no {q}."""
    q = quote(" ".join(text.split()), safe="")
    return template.replace("{q}", q) if "{q}" in template else template + q


def look_up(template: str, text: str) -> bool:
    """TEXT looked up with TEMPLATE, in the browser."""
    return QDesktopServices.openUrl(QUrl(address(template, text), QUrl.ParsingMode.StrictMode))


def add_menu(menu: QMenu, text: str, parent=None, kept=None) -> QMenu | None:
    """A submenu of MENU, Look up “TEXT”, with a choice for each site; None if there is no text or no site.
    KEPT, if given, is called when a site is chosen (the word kept: see core/lookups.py)."""
    words = " ".join(text.split())
    found = sites()
    if not words or not found:
        return None
    short = words if len(words) <= LONGEST else words[:LONGEST - 1] + "…"
    sub = menu.addMenu(tr("Look up “{text}”", text=short))
    for name, template in found:
        sub.addAction(name, lambda t=template: (kept() if kept is not None else None, look_up(t, words)))
    return sub
