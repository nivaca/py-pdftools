"""The window of py-pdftools (PySide6 / Qt 6). Start it with ``py-pdftools-gui [file.pdf | https://…/file.pdf]``."""

from __future__ import annotations

import sys
from pathlib import Path


def app_icon():
    from PySide6.QtGui import QIcon

    icon = QIcon()
    # Los PNG de hicolor, de todos los tamaños: Qt elige el que corresponda a cada uso.
    hicolor = Path(__file__).resolve().parent.parent / "icons" / "linux" / "hicolor"
    for png in sorted(hicolor.glob("*/apps/py-pdftools.png")):
        icon.addFile(str(png))
    return icon


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # --version and --help are answered before Qt is imported, so they work without a display.
    if argv and argv[0] in ("--version", "-V"):
        from .. import __version__

        print(f"py-pdftools {__version__}")
        return 0
    if argv and argv[0] in ("--help", "-h"):
        print("Usage: py-pdftools-gui [file.pdf]   (the command line: py-pdftools --help)\n"
              "       py-pdftools-gui https://…/file.pdf\n"
              "                                     (a PDF of the web: downloaded into the Downloads folder, scanned\n"
              "                                      with ClamAV if Settings > Documents asks for it, and opened)\n"
              "       py-pdftools-gui --background  (in the tray, without a window: documents then open at once)\n"
              "       py-pdftools-gui --no-tray     (this time not in the background, whatever the settings say:\n"
              "                                      a program of its own, which ends with its last window)\n"
              "       py-pdftools-gui --synctex-forward LINE:COLUMN:file.tex file.pdf\n"
              "                                     (SyncTeX: the part of the PDF that line made; also\n"
              "                                      'file.pdf#src:LINE:file.tex')")
        return 0
    hidden = "--background" in argv  # (started with the session: in the tray, without a window)
    # --no-tray: esta vez, ni en segundo plano ni pasando los archivos a uno que ya corre (para probar una
    # versión desde el código sin cerrar la instalada); la configuración no cambia
    no_tray = "--no-tray" in argv
    if hidden and no_tray:
        print("py-pdftools-gui: --background and --no-tray can't go together", file=sys.stderr)
        return 2
    argv = [a for a in argv if a not in ("--background", "--no-tray")]
    # --synctex-forward LÍNEA:COLUMNA:fuente.tex doc.pdf, como en Zathura: el PDF con el lugar #src:...
    if "--synctex-forward" in argv:
        at = argv.index("--synctex-forward")
        given = argv[at + 1:at + 3]
        if len(given) < 2 or given[0].count(":") < 2:
            print("py-pdftools-gui: --synctex-forward LINE:COLUMN:file.tex file.pdf", file=sys.stderr)
            return 2
        line, column, source = given[0].split(":", 2)
        argv = argv[:at] + [f"{given[1]}#src:{line}:{column or 0}:{Path(source).resolve()}"] + argv[at + 3:]
    # (a file may come with a place, book.pdf#page=12, book.pdf#nameddest=intro; or be an address of the web, which
    # is downloaded and opened, as with File > Open a PDF online. core/places.py: nothing heavy is imported yet)
    from ..core.places import is_url, split_place

    # (los PDF, y los libros y documentos que se abren hechos PDF: core/formats.py)
    from ..core.formats import openable

    files = [a for a in argv if is_url(a) or openable(split_place(a)[0])]
    # In the background (the setting): if the program runs already, it opens the files, at once, and this
    # start ends here, before Qt and the window are loaded (handoff.py doesn't import them: on Linux and macOS a
    # socket of the standard library reaches the program running).
    from . import handoff

    if hidden and handoff.running():  # (en segundo plano ya: nada que hacer)
        return 0
    if not hidden and not no_tray and handoff.enabled() and handoff.send(files):
        return 0
    # Tesseract (sus idiomas) y Ghostscript se buscan ya, en otro hilo, mientras se carga lo demás: buscarlos
    # los ejecuta, y la ventana los necesita (el menú OCR, Guardar como PDF/A).
    from ..core import conform, ocr, once, searchpath

    # (abierto desde el menú del escritorio, el PATH no tiene lo que añade el intérprete de órdenes: TeX Live en
    # /opt/texlive, por ejemplo; se añade antes de buscar nada)
    searchpath.widen()
    once.ahead(ocr.system_tessdata, conform.ghostscript)
    # El idioma configurado se fija antes de crear la ventana: sus textos se traducen al construirse.
    from ..core import interface

    interface.use_configured()
    from PySide6.QtCore import QLoggingCategory
    from PySide6.QtWidgets import QApplication

    from .window import _WINDOWS, MainWindow, install_qt_translations

    # Los mensajes de las bibliotecas de KDE (kf.*: el diálogo de archivos de Plasma, sus traducciones) no dicen
    # nada del programa y llenaban la terminal; QT_LOGGING_RULES, si el usuario la pone, manda sobre esto.
    QLoggingCategory.setFilterRules("kf.*=false")

    # An application may exist already (the tests make one): it is reused. The program's own takes the events Qt
    # gives only to it (the pen's: see application.py).
    from .application import Application

    app = QApplication.instance() or Application([sys.argv[0]] + argv)
    app.setApplicationName("py-pdftools")
    app.setOrganizationName("py-pdftools")
    app.setDesktopFileName("py-pdftools")
    app.setWindowIcon(app_icon())
    from . import errors

    errors.install(app)  # (an error nothing caught: shown in a dialog, not only in the terminal)
    from .attachments import forget_opened

    forget_opened()  # (the copies of attached files opened some days ago)
    install_qt_translations()
    from . import performance

    performance.apply()  # (the memory profile, the transparency, the antialiasing: Settings > Performance)
    from .renderer import renderer

    # Los procesos que dibujan las páginas arrancan ya, mientras se construye la ventana: la primera página no
    # espera a que arranquen (con el número de procesos que acaba de fijar el perfil de memoria).
    renderer().warm("view")
    from . import appearance

    appearance.apply()  # (the colours and the size of the interface: Settings > Appearance)
    # La hoja de estilo del alto contraste se quita antes de salir: si Qt la destruye después que la aplicación,
    # el programa puede romperse al terminar (un fallo de segmentación, no siempre).
    app.aboutToQuit.connect(lambda: app.setStyleSheet(""))
    # (las páginas copiadas, sueltas del portapapeles antes de salir: véase let_go_of_pages)
    app.aboutToQuit.connect(let_go_of_pages)
    if sys.platform == "darwin":  # (los documentos del Finder y el clic en el Dock: ver appevents.py)
        from . import appevents

        appevents.install(app, open_window, any_window_shown, hidden)
    if hidden:
        # Solo el icono de la bandeja; una ventana se prepara, oculta, para el primer documento (ver spare).
        if not background(True):
            print("py-pdftools-gui: it could not start in the background", file=sys.stderr)
            return 1
        return app.exec()
    win = MainWindow()
    # La ventana entra en _WINDOWS como las que se reconstruyen al cambiar de idioma; change_language la saca
    # de ahí.
    _WINDOWS.append(win)
    # Without files, those open when the program was last ended, if the settings say so.
    if not files and _reopen():
        files = [f for f in session() if Path(f).is_file()]
    # Only the first PDF among the arguments is opened here (the others, each in a window of its own).
    if files and is_url(files[0]):
        # (después de mostrarse la ventana: la descarga muestra su avance sobre ella)
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, win, lambda url=files[0]: win.open_url(url, pdf_only=True))
    elif files:
        path, place = split_place(files[0])
        win.open_path(Path(path), place)
    if _setting("tabs"):  # (the window as the first tab of a window of tabs: the others go there too)
        from .tabs import host_for_new_tab

        host_for_new_tab(win).show()
    else:
        win.show()
    for other in files[1:]:
        open_window(other)
    if handoff.enabled() and not no_tray:
        background(True)
    from PySide6.QtCore import QTimer

    # (un momento después de mostrarse: el aviso de la versión nueva, sobre las páginas)
    QTimer.singleShot(1500, win, lambda: new_version_notice(win))  # (with WIN as context: not after it is gone)
    return app.exec()


def new_version_notice(win) -> bool:
    """At the first start of a new version: a notice over WIN, with What's new, once (not after a first install,
    nor with the setting whats_new_notice off). Whether it was shown."""
    from .. import __version__
    from ..core import config
    from ..core.interface import tr

    try:
        seen = str(config.get("seen_version") or "")
        wanted = bool(config.get("whats_new_notice"))
        if seen == __version__:
            return False
        config.set("seen_version", __version__)  # (once: the next start says nothing)
    except (OSError, config.ConfigError):
        return False
    if not seen or not wanted:
        return False  # (a first install has no news; and some prefer silence)
    try:
        win.notify(tr("py-pdftools {version}: there are new things", version=__version__),
                   [(tr("What's new"), win.whats_new)])
    except RuntimeError:  # (the window was closed meanwhile)
        return False
    return True


_INSTANCE = None  # (the program in the background, if it is: see instance.py)


def _reopen() -> bool:
    return _setting("reopen")


def _setting(name: str) -> bool:
    from ..core import config

    try:
        return bool(config.get(name))
    except config.ConfigError:
        return False


def session() -> list[str]:
    """The documents open when the program was last ended (see save_session)."""
    from .state import State

    value = State("window").value("session", [])
    return [str(v) for v in (value if isinstance(value, list) else [value] if value else [])]


def save_session(paths: list) -> None:
    from .state import State

    State("window").setValue("session", [str(p) for p in paths if p])


_QUITTING = False  # (while Quit closes the windows: the session was saved before, with all of them)


def open_window(path=None):
    """A window (with the document at PATH, a path or 'book.pdf#page=3'): an empty one shown already takes
    it, else a new one."""
    from ..core.fetch import is_url
    from .navigation import split_place
    from .window import _WINDOWS, MainWindow

    # Una dirección de la web: una ventana vacía (o una pestaña), y en ella la descarga
    if path is not None and is_url(str(path)):
        win = open_window(None)
        win.open_url(str(path), pdf_only=True)
        return win
    if path is not None:
        # (un lugar de SyncTeX en un documento que ya está abierto: allí, sin abrirlo otra vez)
        file, place = split_place(str(path))
        shown = showing(Path(file)) if "src" in place else None
        if shown is not None:
            shown.go_to_place(place)
            return shown
    if _setting("tabs"):  # (in a tab of the last window of tabs: see tabs.py)
        from .tabs import open_in_tab

        return open_in_tab(path)
    empty = next((w for w in _WINDOWS if w.is_open() and w.host is None and w.path is None), None)
    win = empty
    if win is None:
        win = take_spare() or MainWindow()
        _WINDOWS.append(win)
    if path is not None:
        file, place = split_place(str(path))
        win.open_path(Path(file), place)
    win.show()
    win.raise_()
    win.activateWindow()
    return win


def showing(path: Path):
    """The window (or tab) that shows the document at PATH, brought to the front; None if none does."""
    from .window import _WINDOWS

    for w in _WINDOWS:
        if w.is_open() and w.path is not None and w.path.resolve() == path.resolve():
            if w.host is not None:
                w.host.show_window(w)
                w.host.raise_()
                w.host.activateWindow()
            else:
                w.raise_()
                w.activateWindow()
            return w
    return None


def any_window_shown() -> bool:
    """Whether a window of the program (or of tabs) is on the screen."""
    from .tabs import _HOSTS
    from .window import _WINDOWS

    return any(w.isVisible() for w in (*_WINDOWS, *_HOSTS))


def let_go_of_pages() -> bool:
    """Before the program ends: the pages copied (paging.copy_pages) let go of by the clipboard. With Fedora's
    PySide6 (6.11), data of the program's own left on the clipboard made it crash as it ended; the file of the
    pages stays where it is. Whether there were any."""
    from PySide6.QtWidgets import QApplication

    from .paging import PAGES_MIME

    board = QApplication.clipboard()
    data = board.mimeData() if board is not None else None
    if data is None or not data.hasFormat(PAGES_MIME):
        return False
    board.clear()
    return True


def quit_all(windows_only: bool = False) -> bool:
    """Close every window (each asks about what is not saved), then end the program; with WINDOWS_ONLY, and the
    program in the background, it goes on running there (its tray icon stays). False if one stayed."""
    from PySide6.QtWidgets import QApplication

    from .tabs import may_close_many
    from .window import _WINDOWS

    global _QUITTING
    open_now = [w for w in _WINDOWS if w.is_open()]
    # Con más de un documento abierto, se pregunta antes (Settings > General: véase tabs.may_close_many).
    if not may_close_many(QApplication.activeWindow(), open_now, quitting=True):
        return False
    # (the documents open now are those to open again next time, if the settings say so)
    save_session([w.path for w in _WINDOWS if w.is_open() and w.path is not None and w.twin_of is None])
    _QUITTING = True
    try:
        for win in list(_WINDOWS):
            if win.is_open() and not win.close():
                return False
    finally:
        _QUITTING = False
    # (en segundo plano y solo las ventanas: el programa sigue, con su icono en la bandeja)
    if windows_only and _INSTANCE is not None and _INSTANCE.server is not None:
        return True
    if _INSTANCE is not None:
        _INSTANCE.stop()
    QApplication.instance().quit()
    return True


def end() -> None:
    """End the program, also if it was running in the background."""
    from PySide6.QtWidgets import QApplication

    if _INSTANCE is not None:
        _INSTANCE.stop()
    QApplication.instance().quit()


def background(on: bool) -> bool:
    """Keep running in the background (ON), or not, from now on. Whether it could. In the background, a
    window is kept ready (see spare)."""
    global _INSTANCE, _SPARE
    from .instance import Instance

    if on:
        if _INSTANCE is None:
            _INSTANCE = Instance(open_window, quit_all)
        started = _INSTANCE.start()
        if started:
            _later_spare()
        return started
    if _INSTANCE is not None:
        _INSTANCE.stop()
    if _SPARE is not None:
        _SPARE[0].deleteLater()
        _SPARE = None
    return True


# ----------------------------------------------------------------- a window kept ready

# A window made beforehand, hidden, while the program waits in the background: the next document opened from
# outside (or New window in the tray) takes it, instead of making one then (about a third of a second, and
# more on a slow machine). It is made again after. A window made before the settings changed is not used: it
# would show them as they were (see _looks).
_SPARE: tuple | None = None  # (the window, the settings it was made with)
SPARE_DELAY_MS = 1500  # (made a moment after the program is idle, not while the user waits)
# Y no mientras se trabaja: hacerla ocupa el programa unos 350 ms (más de 900 con el procesador frenado), y si
# se está desplazando las páginas recién abiertas, se notaba como un tirón. Se espera a que el ratón y el
# teclado lleven IDLE_S quietos, mirando de nuevo cada SPARE_RETRY_MS.
IDLE_S = 1.0
SPARE_RETRY_MS = 500


def _looks() -> tuple:
    """What a window takes from the settings when it is made: the settings, and the language, toolbars and
    mode the windows keep (see state.py)."""
    from ..core import config, interface
    from .state import State

    # (solo los ajustes: lo que la ventana guarda de sí misma va en el mismo archivo y cambia a menudo)
    try:
        conf = repr(sorted(config.read().get("parameters", {}).items()))
    except config.ConfigError:
        conf = ""
    qs = State("window")
    keys = ("toolbar_contents", "toolbar_looks", "toolbars", "mode", "reading", "thumbnails", "gaps", "spread")
    return conf, interface.code(), tuple(str(qs.value(k, "")) for k in keys)


def _later_spare():
    from PySide6.QtCore import QTimer

    QTimer.singleShot(SPARE_DELAY_MS, _spare_when_idle)


def _spare_when_idle():
    """The window kept ready made now, if the mouse and the keyboard have been still for IDLE_S; else a moment
    later."""
    from PySide6.QtCore import QTimer

    from .sidebuttons import idle_for

    if idle_for() < IDLE_S:
        QTimer.singleShot(SPARE_RETRY_MS, _spare_when_idle)
        return
    prepare_spare()


def prepare_spare():
    """Make the window kept ready, if the program is in the background and has none."""
    global _SPARE
    if _INSTANCE is None or _INSTANCE.server is None or _SPARE is not None:
        return
    from .window import MainWindow

    win = MainWindow()
    _SPARE = (win, _looks())


def take_spare():
    """The window kept ready (and another one made, a moment later); None if there is none, or it was made
    with settings that changed since."""
    global _SPARE
    if _SPARE is None:
        return None
    win, looks = _SPARE
    _SPARE = None
    _later_spare()
    if looks != _looks():
        win.deleteLater()
        return None
    return win
