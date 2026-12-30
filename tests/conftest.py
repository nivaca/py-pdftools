from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys

import pytest


def _virtual_display() -> bool:
    """Start an X server of the tests' own (Xvfb), if it is installed: the windows are then drawn by a
    real X server, as on a desktop, without showing on the user's screen. Stopped when the tests end.
    False if it couldn't be started."""
    if not sys.platform.startswith("linux") or not shutil.which("Xvfb"):
        return False
    try:
        # -displayfd: Xvfb picks a free display, and writes its number on that file descriptor.
        server = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1920x1080x24", "-nolisten", "tcp"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        number = server.stdout.readline().decode().strip()
    except OSError:
        return False
    if not number.isdigit():
        server.kill()
        return False
    atexit.register(server.terminate)
    os.environ["DISPLAY"] = f":{number}"
    os.environ.pop("WAYLAND_DISPLAY", None)  # (Qt must take the X server, not the desktop's Wayland)
    os.environ["QT_QPA_PLATFORM"] = "xcb"
    return True


# Where the tests draw their windows, as PY_PDFTOOLS_TEST_DISPLAY says: 'xvfb' (the usual: an X server of their
# own, if Xvfb is installed, else offscreen), 'offscreen' (in memory), or 'screen' (the desktop's own display,
# to watch them). Not as QT_QPA_PLATFORM says: a desktop session sets it (to wayland), and the windows of the
# tests would show on the user's screen.
_DISPLAY = os.environ.get("PY_PDFTOOLS_TEST_DISPLAY", "xvfb")
if _DISPLAY != "screen" and not (_DISPLAY == "xvfb" and _virtual_display()):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(autouse=True)
def close_many_unasked(monkeypatch):
    """Closing several documents at once doesn't stop at its question (tests/test_close_many.py asks it)."""
    from py_pdftools.gui import tabs

    monkeypatch.setattr(tabs, "_ask_close_many", lambda parent, count, quitting: (True, True))


# Lo que Configuración > Rendimiento pone en efecto (gui/performance.py: apply) vive en los módulos, no en el archivo
# de configuración de cada prueba: una prueba que lo aplica lo dejaba puesto para las siguientes del mismo proceso
# (con la memoria “alta”, test_large_documents fallaba después de test_settings_apply).
_PERFORMANCE = (("canvas", "CACHE_BYTES"), ("canvas", "MAX_TILES"), ("canvas", "AHEAD"), ("canvas", "TRANSPARENT"),
                ("window", "MAX_THUMBS"), ("window", "ALL_THUMBS"), ("window", "DISK_THUMBS"),
                ("textselect", "TRANSPARENT"), ("scrolling", "SMOOTH"), ("scrolling", "WHEEL_SPEED"),
                ("scrolling", "TOUCHPAD_SPEED"), ("scrolling", "SCROLL_MS"), ("scrolling", "GLIDE"),
                ("scrolling", "ACCELERATION"), ("scrolling", "INERTIA"), ("performance", "ANTIALIAS"))


@pytest.fixture(autouse=True)
def performance_as_it_was():
    """The values of Settings > Performance in effect before the test, put back after it."""
    import importlib

    modules = {name: importlib.import_module(f"py_pdftools.gui.{name}")
               for name in ("canvas", "window", "textselect", "scrolling", "performance", "renderer")}
    saved = {(m, a): getattr(modules[m], a) for m, a in _PERFORMANCE}
    workers = dict(modules["renderer"].WORKERS)
    yield
    for (m, a), value in saved.items():
        setattr(modules[m], a, value)
    modules["renderer"].WORKERS.clear()
    modules["renderer"].WORKERS.update(workers)
    # (el suavizado de MuPDF está en el proceso, no en un módulo: se vuelve a poner como estaba)
    if isinstance(saved[("performance", "ANTIALIAS")], tuple):
        modules["performance"].set_antialias(saved[("performance", "ANTIALIAS")])


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    """A configuration folder of its own, so the tests don't read or change the user's."""
    monkeypatch.setenv("PY_PDFTOOLS_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    # And a socket of its own (see gui/instance.py): else a test that starts the program would hand its files to
    # the user's py-pdftools running in the background, which opened them (a test's PDF in the user's recent files).
    import uuid

    monkeypatch.setenv("PY_PDFTOOLS_SOCKET", f"py-pdftools-test-{uuid.uuid4().hex[:8]}")
    from py_pdftools.core import interface

    interface.use(None)
    yield
    from py_pdftools.gui import appearance

    appearance.apply_tooltips(True)  # (a test that applied the settings leaves the tooltips as Qt has them)


@pytest.fixture(autouse=True)
def pages_here(monkeypatch):
    """Pages rendered, and redacted copies saved, in the tests' own process, at once (a test may turn
    this off)."""
    from py_pdftools.gui import renderer
    from py_pdftools.gui.redact import background

    monkeypatch.setattr(renderer, "ENABLED", False)
    monkeypatch.setattr(background, "ENABLED", False)


@pytest.fixture(autouse=True)
def screen_left_alone(monkeypatch):
    """A presentation in a test doesn't keep the screen of whoever runs the tests awake (see gui/awake.py: its
    own test calls the system's functions through stand-ins)."""
    from py_pdftools.gui import awake

    monkeypatch.setattr(awake, "_screensaver", lambda method, *args: None)
    monkeypatch.setattr(awake, "_windows_state", lambda on: False)
    monkeypatch.setattr(awake, "_caffeinate", _no_caffeinate)


def _no_caffeinate():
    raise OSError("not in the tests")


@pytest.fixture(autouse=True)
def annotating_first(monkeypatch):
    """The window starts in the mode Annotate (its tests come from py-annotate's), not in Read, as it does
    the first time a user opens it (a test may set the mode itself)."""
    from py_pdftools.gui import window

    monkeypatch.setattr(window, "DEFAULT_MODE", "annotate")
    monkeypatch.setattr(window, "READ_ON_OPEN", False)  # (a document opened stays in the mode of the test)


@pytest.fixture(autouse=True)
def own_window_settings():
    """What the window keeps of itself (its mode, the arrangement of each mode, the toolbars...: see
    gui/state.py) goes in each test's own configuration folder (see own_config); what was read of another
    is forgotten."""
    from py_pdftools.gui import state

    state._CACHE.clear()
    yield


@pytest.fixture(autouse=True)
def own_cache(tmp_path_factory, monkeypatch):
    """The cache folder (where the working copies go: see gui/working.work_root) in a folder of the
    tests, never the user's own."""
    cache = tmp_path_factory.mktemp("cache")
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
    monkeypatch.setenv("LOCALAPPDATA", str(cache))


@pytest.fixture(autouse=True)
def unexpected_errors_fail(monkeypatch):
    """An error nothing caught fails the test, with its traceback, instead of opening the program's dialog,
    which no one closes (a run in one process stood still at it). test_errors.py sets its own dialog."""
    try:
        from py_pdftools.gui import errors
    except ImportError:  # (sin Qt: no hay diálogo)
        yield
        return
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(errors.Reporter, "dialog", lambda self, what, text: shown.append((what, text)))
    yield
    if shown:
        pytest.fail("an error nothing caught:\n" + "\n".join(text for _, text in shown), pytrace=False)


@pytest.fixture(autouse=True, scope="module")
def windows_of_the_file_deleted():
    """The windows a test file leaves open are deleted when it ends. In one process (uv run pytest, as in the
    serial run of CI) the tests of annotate/ and pages/ alone left 11,636 of them, and Qt took 85 s to delete
    them at exit (the whole suite, over half an hour); tools/test.py runs each file alone, where this changes
    nothing."""
    yield
    if "PySide6.QtWidgets" not in sys.modules:
        return  # (un archivo sin Qt: nada que borrar)
    import shiboken6
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    for widget in QApplication.topLevelWidgets():
        # (oculto y luego borrado: deleteLater no llama a closeEvent, que podría preguntar)
        widget.hide()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    # The lists of the program keep only windows still alive, so the next file finds none deleted.
    from py_pdftools import gui
    from py_pdftools.gui import tabs, window

    window._WINDOWS[:] = [w for w in window._WINDOWS if shiboken6.isValid(w)]
    tabs._HOSTS[:] = [h for h in tabs._HOSTS if shiboken6.isValid(h)]
    if gui._SPARE is not None and not shiboken6.isValid(gui._SPARE[0]):
        gui._SPARE = None


def pytest_collection_modifyitems(config, items):
    """PY_PDFTOOLS_TEST_SHARD=I/N keeps one test of every N, from the I-th (counting from 0): tools/test.py runs a
    long file in N processes so, and the suite no longer waits for its slowest file alone."""
    shard = os.environ.get("PY_PDFTOOLS_TEST_SHARD", "")
    if not shard:
        return
    i, n = (int(x) for x in shard.split("/"))
    # (en orden de recogida: las pruebas vecinas, que se parecen, van a procesos distintos)
    kept = [item for k, item in enumerate(items) if k % n == i]
    left = [item for k, item in enumerate(items) if k % n != i]
    if left:
        config.hook.pytest_deselected(items=left)
    items[:] = kept
