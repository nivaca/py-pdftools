"""Juegos de teclas de otros lectores de PDF (Configuración > Atajos > Teclas como las de): las de Okular, Skim,
Evince y Papers, y SumatraPDF, tomadas de sus propias fuentes, para las órdenes que aquí hacen lo mismo. Elegir uno
llena la tabla de atajos: cada orden que el juego nombra toma su tecla, las demás conservan la de siempre, y la que
otra orden tenía y el juego da a una suya se le quita (una tecla no hace dos cosas). Las teclas de los modos
(Ctrl+1 … Ctrl+6, Ctrl+E) no se tocan: por eso faltan las herramientas de ratón de Okular (Ctrl+1 … Ctrl+6) y el
zoom de SumatraPDF con Ctrl+1 … Ctrl+3. Zathura no está: sus teclas cambian de sentido según su modo, a la manera
de vi, y no caben en un solo juego de teclas de ventana.

Las teclas van como QKeySequence las escribe (PortableText); las de Skim, de macOS, traducidas: Cmd es Ctrl, Opt
es Alt; las suyas con Ctrl+Cmd no tienen equivalente y no están."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence

from ..core.interface import N_

PORTABLE = QKeySequence.SequenceFormat.PortableText

# (nombre que se muestra, {orden: tecla}); las órdenes son acciones de la ventana (a_*) o herramientas
# (las de annotate/settings.SHORTCUTS)
PROFILES: dict[str, tuple[str, dict[str, str]]] = {
    "usual": (N_("py-pdftools"), {}),
    # part/part.cpp, part/pageview.cpp, shell/shell.cpp, part/annotationactionhandler.cpp; y las normas de KDE
    "okular": (N_("Okular"), {
        "a_close": "Ctrl+W", "a_revert": "F5", "a_goto_page": "Ctrl+G",
        "a_back": "Alt+Shift+Left", "a_forward": "Alt+Shift+Right",
        "a_actual": "Ctrl+0", "a_reading_full": "F11", "a_present": "Ctrl+Shift+P", "a_palette": "Ctrl+Alt+I",
        "a_thumbs": "F7", "a_add_bookmark": "Ctrl+B", "a_settings": "Ctrl+Shift+,", "a_doc_props": "Alt+Return",
        "highlight": "Alt+1", "underline": "Alt+2", "squiggly": "Alt+3", "strikeout": "Alt+4",
        "typewriter": "Alt+5", "freetext": "Alt+6", "note": "Alt+7", "ink": "Alt+8", "arrow": "Alt+9",
        "rect": "Alt+0",
    }),
    # Base.lproj/MainMenu.xib (keyEquivalent), con Cmd como Ctrl y Opt como Alt
    "skim": (N_("Skim"), {
        "a_close": "Ctrl+W", "a_find_next": "Ctrl+G", "a_find_previous": "Ctrl+Shift+G",
        "a_goto_page": "Ctrl+Alt+G", "a_next": "Alt+Down", "a_prev": "Alt+Up",
        "a_back": "Ctrl+[", "a_forward": "Ctrl+]", "a_actual": "Ctrl+0", "a_fit": "Ctrl+Shift+-",
        "a_turn_left": "Ctrl+L", "a_turn_right": "Ctrl+R", "a_outline": "Ctrl+Shift+T", "a_panel": "Ctrl+Shift+N",
        "a_add_bookmark": "Ctrl+D", "a_doc_props": "Ctrl+I",
        "freetext": "Ctrl+N", "note": "Ctrl+Alt+N", "underline": "Ctrl+Shift+M", "ink": "Ctrl+Alt+I",
    }),
    # shell/ev-application.c y evince-window.ui; Papers: shell/src/application.rs y pps-document-view.blp
    "evince": (N_("Evince and Papers"), {
        "a_close": "Ctrl+W", "a_revert": "Ctrl+R", "a_find_next": "Ctrl+G", "a_find_previous": "Ctrl+Shift+G",
        "a_goto_page": "Ctrl+L", "a_next": "Ctrl+PgDown", "a_prev": "Ctrl+PgUp",
        "a_back": "Alt+P", "a_forward": "Alt+N", "a_actual": "Ctrl+0", "a_fit_width": "W", "a_fit": "F",
        "a_spread": "D", "a_turn_left": "Ctrl+Left", "a_turn_right": "Ctrl+Right",
        "a_reading_full": "F11", "a_present": "F5", "a_thumbs": "F9", "a_caret": "F7",
        "a_add_bookmark": "Ctrl+D", "a_doc_props": "Alt+Return", "highlight": "Ctrl+H",
    }),
    # src/shared/Accelerators.cpp (la tabla de Windows)
    "sumatra": (N_("SumatraPDF"), {
        "a_close": "Ctrl+W", "a_goto_page": "Ctrl+G", "a_turn_left": "Ctrl+Shift+-",
        "a_turn_right": "Ctrl+Shift+=", "a_reading_full": "Ctrl+Shift+L", "a_present": "F5",
        "a_outline": "F12", "a_add_bookmark": "Ctrl+B", "a_doc_props": "Ctrl+D", "a_palette": "Ctrl+K",
        "a_back": "Alt+Left", "a_forward": "Alt+Right",
    }),
}


def _norm(key: str) -> str:
    return QKeySequence(key).toString(PORTABLE) if key else ""


def keys(profile: str, usual: dict[str, str]) -> dict[str, str]:
    """{order: key} for every order of USUAL ({order: its usual key}), as PROFILE has them: its own keys; the
    usual one of the others, unless the profile gives that key to an order of its own (then none)."""
    own = {k: _norm(v) for k, v in PROFILES.get(profile, PROFILES["usual"])[1].items()}
    taken = {v for v in own.values() if v}
    out = {}
    for order, key in usual.items():
        key = _norm(key)
        if order in own:
            out[order] = own[order]
        else:
            out[order] = "" if key in taken else key
    return out
