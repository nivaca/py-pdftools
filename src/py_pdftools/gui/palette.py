"""La paleta de órdenes (Ayuda > Buscar una orden, Ctrl+Shift+P como en VS Code, o Ctrl+Alt+I como la barra de
órdenes de KDE): una casilla sobre la ventana que busca entre todas las acciones de los menús por su nombre, y la que se elige se ejecuta.
Cada una se muestra con su camino en los menús (Ver › Zoom › Ajustar al ancho) y su tecla; se encuentra por
cualquier palabra de ese camino, sin distinguir mayúsculas ni acentos, en el orden en que se escriban o no.
Aparecen las de todos los modos: las de otro modo, con su nombre, y al elegir una se pasa a ese modo antes de
ejecutarla. Lo que dice cada orden se prepara una vez al abrir la paleta, y los ajustes se guardan entre una vez y
otra (en la caché, por versión e idioma), así que escribir no rehace nada."""

from __future__ import annotations

import functools
import unicodedata

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QDialog, QLineEdit, QListWidget, QListWidgetItem, QMenu, QToolBar, QVBoxLayout, QWidgetAction,
)

from ..core.interface import tr

ACTION = Qt.ItemDataRole.UserRole
SHOWN = 80  # (the best ones only: nobody reads further, and each row costs at every key)


@functools.lru_cache(maxsize=8192)  # (each command's words, plain once: then each key typed only compares)
def _plain(text: str) -> str:
    """TEXT for comparing: no accents, no capitals, no '&' of the menus' keys."""
    if text.isascii():  # (most of them, in English: nothing to take apart)
        return text.replace("&&", "\0").replace("&", "").replace("\0", "&").casefold()
    text = unicodedata.normalize("NFD", text.replace("&&", "\0").replace("&", "").replace("\0", "&"))
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def _label(act: QAction) -> str:
    return act.text().replace("&&", "\0").replace("&", "").replace("\0", "&")


# Otras palabras para las órdenes, en los dos idiomas (como las etiquetas de las herramientas de Stirling-PDF): quien
# busca “merge”, “compress” o “unlock” halla Combinar, Tamaño reducido o Proteger
SYNONYMS = {
    "a_combine": "merge join concatenate append unir juntar fusionar concatenar",
    "a_split_doc": "split burst separate chapters dividir partir separar capítulos",
    "a_smaller": "compress shrink reduce optimize size comprimir reducir optimizar tamaño",
    "a_protect": "password encrypt decrypt lock unlock security contraseña cifrar descifrar bloquear desbloquear",
    "a_crop": "trim margins cut recortar márgenes",
    "a_sign": "signature certificate firma certificado",
    "a_images": "pictures photos jpg png scans imágenes fotos escaneos",
    "a_print": "printer imprimir impresora",
    "a_redact_apply": "censor black out anonymize apply tachar anonimizar aplicar",
    "a_compare": "diff differences versions diferencias versiones",
    "a_word_count": "count words characters contar palabras caracteres",
    "a_ocr": "recognise recognize text scan searchable reconocer texto escaneo",
    "a_rasterize": "flatten image picture aplanar imagen",
    "a_export_pages": "png jpg images pictures imágenes",
    "a_sorter": "reorder arrange organize ordenar organizar",
}
RECENT = 10  # (the commands used last, kept: they come first)

# Las palabras de cada orden, sin acentos ni mayúsculas, comunes a todas las ventanas: {(camino, nombre de la
# acción): palabras}. Hacerlas costaba unos 50 ms a la primera apertura de la paleta en cada ventana o pestaña.
_WORDS: dict[tuple[str, str], str] = {}


_ENGLISH: dict[str, dict[str, str]] = {}  # language: {translated text, plain: its English}


def _english() -> dict[str, str]:
    """{translated text: its English}, to find a command by its English name in another language (made once in
    each language: it used to be made again for every command, at every key)."""
    from ..core import interface

    code = interface.code()
    if code not in _ENGLISH:
        texts = getattr(interface, "_texts", None) or {}
        _ENGLISH[code] = {_plain(v): k for k, v in texts.items() if isinstance(v, str)}
    return _ENGLISH[code]


def _names(window) -> dict[int, str]:
    """{id of an action of WINDOW: its name there ('a_combine')}."""
    names = window.__dict__.get("_action_names")
    if names is None:
        names = window._action_names = {id(v): k for k, v in vars(window).items()
                                        if k.startswith("a_") and isinstance(v, QAction)}
    return names


def words_of(window, path: str, act: QAction) -> str:
    """What a command is found by: its path, its English name, and the other words for it."""
    english = _english().get(_plain(_label(act)), "")
    return " ".join((path, english, SYNONYMS.get(_names(window).get(id(act), ""), "")))


def plain_words(window, path: str, act: QAction) -> str:
    """words_of, plain (see _plain), made once for all the windows: the same command has the same words in each."""
    from ..core import interface

    key = (interface.code(), path, _names(window).get(id(act), ""))
    found = _WORDS.get(key)
    if found is None:
        found = _WORDS[key] = _plain(words_of(window, path, act))
    return found


def _other_modes(window) -> tuple[dict[int, str], dict[int, str], list[tuple[str, object]]]:
    """What belongs to the modes that are not on: {id of a menu's action: its mode}, {id of an action enabled only
    in its mode: the mode}, and [(mode, toolbar)]."""
    menus, actions, bars = {}, {}, []
    for key, mode in getattr(window, "modes", {}).items():
        if key == getattr(window, "mode", None):
            continue
        for act in mode.menus:
            menus[id(act)] = key
        for act in mode.actions:
            actions[id(act)] = key
        bars += [(key, bar) for bar in mode.bars]
    return menus, actions, bars


def commands(window, everything: bool = False, owners: dict[int, str] | None = None) -> list[tuple[str, QAction]]:
    """Every action of WINDOW's menus that can be used now (with EVERYTHING, also those that can't), with its
    path in them ('View › Zoom › Fit width'); then those only on a toolbar shown (the modes, some tools), with
    the toolbar's name. With OWNERS (a dict), also those of the other modes, each noted there ({id: mode})."""
    out, seen = [], set()
    mode_menus, mode_actions, mode_bars = _other_modes(window) if owners is not None else ({}, {}, [])

    def add(path: str, act: QAction, owner: str | None):
        seen.add(id(act))
        out.append((path, act))
        owner = owner or mode_actions.get(id(act))
        if owner is not None and owners is not None:
            owners[id(act)] = owner

    def walk(menu: QMenu, path: list[str], owner: str | None):
        # (un menú que se rellena al abrirse se rellena ahora, si está vacío: rellenar los ya llenos costaba
        # hasta 12 ms cada uno, a cada apertura)
        if menu.isEmpty():
            menu.aboutToShow.emit()
        for act in menu.actions():
            if act.isSeparator() or id(act) in seen:
                continue
            # (el menú de otro modo está oculto, no ausente: se recorre, y sus órdenes llevan ese modo)
            inner = owner or mode_menus.get(id(act))
            if not act.isVisible() and inner is owner:
                continue
            if act.menu() is not None:
                if act.isEnabled() or everything or inner is not None:
                    walk(act.menu(), [*path, _label(act)], inner)
                continue
            usable = act.isEnabled() or inner is not None or id(act) in mode_actions
            if (usable or everything) and act.text().strip():
                add(" › ".join([*path, _label(act)]), act, inner)

    for act in window.menuBar().actions():
        owner = mode_menus.get(id(act))
        if act.menu() is not None and (act.isVisible() or owner is not None):
            walk(act.menu(), [_label(act)], owner)
    shown = [(None, bar) for bar in window.findChildren(QToolBar) if bar.parent() is window and bar.isVisible()]
    for owner, bar in shown + mode_bars:
        for act in bar.actions():
            # (no las casillas, como la de la página: no son órdenes)
            if isinstance(act, QWidgetAction) or act.isSeparator() or id(act) in seen:
                continue
            usable = act.isEnabled() or owner is not None or id(act) in mode_actions
            if act.isVisible() and usable and act.text().strip() and act.menu() is None:
                add(bar.windowTitle().replace("&", "") + " › " + _label(act), act, owner)
    return out


def matching(found: list[tuple[str, QAction]], query: str, words_for=None, recent=(),
             owners: dict[int, str] | None = None) -> list[tuple[str, QAction]]:
    """Those of FOUND whose words (WORDS_FOR(path, action), else the path) have every word of QUERY, in any
    order; the usable first (those of this mode, then those of another, OWNERS), then those used lately (RECENT,
    paths, the newest first), then those whose name begins with the first word."""
    words = _plain(query).split()
    seen = {p: i for i, p in enumerate(recent)}
    owners = owners or {}

    def key(h):
        name = _plain(h[0].rsplit(" › ", 1)[-1])
        elsewhere = id(h[1]) in owners
        return (not (h[1].isEnabled() or elsewhere), elsewhere, seen.get(h[0], len(seen)),
                not (words and name.startswith(words[0])))

    if not words:
        return sorted(found, key=key)
    hits = [(path, act) for path, act in found
            if all(w in _plain(words_for(path, act) if words_for else path) for w in words)]
    return sorted(hits, key=key)


_SETTINGS: dict[str, list[tuple[str, str]]] = {}  # language: [(page of Settings, name of a setting)]


def settings_ready() -> bool:
    """Whether the list of settings is at hand (made already, or kept in the cache from another run)."""
    from ..core import interface

    code = interface.code()
    if code not in _SETTINGS:
        kept = _kept_settings(code)
        if kept is None:
            return False
        _SETTINGS[code] = kept
    return True


def settings_found(window) -> list[tuple[str, str]]:
    """Every setting of the Settings dialog, as (its page, its name), made once in each language (building the
    dialog takes a moment)."""
    from ..core import interface
    from .prefs import SettingsDialog, setting_items

    code = interface.code()
    if code not in _SETTINGS:
        kept = _kept_settings(code)
        if kept is not None:
            _SETTINGS[code] = kept
            return kept
    if code not in _SETTINGS:
        dialog = SettingsDialog(window.prefs, window)
        found = []
        tabs = dialog.pages_tabs
        for i in range(tabs.count()):
            page = tabs.widget(i)
            inner = page.widget() if hasattr(page, "widget") and callable(page.widget) else page
            tab = tabs.tabText(i).replace("&", "")
            for widgets, _said in setting_items(inner):
                name = next((w.text() for w in widgets if hasattr(w, "text") and callable(w.text)
                             and isinstance(w.text(), str) and w.text().strip()), "")
                name = name.replace("&", "").strip().rstrip(":").strip()
                if name and (tab, name) not in found:
                    found.append((tab, name))
        dialog.deleteLater()
        _SETTINGS[code] = found
        _keep_settings(code, found)
    return _SETTINGS[code]


def _settings_file(code: str):
    """Where the list of settings is kept between runs (the dialog took some 150 ms to build, at the first
    opening of the palette): in the cache, one file per version and language."""
    import os
    from pathlib import Path

    from .. import __version__

    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "py-pdftools" / f"palette-settings-{__version__}-{code}.json"


def _stamp() -> str:
    """What the list depends on: the dialog's code and the translations (their sizes and dates), so that a setting
    added between two versions, running from the source, is not missed."""
    from pathlib import Path

    from ..core import interface
    from . import prefs

    parts = []
    for path in (Path(prefs.__file__), Path(interface.__file__).parent / "locale" / "es.xml"):
        try:
            info = path.stat()
            parts.append(f"{info.st_size}:{info.st_mtime_ns}")
        except OSError:
            parts.append("-")
    return " ".join(parts)


def _kept_settings(code: str) -> list[tuple[str, str]] | None:
    import json

    try:
        kept = json.loads(_settings_file(code).read_text(encoding="utf-8"))
        if kept.get("stamp") != _stamp():
            return None
        return [(str(tab), str(name)) for tab, name in kept["found"]]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _keep_settings(code: str, found: list[tuple[str, str]]) -> None:
    import json

    path = _settings_file(code)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Las de versiones anteriores sobran: se quitan (una por idioma y versión, nada más)
        for old in path.parent.glob(f"palette-settings-*-{code}.json"):
            if old != path:
                old.unlink(missing_ok=True)
        path.write_text(json.dumps({"stamp": _stamp(), "found": found}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def setting_commands(window, parent) -> list[tuple[str, QAction]]:
    """Each setting as a command of the palette ('Settings › General › Keep running in the background'): it
    opens Settings at its page, with the setting found (one click from changing it)."""
    out = []
    head = tr("Settings")
    for tab, name in settings_found(window):
        act = QAction(name, parent)
        act.setData((tab, name))
        act.triggered.connect(window.open_setting)  # (un método, no una lambda: véase qt-lambda)
        out.append((f"{head} › {tab} › {name}", act))
    return out


class Palette(QDialog):
    """The box and the list of the commands (see the module's text)."""

    def __init__(self, window, settings_later: bool = False):
        super().__init__(window, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.window = window
        self.owners: dict[int, str] = {}
        self.found: list[tuple[str, QAction]] = []
        self.settings: list[tuple[str, QAction]] = []
        self.words: dict[tuple[int, str], str] = {}  # ((id, path): its words, plain), kept from one opening to the next
        self.chosen: QAction | None = None
        self.chosen_mode: str | None = None
        self.box = QLineEdit()
        self.box.setPlaceholderText(tr("Find a command…"))
        self.box.setAccessibleName(tr("Find a command"))
        self.box.textChanged.connect(self.fill)
        self.box.installEventFilter(self)
        self.list = QListWidget()
        self.list.setIconSize(QSize(20, 20))
        # (las órdenes sin icono, con uno vacío: así todos los nombres empiezan en la misma columna)
        blank = QPixmap(20, 20)
        blank.fill(Qt.GlobalColor.transparent)
        self.blank = QIcon(blank)
        self.list.setAccessibleName(tr("Commands"))
        # (métodos, no lambdas: la paleta vive con la ventana, y una lambda que la guarda falla al salir)
        self.list.itemActivated.connect(self.run)
        self.list.itemClicked.connect(self.run)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(self.box)
        lay.addWidget(self.list)
        self.settings_later = settings_later  # (los ajustes, después de mostrarse: ver load_settings)
        self.refresh()

    def load_settings(self):
        """The settings as commands, made after the palette is shown when the list of them was not kept (the
        Settings dialog is built to read them: half a second or more, once for each version)."""
        self.settings_later = False
        if self.settings:
            return
        try:
            self.settings = setting_commands(self.window, self)
        except Exception:  # noqa: BLE001 (without them the palette still works)
            self.settings = []
        for path, act in self.settings:
            self.words[(id(act), path)] = plain_words(self.window, path, act)
        if self.box.text().strip():  # (lo escrito mientras tanto, buscado otra vez, con ellos)
            self.fill(self.box.text())

    def refresh(self):
        """The commands as they are now (the mode, what can be used), the box emptied: at each opening. The words
        of each command are made only the first time it is seen."""
        window = self.window
        self.owners = {}  # (las órdenes de otro modo: {id: ese modo})
        self.found = commands(window, everything=True, owners=self.owners)
        # (los ajustes, una vez: no cambian mientras la ventana vive)
        if not self.settings and not self.settings_later:
            try:
                self.settings = setting_commands(window, self)
            except Exception:  # noqa: BLE001 (without them the palette still works)
                self.settings = []
        self.recent = recent_commands(window)
        for path, act in self.found + self.settings:
            if (id(act), path) not in self.words:
                self.words[(id(act), path)] = plain_words(window, path, act)
        self.chosen = self.chosen_mode = None
        self.box.blockSignals(True)
        self.box.clear()
        self.box.blockSignals(False)
        self.fill("")

    def fill(self, query: str):
        self.list.clear()
        found = self.found + (self.settings if query.strip() else [])
        hits = matching(found, query, lambda p, a: self.words[(id(a), p)], self.recent, self.owners)
        # Con la casilla vacía, la última orden elegida, arriba de todo (Intro la repite), aunque ahora no se pueda
        last = self.recent[0] if self.recent and not query.strip() else None
        first = next((h for h in hits if h[0] == last), None)
        if first is not None:
            hits = [first] + [h for h in hits if h is not first]
        hits = hits[:SHOWN]
        # (sin redibujar a cada fila: la lista se muestra una vez llena)
        self.list.setUpdatesEnabled(False)
        for path, act in hits:
            keys = act.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            text = f"{path}    ({keys})" if keys else path
            owner = self.owners.get(id(act))
            if owner is not None:  # (de otro modo: elegirla pasa a él)
                text += "    — " + tr("{mode} mode", mode=self._mode_name(owner))
            if act.isCheckable():
                text = ("☑ " if act.isChecked() else "☐ ") + text
            if first is not None and path == first[0]:
                text += "    — " + tr("chosen last time")
            item = QListWidgetItem(act.icon() if not act.icon().isNull() else self.blank, text)
            item.setData(ACTION, act)
            item.setToolTip(act.toolTip() if act.toolTip() != _label(act) else "")
            if owner is not None:
                item.setToolTip(tr("Switches to the {mode} mode first", mode=self._mode_name(owner)))
            elif not act.isEnabled():
                # (gris, y por qué: sin documento, casi nada se puede)
                item.setForeground(self.palette().color(self.palette().ColorGroup.Disabled,
                                                        self.palette().ColorRole.Text))
                item.setToolTip(tr("Not available now: open a document first") if self.window.doc is None
                                else tr("Not available now (in this mode, or with what is chosen)"))
            self.list.addItem(item)
        self.list.setUpdatesEnabled(True)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _mode_name(self, key: str) -> str:
        act = getattr(self.window, "mode_actions", {}).get(key)
        return act.text().replace("&", "") if act is not None else key

    def eventFilter(self, obj, event) -> bool:
        # Escape es de la paleta: si no, el atajo de la ventana (Deseleccionar todo, Escape) se lo llevaba
        if event.type() == QEvent.Type.ShortcutOverride and event.key() == Qt.Key.Key_Escape:
            event.accept()
            return True
        # Las flechas, Re Pág y Av Pág mueven la elección de la lista sin sacar el cursor de la casilla.
        if obj is self.box and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Escape:
                self.reject()
                return True
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                self.list.event(event)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.run(self.list.currentItem())
                return True
        return super().eventFilter(obj, event)

    def run(self, item: QListWidgetItem | None):
        """The command of ITEM, after the palette has closed (so that a dialog it opens is not under it); one not
        available now only says why."""
        if item is None:
            return
        act = item.data(ACTION)
        owner = self.owners.get(id(act))
        if not act.isEnabled() and owner is None:
            self.window.status(item.toolTip(), error=True)
            return
        self.chosen, self.chosen_mode = act, owner
        remember(self.window, next((p for p, a in self.found + self.settings if a is act), ""))
        self.accept()

    def place(self):
        """Over the top of WINDOW, in its middle, a third of its width (at least 480 pixels)."""
        w = self.window
        width = max(480, w.width() // 3)
        top = w.mapToGlobal(w.rect().topLeft())
        self.setGeometry(top.x() + (w.width() - width) // 2, top.y() + 60, width, min(420, w.height() - 80))


def open_palette(window) -> QAction | None:
    """The palette, over WINDOW; the action chosen in it, run (and returned), or None. One palette for each window,
    shown again each time (making its window anew each time was most of the wait)."""
    palette = window.__dict__.get("_palette")
    if palette is None:
        # (sin la lista de ajustes guardada, la paleta se abre sin ellos, y se hacen en cuanto se ve)
        palette = window._palette = Palette(window, settings_later=not settings_ready())
        palette.list.installEventFilter(palette)  # (Escape on the list too)
    else:
        palette.refresh()
    palette.place()
    palette.box.setFocus()
    if palette.settings_later:
        QTimer.singleShot(0, palette.load_settings)
    if palette.exec() and palette.chosen is not None:
        act = palette.chosen
        if palette.chosen_mode is not None:
            # Una orden de otro modo: primero ese modo, y entonces la orden, si en él se puede
            window.set_mode(palette.chosen_mode)
            if not act.isEnabled():
                window.status(tr("Not available now: open a document first") if window.doc is None
                              else tr("Not available now (in this mode, or with what is chosen)"), error=True)
                return None
        act.trigger()
        return act
    return None


def recent_commands(window) -> list[str]:
    """The paths of the commands run from the palette lately, the newest first."""
    import json

    try:
        found = json.loads(str(window.settings.value("palette_recent", "[]")))
    except ValueError:
        return []
    return [p for p in found if isinstance(p, str)][:RECENT]


def remember(window, path: str) -> None:
    """PATH (a command run from the palette) first among the recent ones."""
    import json

    if not path:
        return
    kept = [path] + [p for p in recent_commands(window) if p != path]
    window.settings.setValue("palette_recent", json.dumps(kept[:RECENT]))
