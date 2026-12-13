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

import math
import multiprocessing
import threading
import time

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QProgressDialog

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
    reports: list = []  # (los avisos de cuánto lleva: un progress.Report cada uno)
    if thread:
        answer: list = []

        def work():
            # (los avisos son de cada hilo: se escuchan en el de la obra)
            progress.listen(reports.append)
            try:
                answer.append((True, func(*args)))
            except BaseException as e:  # noqa: BLE001
                answer.append((False, e))
            finally:
                progress.listen(None)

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

    ok, value = _wait(parent, text, done, receive, stop if cancel else None, news)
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
    """TEXT with how far the work is: “3 of 40”, and the part being done, if known."""
    count = tr("{done} of {total}", done=done, total=total)
    # (un aviso que ya trae la cuenta, como “120 of 800 KB” de una descarga, no la repite)
    if what.startswith(count):
        return f"{text}\n{what}"
    lines = [text, count]
    if what:
        lines.append(what)
    return "\n".join(lines)


def clock(seconds: float) -> str:
    """SECONDS as a time to read: '0:07', '12:40', '1:02:05'."""
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def left_text(seconds: float) -> str:
    """The time left, rounded as an estimate deserves: 'about 15 s', 'about 3 min'."""
    if seconds < 60:
        # (de cinco en cinco: los segundos exactos de una estimación saltarían sin sentido)
        return tr("about {seconds} s", seconds=max(5, 5 * math.ceil(seconds / 5)))
    minutes = math.ceil(seconds / 60)
    if minutes < 60:
        return tr("about {minutes} min", minutes=minutes)
    if minutes % 60 == 0:  # (no “1 h 0 min”)
        return tr("about {hours} h", hours=minutes // 60)
    return tr("about {hours} h {minutes} min", hours=minutes // 60, minutes=minutes % 60)


SHOW_TIME = 2.0  # seconds: before this, no time is shown (quick work needs none)
ESTIMATE_AFTER = 1.5  # seconds of a step, and...
ESTIMATE_SHARE = 0.03  # ...this much of it done, before its time left is guessed


def guess_left(news, step_elapsed: float) -> float | None:
    """The seconds left of the step NEWS (a progress.Report) is in, from STEP_ELAPSED, how long it has taken
    so far; None if it can't be guessed yet (too early, or a step that can't be measured)."""
    if news is None or not ESTIMATE_SHARE <= news.share < 1 or step_elapsed < ESTIMATE_AFTER:
        return None
    return step_elapsed * (1 - news.share) / news.share


def described(text: str, news, elapsed: float, left: float | None = None) -> str:
    """The dialog's text: TEXT; the step, if the work has some (“Step 2 of 4: Fonts”); how far it is (NEWS, a
    progress.Report, or None); and the time, ELAPSED since the work began, with LEFT, the seconds the step
    still needs, if they were guessed (see guess_left)."""
    lines = [text]
    if news is not None:
        if news.steps > 1:
            lines.append(tr("Step {step} of {steps}: {name}", step=news.step, steps=news.steps, name=news.name))
        if news.total > 0:
            lines += counted("", news.done, news.total, news.what).split("\n")[1:]
        elif news.what:
            lines.append(news.what)
        elif news.share < 0 and news.steps:
            lines.append(tr("(how long this step takes can't be measured)"))
    if elapsed >= SHOW_TIME:
        time_line = tr("{time} so far", time=clock(elapsed))
        if left is not None:
            # (el tiempo que queda es del paso en curso: el de los siguientes no se sabe aún)
            if news.steps > 1 and news.step < news.steps:
                time_line += " · " + tr("{left} left in this step", left=left_text(left))
            else:
                time_line += " · " + tr("{left} left", left=left_text(left))
        lines.append(time_line)
    return "\n".join(lines)


GUESS_EVERY = 1.0  # seconds: the time left guessed again at most this often (else it would flicker)
BAR = 1000  # (the bar's steps: the share of the whole work, in thousandths)


class Shown:
    """The dialog that tells how far a long work is (see described): the text, a bar out of BAR (going to and
    fro while a step can't be measured) and the time, with what is left. _wait shows it for work in the
    background; work done in the window (OCR in its own processes, a download) uses it as a context, which
    listens to core/progress.py meanwhile, and gives going() to the work as its callback."""

    def __init__(self, parent, text: str, cancel: str | None = None, can_stop: bool = True,
                 after: int = SHOW_AFTER):
        dialog = QProgressDialog(text, cancel or tr("Cancel"), 0, 0, parent)
        dialog.setWindowTitle("py-pdftools")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setAutoReset(False)
        dialog.setAutoClose(False)
        # (un ancho fijo en letras, no en píxeles: el texto cambia de líneas sin que el diálogo salte de tamaño)
        dialog.setMinimumWidth(dialog.fontMetrics().horizontalAdvance("M") * 34)
        if not can_stop:
            dialog.setCancelButton(None)
        dialog.hide()
        self.dialog, self.text = dialog, text
        self.cancelled = False
        self.on_cancel = None  # (what stops the work, for _wait: the process killed)
        dialog.canceled.connect(self._cancel)
        # Quick work shows no dialog: it shows after AFTER milliseconds
        self.shower = QTimer()
        self.shower.setSingleShot(True)
        self.shower.timeout.connect(dialog.show)
        self.shower.start(after)
        self.began = time.monotonic()
        self.last = None  # (el último aviso: el texto lo repite mientras no llega otro, con el tiempo al día)
        self.step_began, self.step_seen = self.began, 0
        self.shown = ""
        self.left, self.guessed, self.guessed_step = None, 0.0, 0  # (lo que queda del paso, y cuándo y en cuál)

    def _cancel(self) -> None:
        self.cancelled = True
        if self.on_cancel is not None:
            self.on_cancel()

    def update(self, heard=None) -> None:
        """The dialog brought up to date: with HEARD, a new progress.Report, if there is one; the time anyway."""
        now = time.monotonic()
        dialog = self.dialog
        if heard is not None:
            self.last = heard
            if heard.step != self.step_seen:  # (otro paso: su tiempo cuenta desde aquí)
                self.step_began, self.step_seen = now, heard.step
            # Con avisos, la barra deja de ir y venir: cuenta el trabajo entero (con pasos, cada uno con su peso)
            whole = heard.whole()
            if whole < 0:
                dialog.setMaximum(0)  # (un paso que no se puede medir: va y viene, pero se dice cuál es)
            else:
                dialog.setMaximum(BAR)
                dialog.setValue(round(BAR * whole))
        last = self.last
        # La estimación, una vez por segundo (y en cuanto cambia de paso); el texto, también sin avisos nuevos:
        # el tiempo sigue
        if now - self.guessed >= GUESS_EVERY or (last is not None and last.step != self.guessed_step):
            self.left = guess_left(last, now - self.step_began)
            self.guessed, self.guessed_step = now, (last.step if last is not None else 0)
        label = described(self.text, last, now - self.began, self.left)
        if label != self.shown:
            dialog.setLabelText(label)
            self.shown = label

    def events(self) -> None:
        """Let the window draw itself and take the click on Stop. Until the dialog shows, clicks and keys
        wait (they would change what the work uses); then the dialog keeps them from the window."""
        flags = QEventLoop.ProcessEventsFlag.AllEvents if self.dialog.isVisible() \
            else QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
        QApplication.processEvents(flags)

    def tell(self, news) -> None:
        """(In the window: core/progress.py's listener) NEWS, a progress.Report, shown at once."""
        self.update(news)
        self.events()

    def going(self, done: int | None = None, total: int | None = None, what: str = "") -> bool:
        """The callback of work done in the window: DONE of TOTAL, if given, reported (core/progress.py, in
        the step of the plan the work is in, if any); whether to go on (not if Stop was clicked)."""
        if done is not None and total is not None:
            progress.report(done, total, what)
        self.tell(None)
        return not self.cancelled

    def __enter__(self) -> Shown:
        progress.listen(self.tell)
        return self

    def __exit__(self, *exc) -> None:
        progress.listen(None)
        self.close()

    def close(self) -> None:
        self.shower.stop()
        # Se desconecta antes de cerrar: cerrar el diálogo también emite canceled.
        self.dialog.canceled.disconnect(self._cancel)
        self.dialog.close()
        self.dialog.deleteLater()


def _wait(parent, text: str, done, receive, stop, news=lambda: None):
    """Let the window draw itself until DONE(), with a dialog after SHOW_AFTER (see Shown); then RECEIVE().
    STOP, if given, stops the work when Cancel is clicked."""
    loop = QEventLoop()
    shown = Shown(parent, text, can_stop=stop is not None)
    shown.on_cancel = stop
    dialog = shown.dialog
    timer = QTimer()  # (it wakes the loop below, to look at the work again)
    timer.start(POLL)
    # WaitForMoreEvents sleeps until something happens; the POLL timer makes that at most 20 ms.
    while not shown.cancelled and not done():
        flags = QEventLoop.ProcessEventsFlag.AllEvents if dialog.isVisible() \
            else QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
        loop.processEvents(flags | QEventLoop.ProcessEventsFlag.WaitForMoreEvents)
        shown.update(news())
    # (los avisos que llegaron con el final: el trabajo pudo terminar entre dos miradas)
    news()
    timer.stop()
    cancelled = shown.cancelled
    shown.close()
    if cancelled:
        return False, Cancelled()
    return receive()
