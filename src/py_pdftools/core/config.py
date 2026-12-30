"""The configuration file, shared by the command line and the window.

It is a small TOML file, ``config.toml``, in the user's configuration folder:

* Linux: ``$XDG_CONFIG_HOME/py-pdftools`` (usually ``~/.config/py-pdftools``);
* macOS: ``~/Library/Application Support/py-pdftools``;
* Windows: ``%APPDATA%\\py-pdftools``.

``$PY_PDFTOOLS_CONFIG`` names another folder. It holds the language of
the interface, and the settings of the window (see settings.py):

    [parameters]
    interface = "es"

and, after them, what the window keeps of itself between sessions (its size, the arrangement of each
mode, the documents opened last...), in the tables [window] and [impose] (see gui/state.py): one file
for everything, no longer a second one of Qt's.
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from pathlib import Path

ENV = "PY_PDFTOOLS_CONFIG"
SETTINGS = {"interface": "en", "pdfconform": "", "show_document": False,  # name: default (show_document: Impose)
            "background": True,  # (background: keep running after the last window, see gui/instance.py)
            # (quit_ends_all: File > Quit ends the program running in the background too, not only the windows)
            "quit_ends_all": True,
            # (seen_version: the version last started; whats_new_notice: a notice of What's new when it changes,
            # see gui/__init__.py)
            "seen_version": "", "whats_new_notice": True,
            # (tray_recent: how many recent documents the tray's menu shows, see gui/instance.py)
            "tray_recent": 5,
            # (Settings > Performance: see gui/performance.py)
            "memory": "high", "transparency": True, "text_antialias": True, "graphics_antialias": True,
            "smooth": True,  # (smooth: zooming animated, see gui/scrolling.py)
            # (wheel_speed, touchpad_speed: per cent of the usual scroll; glide_ms: how long a turn of the wheel
            # glides; see gui/scrolling.py)
            "wheel_speed": 100, "touchpad_speed": 100, "glide_ms": 140,
            # (Settings > Scrolling: smooth_wheel, the wheel glides; wheel_accel, "off", "some" or "more", it goes
            # farther when turned fast; touchpad_inertia, the pages go on after the fingers; gui/scrolling.py)
            "smooth_wheel": True, "wheel_accel": "off", "touchpad_inertia": False,
            "thin_lines": True,  # (thin_lines: lines drawn at least a pixel wide, see gui/performance.py)
            "thumb_cache": True,  # (thumb_cache: the thumbnails kept on disk too, see core/thumbcache.py)
            "reopen": True,  # (reopen: the documents of the last session, at the start: see gui/__init__.py)
            "tabs": True, "lone_tab": True,  # (lone_tab: the tabbar with only one: see gui/tabs.py)
            "warn_many": True,  # (warn_many: ask before quitting with several documents open, gui/tabs.py)
            "reload": True,  # (reload: a document changed by another program, opened again: see gui/watching.py)
            "gpu": False,  # (gpu: the pages drawn with the graphics card, by OpenGL: see gui/canvas.py)
            # (backend: the engine that draws the pages, "mupdf", "pdfium" or "poppler"; ask_backend: asked when a
            # document is opened: see core/backends.py)
            "backend": "mupdf", "ask_backend": False,
            # (Settings > Appearance and Documents: see gui/appearance.py)
            "theme": "system", "icons": "system", "scale": 100, "hints": False, "tooltips": False, "sharpness": "sharper",
            "overlap": 10,  # (overlap: per cent of the view kept in sight by Down a screen, gui/scrolling.py)
            # (Settings > OCR: turn the pages, check the doubtful words, below what confidence, at what resolution,
            # how tesseract cuts the page, how many pages at once (0: as many as the processors allow); core/ocr.py)
            "ocr_rotate": False, "ocr_review": True, "ocr_doubtful": 60, "ocr_dpi": 300, "ocr_psm": 3,
            "ocr_workers": 0,
            # (las páginas en blanco no se leen; antes de leer, enderezar, quitar motas, blanco y negro)
            "ocr_skip_blank": True, "ocr_deskew": False, "ocr_despeckle": False, "ocr_binarize": False,
            "pen_steady": "off",  # (pen_steady: a stroke drawn by hand steadied, "off", "some", "more": gui/canvas.py)
            # (la ortografía de lo escrito en las anotaciones, core/spelling.py; "": el diccionario más cercano al
            # idioma de la interfaz)
            "spell_check": True, "spell_language": "",
            "default_tool": "selecttext",  # (default_tool: the tool of a mode entered and after Escape: gui/window.py)
            "text_order": "columns",  # (text_order: words by columns, XY cut, or as the file has them: core/readingorder.py)
            "start_screen": False,
            "scan_downloads": False,  # (scan_downloads: PDFs from the web scanned with ClamAV first: core/virus.py)  # (start_screen: the recent documents when a window has none: gui/startscreen.py)
            "synctex_editor": "",  # (synctex_editor: a name of core/synctex.py's EDITORS, or a command; "": one found)
            # (ask_*: preguntar por la selección a un modelo de lenguaje, desactivado al principio; core/ask.py)
            "ask_enabled": False, "ask_address": "http://localhost:11434/v1", "ask_model": "",
            "link_preview": True,  # (link_preview: a picture of where a link goes, on hover: gui/linkpreview.py)
            "selection_bar": True,  # (selection_bar: the small bar beside the text selected, gui/selectionbar.py)
            "lookup": None,  # (lookup: the sites to look the selection up in, "name | address"; see gui/lookup.py)
            "snippets": None,  # (snippets: the user's own comments, put as notes from the page's right click)
            "opening": "document", "places": True, "ask_links": True, "recent": 10, "dialogs": "last",
            "annot_panel": False,  # (annot_panel: the panel Annotations shown on entering Annotate: gui/window.py)
            # (annot_storage: where the annotations of a document without a file of them apart are saved: "pdf" or
            # "file", see gui/storing.py)
            "annot_storage": "pdf",
            "hide_notes": True,  # (hide_notes: those files hidden, .NAME.pdf.pdfnotes: see annotate/sidecar.py)
            # (press_files: which files count as files for print, their annotations apart and their pages asked
            # about: "pdfx", "all" (spot colours, bleed too) or "off"; see gui/pressing.py)
            "press_files": "pdfx",
            "command_keys": None,  # (command_keys: the keys of the menus' commands changed: gui/commandkeys.py)
            "key_profile": "usual",
            "open_mode": "read",  # (open_mode: the mode a document opens in: read, or last (the one in use))  # (key_profile: the keys started from in Settings > Shortcuts: gui/keyprofiles.py)
            "custom_colors": None,  # (custom_colors: the colours picked with Other colour…, newest first: gui/colors.py)
            "programs": None,  # (programs: paths of outside programs set in Settings > Programs: core/programs.py)
            "keep_offset": False}  # (keep_offset: a page turned at the same height on it: gui/window.turn_page)


class ConfigError(Exception):
    """A configuration file that cannot be read."""


def config_dir() -> Path:
    # La variable de entorno manda: así los tests, o quien quiera una configuración aparte, no tocan la del usuario.
    if os.environ.get(ENV):
        return Path(os.environ[ENV])
    if sys.platform == "win32":
        # Without APPDATA (a service, a reduced environment) the usual Roaming folder is used.
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "py-pdftools"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "py-pdftools"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "py-pdftools"


def config_path() -> Path:
    return config_dir() / "config.toml"


# Lo último leído: (ruta, (mtime_ns, size, inode), las tablas). El archivo se pide decenas de veces al
# arrancar (cada ajuste, cada estado de la ventana), y analizar un config.toml de 40 KB cuesta casi 2 ms.
_CACHE: list = []


def _stamp(path: Path):
    st = path.stat()
    # (the inode too: write() replaces the file, so a new one has another inode even within the same ns)
    return st.st_mtime_ns, st.st_size, st.st_ino


def _parsed() -> dict:
    """The configuration as parsed, shared: never to be changed (read() gives a copy)."""
    path = config_path()
    try:
        stamp = _stamp(path)
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ConfigError(f"{path}: {e}") from None
    # Mismo archivo, sin cambios desde la última lectura: lo ya analizado.
    if _CACHE and _CACHE[0] == path and _CACHE[1] == stamp:
        return _CACHE[2]
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ConfigError(f"{path}: {e}") from None
    # Un archivo que existe pero no es TOML válido es un error, no una configuración vacía: decide quien llama.
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from None
    data = data if isinstance(data, dict) else {}
    # Only what was read whole is kept (a damaged file raises before this, and is read again next time).
    _CACHE[:] = [path, stamp, data]
    return data


def _copy(value):
    # Una copia de las tablas y listas (lo demás, cadenas y números, no cambia): más rápida que deepcopy.
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_copy(v) for v in value]
    return value


def read() -> dict[str, dict]:
    """The configuration ({} if there is no file; raises ConfigError if it is wrong).
    A copy of its own, that the caller may change."""
    return _copy(_parsed())


def get(name: str):
    # Un archivo dañado no debe impedir que el programa arranque: se usa el valor por omisión.
    try:
        value = _parsed().get("parameters", {}).get(name)
    except ConfigError:
        value = None
    # (a list or table given out is copied: the parsed one is shared)
    return SETTINGS[name] if value is None else _copy(value)


def set(name: str, value) -> Path:
    """Change one setting, keeping the others (None removes it). Returns the file's path."""
    return set_many({name: value})


def set_many(values: dict) -> Path:
    """Change several settings at once, keeping the others (a value None
    removes its setting). Returns the file's path."""
    # If the present file is damaged, it is written again from scratch with the new values.
    try:
        data = read()
    except ConfigError:
        data = {}
    params = dict(data.get("parameters", {}))
    for name, value in values.items():
        if value is None:
            params.pop(name, None)
        else:
            params[name] = value
    data["parameters"] = params
    return write(data)


# The tables written first, in this order; the others (what the window keeps: see gui/state.py) after them.
FIRST = ("parameters",)


def _key(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z0-9_-]+", name) else _string(name)


def _string(text: str) -> str:
    out = str(text).replace("\\", "\\\\").replace('"', '\\"')
    # (los caracteres de control no pueden ir tal cual en una cadena de TOML)
    out = re.sub(r"[\x00-\x1f\x7f]", lambda m: f"\\u{ord(m.group()):04x}", out)
    return f'"{out}"'


def _value(value) -> str:
    # bool va antes que int: en Python, True también es un int.
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_value(v) for v in value) + "]"
    return _string(value)


def _table(lines: list, name: str, values: dict) -> None:
    plain = {k: v for k, v in values.items() if not isinstance(v, dict)}
    lines += ["", f"[{name}]"] + [f"{_key(k)} = {_value(v)}" for k, v in plain.items()]
    for key, sub in values.items():
        if isinstance(sub, dict):
            _table(lines, f"{name}.{_key(key)}", sub)


def write(data: dict) -> Path:
    """Write the whole configuration DATA (its tables: [parameters] first). Returns the file's path."""
    # Importación diferida: config se carga muy pronto, y el módulo de idiomas solo hace falta al escribir.
    from .interface import tr

    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# " + tr("The settings of py-pdftools. Delete this file to use the usual values.")]
    names = [n for n in FIRST if n in data] + [n for n in data if n not in FIRST]
    for name in names:
        if isinstance(data[name], dict):
            _table(lines, _key(name), data[name])
    # Write a temporary file and rename it, so that a crash never leaves half a config.toml behind.
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    # Lo escrito queda como ya leído, con el sello del archivo nuevo: leerlo otra vez (59 KB, con los lugares de
    # 300 documentos) costaba 13 ms en cada apertura, que escribe el documento reciente y su lugar
    try:
        _CACHE[:] = [path, _stamp(path), _as_read({n: data[n] for n in names if isinstance(data[n], dict)})]
    except OSError:
        _CACHE.clear()  # (se lee de nuevo la próxima vez)
    return path


def _as_read(table: dict) -> dict:
    """TABLE as reading back what write made of it gives it: keys as text, tuples as lists, and what is not a
    number, a string or a list as its text (see _value)."""
    # (in the order of the file: the plain values of the table first, then its tables, as _table writes them)
    out = {str(k): _plain(v) for k, v in table.items() if not isinstance(v, dict)}
    out.update({str(k): _as_read(v) for k, v in table.items() if isinstance(v, dict)})
    return out


def _plain(value):
    if isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return str(value)  # (_value writes anything else as its text; a table inside a list too)


def write_table(name: str, values: dict) -> Path:
    """Replace the table NAME with VALUES (none: removed), keeping the others."""
    try:
        data = read()
    except ConfigError:
        data = {}
    if values:
        data[name] = values
    else:
        data.pop(name, None)
    return write(data)
