"""La ortografía de lo que se escribe en las anotaciones (comentarios, notas, cuadros de texto), como en Evince y
Okular: las palabras que el diccionario no conoce se subrayan, y el menú contextual ofrece las sugerencias. Usa
enchant (pyenchant, un extra opcional; en Fedora, python3-enchant con los diccionarios de hunspell). Sin enchant
no hay revisión, y nada más cambia. Las palabras propias del usuario se guardan en spelling-words.txt, junto a
config.toml."""

from __future__ import annotations

import functools
import re
from pathlib import Path

WORDS_FILE = "spelling-words.txt"
# Una palabra: letras, con apóstrofos dentro (l'homme, don't); ni cifras ni guiones bajos
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")


@functools.cache
def _enchant():
    """The module enchant, or None (not installed, or its C library missing)."""
    try:
        import enchant
    except Exception:  # (ImportError, or OSError when libenchant can't be loaded)
        return None
    return enchant


def available() -> bool:
    return _enchant() is not None and bool(languages())


@functools.cache
def languages() -> tuple[str, ...]:
    """The dictionaries installed (es_CO, en_US, la...)."""
    enchant = _enchant()
    if enchant is None:
        return ()
    try:
        return tuple(sorted(set(enchant.list_languages())))
    except Exception:
        return ()


def words_path() -> Path:
    from .config import config_dir

    return config_dir() / WORDS_FILE


def best_language(wanted: str = "") -> str:
    """The dictionary to use: WANTED (the setting) if it is installed, else the one closest to the language of the
    interface or of the system (es_CO, then any es); '' if there is none."""
    found = languages()
    if not found:
        return ""
    if wanted in found:
        return wanted
    from . import interface

    shown = interface._code or "en"  # (the language of the interface)
    try:
        from PySide6.QtCore import QLocale

        system = QLocale.system().name()
    except Exception:
        system = ""
    # El país del sistema si coincide con el idioma de la interfaz (es_CO); si no, el idioma de la interfaz
    candidates = [wanted] if wanted else []
    if system.split("_")[0] == shown:
        candidates.append(system)
    candidates += [shown, system]
    for c in candidates:
        if c in found:
            return c
        base = c.split("_")[0]
        for name in found:
            if name.split("_")[0] == base:
                return name
    return "en_US" if "en_US" in found else found[0]


@functools.cache
def _dictionary(language: str):
    enchant = _enchant()
    path = words_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # (con la lista personal: Añadir al diccionario la escribe allí)
    return enchant.DictWithPWL(language, str(path))


def dictionary(language: str):
    """The dictionary of LANGUAGE with the user's words, or None."""
    if not language or language not in languages():
        return None
    try:
        return _dictionary(language)
    except Exception:
        return None


def misspelt(text: str, checker) -> list[tuple[int, int]]:
    """Where TEXT has words CHECKER doesn't know: (start, length) of each; words of one letter and those all in
    capitals (acronyms) are left alone."""
    if checker is None:
        return []
    out = []
    for m in WORD.finditer(text):
        word = m.group().replace("’", "'")
        if len(word) < 2 or word.isupper():
            continue
        try:
            if not checker.check(word):
                out.append((m.start(), m.end() - m.start()))
        except Exception:
            continue
    return out


def suggestions(word: str, checker, most: int = 7) -> list[str]:
    if checker is None:
        return []
    try:
        return list(checker.suggest(word))[:most]
    except Exception:
        return []


def add_word(word: str, checker) -> None:
    """WORD made one of the user's own (in every language: the list is one)."""
    if checker is not None and word.strip():
        checker.add(word.strip())


def forget() -> None:
    """The dictionaries opened forgotten (another language, or the list changed on disk)."""
    _dictionary.cache_clear()
