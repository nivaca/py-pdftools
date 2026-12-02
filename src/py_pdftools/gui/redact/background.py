"""Long work away from the window. Writing the redacted copy of a book and
checking it take seconds, and PyMuPDF keeps Python's lock all that time, so
a thread wouldn't let the window answer: the work is done in a process of
its own (see worker.py), while the window goes on drawing itself and shows
what is being done. The conversion to PDF/A or PDF/X, another program,
waits in a thread instead.

run() waits for the work and returns what it returns (or raises what it
raises), so that the steps of saving stay one after the other (see
saving.py); meanwhile the window can't be changed. If no process can be
started, the work is done in the window's own, as before.
"""

from __future__ import annotations

import multiprocessing
import threading

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QProgressDialog

from ...core import interface, progress
from ...redact import worker
from ...core.interface import tr

ENABLED = True  # (the tests turn it off: they want the work done at once)
SHOW_AFTER = 400  # milliseconds: quick work shows no dialog
POLL = 20  # milliseconds between looks at the work


class Cancelled(Exception):
    """The user stopped the work."""


def run(parent, text: str, func, *args, cancel: bool = False, thread: bool = False, made=None):
    """FUNC(*ARGS) in a process of its own (or, with THREAD, in a thread),
    showing TEXT, if it takes a while, in a dialog over PARENT, with a Cancel
    button if CANCEL (which raises Cancelled; only for work that can be
    stopped halfway without harm). MADE: the file the work writes, removed
    if it is cancelled. What FUNC reports (core/progress.py) shows as a
    count and a bar."""
    if not ENABLED:
        return func(*args)
    before = _leftovers(made)  # (what is there already: a cancelled work removes only what it left)
    reports: list = []  # (el último aviso de cuánto lleva: (hechos, total, qué))
    if thread:
        answer: list = []
        progress.listen(lambda done, total, what: reports.append((done, total, what)))

        def work():
            try:
                answer.append((True, func(*args)))
            except BaseException as e:  # noqa: BLE001
                answer.append((False, e))

        t = threading.Thread(target=work, daemon=True)
        t.start()
        # Un hilo no se puede parar desde fuera: stop queda en None y el diálogo no ofrece Cancelar.
        done, stop = (lambda: not t.is_alive()), None
        receive = lambda: answer[0]  # noqa: E731
        news = lambda: reports[-1] if reports else None  # noqa: E731
    else:
        # spawn, not fork: a forked copy of a process running Qt can hang, and spawn is what
        # Windows and macOS use anyway.
        context = multiprocessing.get_context("spawn")
        try:
            here, there = context.Pipe(duplex=False)
            heard, told = context.Pipe(duplex=False)  # (the reports of progress)
            process = context.Process(target=worker.run_and_send, args=(there, interface.code(), func, args, told),
                                      daemon=True)
            process.start()
        except Exception:  # (no process: do it here)
            return func(*args)
        # Se cierra aquí el extremo del hijo: si el proceso muere, recv() da EOFError en lugar de
        # esperar para siempre.
        there.close()
        told.close()

        def news():
            # (todos los avisos que esperan; cuenta el último)
            last = None
            try:
                while heard.poll():
                    last = heard.recv()
            except (EOFError, OSError):
                pass
            return last
        done = lambda: here.poll() or not process.is_alive()  # noqa: E731

        def receive():
            if here.poll():
                try:
                    return here.recv()
                except EOFError:
                    pass
            return (False, RuntimeError(tr("The work stopped before it was done")))

        # terminate() kills the process with no clean-up; the caller removes the half-written file.
        def stop():
            process.terminate()
            process.join()

    try:
        ok, value = _wait(parent, text, done, receive, stop if cancel else None, news)
    finally:
        if thread:
            progress.listen(None)
    if not thread:
        process.join()
        here.close()
        heard.close()
    if ok:
        return value
    if isinstance(value, Cancelled) and made is not None:
        # Lo escrito a medias no sirve: el archivo, si no estaba antes (si estaba, como el original de una copia
        # guardada encima, sigue intacto: el trabajo lo reemplaza solo al final), y los temporales que dejó
        for path in _leftovers(made) - before:
            path.unlink(missing_ok=True)
    raise value


def _leftovers(made) -> set:
    """MADE, if it is there, and the temporary files beside it (tmp….pdf, where the work writes first)."""
    if made is None:
        return set()
    from pathlib import Path

    made = Path(made)
    found = {made} if made.is_file() else set()
    try:
        found |= set(made.parent.glob("tmp*.pdf"))
    except OSError:
        pass
    return found


def counted(text: str, done: int, total: int, what: str = "") -> str:
    """TEXT with how far the work is: «3 of 40», and the part being done, if known."""
    count = tr("{done} of {total}", done=done, total=total)
    # (un aviso que ya trae la cuenta, como «120 of 800 KB» de una descarga, no la repite)
    if what.startswith(count):
        return f"{text}\n{what}"
    lines = [text, count]
    if what:
        lines.append(what)
    return "\n".join(lines)


def _wait(parent, text: str, done, receive, stop, news=lambda: None):
    """Let the window draw itself until DONE(), with a dialog after SHOW_AFTER;
    then RECEIVE(). Until the dialog shows, clicks and keys wait (they would
    change the boxes being saved); then the dialog keeps them from the window."""
    loop = QEventLoop()
    dialog = QProgressDialog(text, tr("Cancel"), 0, 0, parent)
    dialog.setWindowTitle("py-pdftools")
    dialog.setWindowModality(Qt.WindowModality.WindowModal)
    dialog.setAutoReset(False)
    dialog.setAutoClose(False)
    if stop is None:
        dialog.setCancelButton(None)
    dialog.hide()
    cancelled = []

    def cancel():
        cancelled.append(True)
        stop()

    dialog.canceled.connect(cancel)
    timer = QTimer()  # (it wakes the loop below, to look at the work again)
    timer.start(POLL)
    shower = QTimer()
    shower.setSingleShot(True)
    shower.timeout.connect(dialog.show)
    shower.start(SHOW_AFTER)
    # WaitForMoreEvents sleeps until something happens; the POLL timer makes that at most 20 ms.
    while not cancelled and not done():
        flags = QEventLoop.ProcessEventsFlag.AllEvents if dialog.isVisible() \
            else QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
        loop.processEvents(flags | QEventLoop.ProcessEventsFlag.WaitForMoreEvents)
        heard = news()
        if heard is not None:
            # Con avisos, la barra deja de ir y venir: cuenta, y dice cuánto lleva
            count, total, what = heard
            if total > 0:
                dialog.setMaximum(total)
                dialog.setValue(min(count, total))
                dialog.setLabelText(counted(text, count, total, what))
            elif what:  # (sin total, como una descarga sin tamaño: la barra va y viene, y se dice cuánto lleva)
                dialog.setLabelText(f"{text}\n{what}")
    # (los avisos que llegaron con el final: el trabajo pudo terminar entre dos miradas)
    news()
    timer.stop()
    shower.stop()
    # Se desconecta antes de cerrar: cerrar el diálogo también emite canceled.
    dialog.canceled.disconnect(cancel)
    dialog.close()
    dialog.deleteLater()
    if cancelled:
        return False, Cancelled()
    return receive()
