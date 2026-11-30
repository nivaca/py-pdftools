"""Las teclas de todas las órdenes de los menús (Configuración > Atajos), no solo las de las herramientas: cada
orden de la ventana (sus acciones a_*) puede recibir otra tecla, o ninguna. Solo se guardan las que difieren de las
de siempre, en la configuración (command_keys, una tabla nombre = tecla); las de siempre se recuerdan en cada
acción la primera vez que se cambian, para poder volver a ellas."""

from __future__ import annotations

from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QMenu

from ..core import config

SETTING = "command_keys"
USUAL = "usual_keys"  # (a property of each action: its keys as the program gives them)
PORTABLE = QKeySequence.SequenceFormat.PortableText


def _text(keys) -> str:
    """KEYS (a list of QKeySequence) as one text, as they are saved: the first only (an action takes one in
    Settings; Qt's standard keys may give several, which stay while not changed)."""
    keys = [k for k in keys if not k.isEmpty()]
    return keys[0].toString(PORTABLE) if keys else ""


def usual(act: QAction) -> str:
    """The key the program gives ACT (before any change in Settings)."""
    found = act.property(USUAL)
    return found if isinstance(found, str) else _text(act.shortcuts())


def _label(act: QAction) -> str:
    return act.text().replace("&&", "\0").replace("&", "").replace("\0", "&")


def managed(window) -> set[int]:
    """The ids of the actions whose keys the tools' list of Settings already gives (annotate/settings.SHORTCUTS)."""
    found = {id(a) for a in getattr(window, "tool_actions", {}).values()}
    for name in ("a_comment", "a_next_annot", "a_prev_annot", "a_copy", "a_paste", "a_duplicate", "a_props",
                 "a_group", "a_ungroup"):
        act = getattr(window, name, None)
        if act is not None:
            found.add(id(act))
    return found


def commands(window) -> list[tuple[str, str, QAction]]:
    """(name, title, action) of every command of WINDOW whose key can be changed: its actions a_* with a text,
    but those of the tools; TITLE is its path in the menus ('View › Zoom › Fit width'), else its text."""
    paths: dict[int, str] = {}

    # Las rutas de los menús, también de las órdenes que ahora no están disponibles
    def walk(menu: QMenu, path: list[str]):
        for act in menu.actions():
            if act.isSeparator():
                continue
            if act.menu() is not None:
                walk(act.menu(), [*path, _label(act)])
            elif act.text().strip():
                paths.setdefault(id(act), " › ".join([*path, _label(act)]))

    for act in window.menuBar().actions():
        if act.menu() is not None:
            walk(act.menu(), [_label(act)])
    skip = managed(window)
    out, seen = [], set()
    for name, act in sorted(vars(window).items()):
        if not name.startswith("a_") or not isinstance(act, QAction) or id(act) in skip or id(act) in seen:
            continue
        if not act.text().strip():
            continue
        seen.add(id(act))
        out.append((name, paths.get(id(act), _label(act)), act))
    # (en el orden de los menús: Archivo, Editar...; las que no están en ninguno, al final)
    order = {path: i for i, path in enumerate(paths.values())}
    out.sort(key=lambda row: (order.get(row[1], len(order)), row[1].lower()))
    return out


def saved() -> dict[str, str]:
    """The keys changed in Settings: {action name: key ('' for none)}."""
    value = config.get(SETTING)
    if not isinstance(value, dict):
        return {}
    return {str(k): str(v) for k, v in value.items() if isinstance(v, str)}


def apply(window) -> None:
    """The keys changed in Settings, given to WINDOW's actions (the others keep the program's)."""
    changed = saved()
    for name, _title, act in commands(window):
        if act.property(USUAL) is None:
            act.setProperty(USUAL, _text(act.shortcuts()))  # (las de siempre, recordadas una vez)
        if name in changed:
            key = changed[name]
            act.setShortcuts([QKeySequence(key)] if key else [])
        elif _text(act.shortcuts()) != act.property(USUAL):
            # (una tecla cambiada antes y devuelta ahora a la de siempre)
            act.setShortcuts([QKeySequence(act.property(USUAL))] if act.property(USUAL) else [])


def save(keys: dict[str, str], window) -> None:
    """KEYS ({action name: key}) kept in the configuration: only those that differ from the program's."""
    usual_of = {name: usual(act) for name, _t, act in commands(window)}
    changed = {name: key for name, key in keys.items() if name in usual_of and key != usual_of[name]}
    config.set(SETTING, changed or None)
