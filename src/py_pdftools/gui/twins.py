"""Una segunda vista del mismo documento, en el otro lado de la vista dividida: para leer las notas del final
junto al texto, o dos lugares de un documento largo a la vez.

La segunda vista no es un documento aparte. Muestra una copia del archivo de la primera (su copia de trabajo,
si la tiene), y sus anotaciones son las de la primera: lo que se anota, deshace o guarda en ella se hace en la
primera, que luego se las devuelve. Los cambios de las páginas se hacen solo en la primera; la segunda los sigue.
Se cierra con la primera, nunca pregunta al cerrarse y no entra en la sesión."""

from __future__ import annotations

import shutil

from ..core.interface import tr


def open_twin(win):
    """A second view of WIN's document, on the other side of its split view, at the same page. The new window,
    or None (no document, or not in a window of tabs)."""
    from .window import _WINDOWS, MainWindow

    if win.doc is None or win.path is None or win.host is None:
        return None
    first = win.twin_of or win  # (a second view of a second view: of the first)
    host = first.host
    twin = MainWindow()
    twin.twin_of = first
    first.twins.append(twin)
    _WINDOWS.append(twin)
    # (al otro lado del primero: la vista se divide)
    side = 1 if host.side_of(first) is host.sides[0] else 0
    host.add(twin, side=side)
    twin.canvas.backend = first.canvas.backend
    twin.set_view_state(first.view_state())
    # Solo su copia, de una vez (cargar antes el archivo y luego la copia dejaba la página sin dibujar)
    twin.path, twin.password, twin.page = first.path, first.password, first.page
    follow(twin, first, force=True)
    if twin.doc is None:
        twin.close()
        return None
    twin.watch_file()  # (that is, not watched: see watching.py)
    twin.show_page(first.page)
    host.splitter.setSizes([1, 1])
    host.show_window(twin)
    twin.status(tr("A second view of {name}: what is annotated here goes to the first; the pages are changed "
                   "there", name=first.path.name))
    return twin


def follow(twin, first, force: bool = False) -> None:
    """TWIN shows FIRST as it is now: the same file (a copy of its working copy, read again only when that
    changed: FORCE, always) and the same annotations."""
    try:
        source = first.file
        stamp = (str(source), first.file_stamp())
        if force or stamp != twin.__dict__.get("_twin_stamp"):
            twin._twin_stamp = stamp
            # Una copia propia: la de la primera se borra cuando ella cambia o guarda
            copy = twin._new_work("-view")
            shutil.copyfile(source, copy)
            before = twin.work
            twin._load_work(copy, twin.page, known=first.known_in_file())
            if before is not None and before != copy:
                before.unlink(missing_ok=True)
        twin.annotations = list(first.annotations)
        twin.saved = list(first.saved)
        twin.layers = dict(first.layers)
        twin.selected = [i for i in twin.selected if i < len(twin.annotations)]
        twin.refresh()
    except (OSError, RuntimeError):
        pass  # (the first is closing, or its file is gone: the twin goes with it)


def refuses(win) -> bool:
    """In a second view, a change of the pages is refused (said in the status bar): True then."""
    if win.__dict__.get("twin_of") is None:
        return False
    win.status(tr("This is a second view: change the pages in the first one"), error=True)
    return True


def close_twins(first) -> None:
    """The second views of FIRST closed (its document goes, or another comes)."""
    for twin in list(first.__dict__.get("twins", [])):
        try:
            twin.close()
        except RuntimeError:
            pass
    first.twins = []
