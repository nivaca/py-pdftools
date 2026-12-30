"""Running in the background (gui/instance.py): a second start gives its files to the program running,
which opens them; Quit ends it; the setting turns it on and off."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from py_pdftools import gui
from py_pdftools.core import config, private
from py_pdftools.gui import handoff, instance
from py_pdftools.gui.window import _WINDOWS


@pytest.fixture
def app(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    # (a socket of the test's own: never that of a py-pdftools the user has running)
    monkeypatch.setenv("PY_PDFTOOLS_SOCKET", f"py-pdftools-test-{uuid.uuid4().hex[:8]}")
    monkeypatch.setenv("HOME", str(tmp_path))
    # (these tests start from a window without tabs that ends with its last window, not from the defaults)
    config.set_many({"background": False, "quit_ends_all": False, "reopen": False, "tabs": False,
                     "lone_tab": False})
    yield app
    gui.background(False)
    for win in list(_WINDOWS):
        win.annotations = win.saved = []
        win.close()
    _WINDOWS.clear()
    app.setQuitOnLastWindowClosed(True)


def pdf(path):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), path.stem)
    doc.save(path)
    return path


def wait(app, done, seconds=10):
    end = time.time() + seconds
    while not done() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def test_a_window_kept_ready_becomes_a_tab(app, tmp_path, monkeypatch):
    """With tabs (the default), a document given to the program running goes in a tab: the window kept ready
    becomes that tab, instead of a new one being made."""
    from py_pdftools.gui import tabs

    monkeypatch.setattr(gui, "SPARE_DELAY_MS", 0)
    config.set("tabs", True)
    assert gui.background(True)
    gui.prepare_spare()
    spare = gui._SPARE[0]
    win = gui.open_window(pdf(tmp_path / "a.pdf"))
    assert win is spare and win.path.name == "a.pdf"
    assert win.host is not None and win in win.host.windows() and win.host.isVisible()
    # (the next one too, once another is ready)
    wait(app, lambda: gui._SPARE is not None, seconds=5)
    second = gui._SPARE[0]
    other = gui.open_window(pdf(tmp_path / "b.pdf"))
    assert other is second and other.host is win.host and len(win.host.windows()) == 2
    gui.background(False)
    for host in list(tabs._HOSTS):
        for w in host.windows():
            w.annotations = w.saved = []
        host.close()


def test_files_given_to_the_program_running(app, tmp_path):
    before = list(_WINDOWS)  # (windows other tests left: not this test's)
    assert gui.background(True)
    assert not app.quitOnLastWindowClosed() and instance.server_name().startswith("py-pdftools-test-")
    # (another start, sending its files: a process of its own, as when py-pdftools-gui is started again; the
    # program running answers from here)
    files = [str(pdf(tmp_path / "one.pdf")), str(pdf(tmp_path / "two.pdf"))]
    # (up to three times: with the machine busy, as when every test file runs at once, the answer may come
    # later than instance.TIMEOUT_MS, and the start would then open a window of its own)
    for _ in range(3):
        sender = subprocess.Popen([sys.executable, "-c", f"from py_pdftools.gui import instance; "
                                                          f"print(instance.send({files!r}))"],
                                  stdout=subprocess.PIPE, text=True)
        wait(app, lambda: sender.poll() is not None, seconds=30)
        if sender.stdout.read().strip() == "True":
            break
    else:
        pytest.fail("the program running never took the files")
    def opened():
        # (each name once: a hand-off answered too late may have opened them already)
        return sorted({w.path.name for w in _WINDOWS if w not in before and w.path is not None})

    wait(app, lambda: len(opened()) == 2)
    assert opened() == ["one.pdf", "two.pdf"]
    # (the last window closed: the program goes on)
    for win in list(_WINDOWS):
        win.close()
    assert gui._INSTANCE.server is not None
    gui.background(False)
    assert app.quitOnLastWindowClosed() and gui._INSTANCE.server is None
    assert not instance.send([])  # (no program running: nobody answers)


def test_a_second_start_loads_neither_qt_nor_pymupdf(app, tmp_path):
    """The start that gives its files to the program running ends before Qt and PyMuPDF are loaded (they took
    some 100 ms of the 130 it lasted): on Linux and macOS it speaks through a socket of the standard library."""
    if sys.platform == "win32":
        pytest.skip("on Windows the pipe is reached with QLocalSocket")
    config.set("background", True)
    before = list(_WINDOWS)
    assert gui.background(True)
    book = pdf(tmp_path / "book.pdf")
    code = ("import sys; from py_pdftools.gui import main; done = main([sys.argv[1] + '#page=1']); "
            "print(done, sorted({m.split('.')[0] for m in sys.modules} & {'PySide6', 'shiboken6', 'pymupdf'}))")
    out = ""
    for _ in range(3):  # (on a busy machine the answer may come late: see test_files_given_to_the_program_running)
        # (en un grupo de procesos propio: si se hace un programa, sus procesos de dibujo heredan su salida)
        start = subprocess.Popen([sys.executable, "-c", code, str(book)], stdout=subprocess.PIPE, text=True,
                                 start_new_session=True)
        wait(app, lambda: start.poll() is not None, seconds=30)
        if start.poll() is None:
            # Sin respuesta a tiempo, el arranque se hizo un programa propio, que no termina y además tomó el
            # nombre del socket: se mata con todo su grupo, y el servidor de aquí vuelve a escuchar antes del
            # siguiente intento (sin esto, la prueba esperaba para siempre, como en el %check de un RPM).
            os.killpg(start.pid, signal.SIGKILL)
            start.communicate()
            gui.background(False)
            assert gui.background(True)
            continue
        out = start.stdout.read().strip()
        if out.startswith("0 "):
            break
    assert out == "0 []", out
    wait(app, lambda: any(w.path is not None and w.path.name == "book.pdf" for w in _WINDOWS if w not in before))
    assert any(w.path is not None and w.path.name == "book.pdf" for w in _WINDOWS if w not in before)
    gui.background(False)


def test_a_second_start_ends_at_once(app, tmp_path, monkeypatch):
    """With the setting on and a program running, the second start gives it the files and ends, without a
    window of its own."""
    config.set("background", True)
    sent = []
    monkeypatch.setattr(handoff, "send", lambda files: sent.append(files) or True)
    before = len(_WINDOWS)
    assert gui.main([str(tmp_path / "x.pdf")]) == 0
    assert sent == [[str(tmp_path / "x.pdf")]] and len(_WINDOWS) == before
    config.set("background", False)
    monkeypatch.setattr(handoff, "send", lambda files: pytest.fail("not asked when the setting is off"))
    monkeypatch.setattr(app, "exec", lambda: 0)
    assert gui.main([]) == 0 and len(_WINDOWS) == before + 1


def test_no_tray(app, tmp_path, monkeypatch, capsys):
    """--no-tray: with the setting on, this start neither gives its files to the program running nor goes
    into the background: a program of its own (to try a version from the source beside the one installed).
    The setting stays as it was."""
    config.set("background", True)
    monkeypatch.setattr(handoff, "send", lambda files: pytest.fail("given to the program running"))
    started = []
    monkeypatch.setattr(gui, "background", lambda on: started.append(on) or True)
    monkeypatch.setattr(app, "exec", lambda: 0)
    before = len(_WINDOWS)
    assert gui.main(["--no-tray"]) == 0
    assert started == [] and len(_WINDOWS) == before + 1 and config.get("background") is True
    assert gui.main(["--no-tray", "--background"]) == 2
    assert "can't go together" in capsys.readouterr().err
    assert gui.main(["--help"]) == 0 and "--no-tray" in capsys.readouterr().out


def test_quit_and_the_setting(app, tmp_path, monkeypatch):
    from py_pdftools.gui.prefs import SettingsDialog

    win = gui.open_window(pdf(tmp_path / "doc.pdf"))
    dialog = SettingsDialog(win.prefs, win)
    # (the keys its tooltips name are those of the window, as they are now)
    assert "File > Quit (Ctrl+Q)" in dialog.quit_all.toolTip() and "(F1)" in dialog.hints.toolTip()
    assert "Annotations panel (F4)" in dialog.annot_panel.toolTip()
    assert not dialog.background.isChecked()
    dialog.background.setChecked(True)
    dialog.accept()
    assert config.get("background") is True and gui._INSTANCE.server is not None
    quits = []
    monkeypatch.setattr(app, "quit", lambda: quits.append(1))
    # File > Quit: the windows only; the program goes on in the background (its tray icon too)
    assert dialog.quit_all.isEnabled() and not dialog.quit_all.isChecked()
    assert win.quit_program() and quits == [] and not win.isVisible() and gui._INSTANCE.server is not None
    # Con la casilla de Configuración, Salir lo termina todo
    win = gui.open_window(pdf(tmp_path / "other.pdf"))
    dialog = SettingsDialog(win.prefs, win)
    dialog.quit_all.setChecked(True)
    dialog.accept()
    assert config.get("quit_ends_all") is True
    assert win.quit_program() and quits == [1] and not win.isVisible() and gui._INSTANCE.server is None
    # (the tray's Quit always ends it all)
    config.set("quit_ends_all", False)
    gui.background(True)
    gui._INSTANCE.quit_all()
    assert quits == [1, 1] and gui._INSTANCE.server is None


def test_the_name_of_the_socket(monkeypatch, tmp_path):
    monkeypatch.delenv("PY_PDFTOOLS_SOCKET", raising=False)
    short = tmp_path / "r"
    short.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run" if not short.exists() else str(short))
    name = instance.server_name()
    assert name == str(short / "py-pdftools.socket") or len(str(short)) > instance.MAX_PATH - 20
    long = tmp_path / ("x" * 120)
    long.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(long))
    # (too long for a socket: in the program's own folder of the cache)
    assert instance.server_name() == str(private.cache_base() / "run" / "py-pdftools.socket")


@pytest.mark.skipif(sys.platform == "win32", reason="Unix sockets")
def test_the_socket_without_a_runtime_folder(monkeypatch):
    """Without XDG_RUNTIME_DIR the socket goes in a folder of the user's own (0700), never in a shared one
    under a name anybody can guess; a folder others can write in, or another's, is refused."""
    import tempfile

    import shutil

    # (a short folder of the test's own: the path of a socket can't be long)
    short = Path(tempfile.mkdtemp(prefix="pt"))
    try:
        _socket_without_a_runtime_folder(monkeypatch, short)
    finally:
        shutil.rmtree(short)


def _socket_without_a_runtime_folder(monkeypatch, tmp_path):
    import os
    import stat
    import tempfile

    monkeypatch.delenv("PY_PDFTOOLS_SOCKET", raising=False)
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    name = Path(instance.server_name())
    info = os.lstat(name.parent)
    assert name.parent == tmp_path / "cache" / "py-pdftools" / "run"
    assert stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700
    # (una carpeta abierta a todos, hecha antes por otro: ni la de la caché ni la temporal)
    name.parent.chmod(0o777)
    ours = tmp_path / "tmp" / f"py-pdftools-{os.getuid()}"
    ours.mkdir(mode=0o700)
    ours.chmod(0o777)
    assert instance.server_name() is None
    assert not instance.running() and not instance.send([])
    assert not instance.Instance(lambda path: None, lambda: None).start()  # (no background then)
    # A link in place of the folder is refused too
    ours.rmdir()
    ours.symlink_to(tmp_path)
    assert instance.server_name() is None
    ours.unlink()
    # (de otro usuario, aunque sea 0700)
    name.parent.chmod(0o700)
    monkeypatch.setattr(private, "_uid", lambda: os.getuid() + 1)
    assert instance.server_name() is None


@pytest.mark.skipif(sys.platform == "win32", reason="Unix sockets")
def test_the_paths_go_only_to_the_same_user(app, tmp_path, monkeypatch):
    """Before the paths are sent, the program that answers is checked to be the user's own."""
    import os

    monkeypatch.setenv("PY_PDFTOOLS_SOCKET", str(tmp_path / "s.socket"))
    opened = []
    server = instance.Instance(opened.append, lambda: None)
    assert server.start()
    try:
        conn = handoff._connect()
        assert conn is not None and handoff._peer_uid(conn) == os.getuid()
        conn.close()
        # (another user's program at the other end: nothing is written to it)
        monkeypatch.setattr(handoff, "_my_uid", lambda: os.getuid() + 1)
        assert handoff._connect() is None
        assert not handoff.send([str(tmp_path / "secret.pdf")])
        for _ in range(20):
            app.processEvents()
        assert opened == []
    finally:
        server.stop()


def test_the_pipe_of_windows_cannot_be_guessed(tmp_path, monkeypatch):
    """On Windows the pipe is named after a secret of the user's (kept in the cache folder) and the session:
    the same for each start of the user, another for another user; today's name if there is no secret."""
    import re

    monkeypatch.setattr(private, "cache_base", lambda: tmp_path / "a" / "py-pdftools")
    name = handoff._pipe_name()
    assert re.fullmatch(r"py-pdftools-[0-9a-f]{32}-\d+", name) and handoff._pipe_name() == name
    monkeypatch.setattr(private, "cache_base", lambda: tmp_path / "b" / "py-pdftools")
    assert handoff._pipe_name() != name  # (another user, another secret)
    (tmp_path / "c").write_text("")  # (no folder for the secret: the name of before)
    monkeypatch.setattr(private, "cache_base", lambda: tmp_path / "c" / "py-pdftools")
    assert handoff._pipe_name() == f"py-pdftools-{handoff.getpass.getuser()}"


class FakeSocket:
    """A QLocalSocket that brings one line."""

    def __init__(self, line: bytes):
        self.line, self.written = line, b""

    def canReadLine(self):
        return True

    def readLine(self):
        from PySide6.QtCore import QByteArray

        return QByteArray(self.line)

    def write(self, data):
        self.written += data

    def waitForBytesWritten(self, ms):
        return True

    def disconnectFromServer(self):
        pass


def test_one_name_is_not_a_list_of_letters():
    """An "open" that is one string is one file, not one per character; other values are not opened."""
    opened = []
    server = instance.Instance(opened.append, lambda: None)
    server._read(FakeSocket(b'{"open": "/tmp/book.pdf"}\n'))
    assert opened == ["/tmp/book.pdf"]
    opened.clear()
    server._read(FakeSocket(b'{"open": ["/a.pdf", 3, {"x": 1}, "/b.pdf"]}\n'))
    assert opened == ["/a.pdf", "/b.pdf"]
    opened.clear()
    server._read(FakeSocket(b'{"open": 12}\n'))
    assert opened == [None]  # (just a window, as with no files)
    opened.clear()
    server._read(FakeSocket(b'[' * 100000 + b'\n'))  # (too deep for json: as nothing)
    assert opened == [None]


def test_the_permission_to_come_to_the_front(app, monkeypatch):
    """The start's XDG_ACTIVATION_TOKEN goes with its files; on Wayland, the program running puts it where Qt
    reads it while the window comes up, and takes it away when it was not used."""
    from PySide6.QtGui import QGuiApplication

    asked = []
    monkeypatch.setattr(handoff, "_ask", lambda message: asked.append(message) or True)
    monkeypatch.setenv("XDG_ACTIVATION_TOKEN", "abc-123")
    assert handoff.send(["/tmp/book.pdf"])
    assert asked[-1]["token"] == "abc-123"
    monkeypatch.delenv("XDG_ACTIVATION_TOKEN")
    handoff.send(["/tmp/book.pdf"])
    assert "token" not in asked[-1]  # (started from a terminal: there is none)
    # (el programa que corre: el permiso está puesto mientras se abre la ventana)
    monkeypatch.setattr(instance, "TOKEN_MS", 50)
    monkeypatch.setattr(QGuiApplication, "platformName", staticmethod(lambda: "wayland"))
    seen = []
    server = instance.Instance(lambda path: seen.append(os.environ.get("XDG_ACTIVATION_TOKEN")), lambda: None)
    server._read(FakeSocket(b'{"open": ["/a.pdf"], "token": "tok-1"}\n'))
    assert seen == ["tok-1"]
    wait(app, lambda: "XDG_ACTIVATION_TOKEN" not in os.environ, seconds=2)
    assert "XDG_ACTIVATION_TOKEN" not in os.environ  # (unused: gone, never to bring up a window later)
    # (fuera de Wayland, o con algo que no es un permiso, nada se pone)
    for line, platform in [(b'{"open": [], "token": "tok-2"}\n', "xcb"), (b'{"open": [], "token": 5}\n', "wayland")]:
        monkeypatch.setattr(QGuiApplication, "platformName", staticmethod(lambda p=platform: p))
        seen.clear()
        server._read(FakeSocket(line))
        assert seen == [None]


def test_files_that_arrive_while_one_opens_wait_their_turn():
    """A file that arrives while another is still opening (a document converted asks where its PDF goes, in a
    loop of events of its own) is opened after it, not inside it; none is lost."""
    opened, server = [], None

    def open_window(path):
        opened.append(("start", path))
        if path == "/a.docx":  # (while a.docx asks, b.docx and c.docx come)
            server._read(FakeSocket(b'{"open": ["/b.docx", "/c.docx"]}\n'))
        opened.append(("end", path))

    server = instance.Instance(open_window, lambda: None)
    server._read(FakeSocket(b'{"open": ["/a.docx"]}\n'))
    assert opened == [("start", "/a.docx"), ("end", "/a.docx"), ("start", "/b.docx"), ("end", "/b.docx"),
                      ("start", "/c.docx"), ("end", "/c.docx")]


def test_ping_opens_nothing(app, tmp_path):
    assert not instance.running()
    before = len(_WINDOWS)
    assert gui.background(True)
    # (up to three times: on a busy machine, as GitHub's runners of Windows, an answer may take more than the
    # second and a half instance.running waits for it, and that would say nothing about the program)
    answers = []
    for _ in range(3):
        pinger = subprocess.Popen([sys.executable, "-c", "from py_pdftools.gui import instance; "
                                                         "print(instance.running())"],
                                  stdout=subprocess.PIPE, text=True)
        wait(app, lambda: pinger.poll() is not None, seconds=30)
        answers.append(pinger.stdout.read().strip())
        if answers[-1] == "True":
            break
    assert answers[-1] == "True", answers
    for _ in range(20):
        app.processEvents()
    assert len(_WINDOWS) == before  # (asked whether it runs: no window opened)


def test_started_in_the_tray(app, tmp_path, monkeypatch):
    """--background: no window, the program waiting in the background; a second --background ends at once."""
    monkeypatch.setattr(app, "exec", lambda: 0)
    before = len(_WINDOWS)
    assert gui.main(["--background"]) == 0
    assert len(_WINDOWS) == before and gui._INSTANCE.server is not None
    monkeypatch.setattr(handoff, "running", lambda: True)
    calls, real = [], gui.background
    monkeypatch.setattr(gui, "background", lambda on: calls.append(on))
    assert gui.main(["--background"]) == 0 and calls == []  # (not started twice)
    monkeypatch.setattr(gui, "background", real)


def test_a_window_kept_ready(app, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "SPARE_DELAY_MS", 0)
    assert gui.take_spare() is None
    assert gui.background(True)
    gui.prepare_spare()
    spare = gui._SPARE[0]
    assert not spare.isVisible()
    win = gui.open_window(pdf(tmp_path / "a.pdf"))
    assert win is spare and win.isVisible() and win.path.name == "a.pdf"
    wait(app, lambda: gui._SPARE is not None, seconds=5)  # (another one, made after)
    assert gui._SPARE is not None and gui._SPARE[0] is not spare
    # a setting changed since it was made: not used (it would show the settings as they were)
    config.set("reload", False)
    stale = gui._SPARE[0]
    other = gui.open_window(pdf(tmp_path / "b.pdf"))
    assert other is not stale and other.path.name == "b.pdf"
    gui.background(False)
    assert gui._SPARE is None


def test_start_with_the_session(app, tmp_path, monkeypatch):
    from py_pdftools.gui import autostart
    from py_pdftools.gui.prefs import SettingsDialog

    # Every system's place in the test's own folder, never the real one (on Windows, the folder Startup)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("HOME", str(tmp_path))
    if sys.platform == "win32":  # (a key of the test's own, never the user's Run)
        monkeypatch.setattr(autostart, "RUN_KEY", rf"Software\py-pdftools-tests\{uuid.uuid4().hex[:8]}\Run")
        assert not autostart.enabled()
        autostart.enable(True)
        assert autostart._run_value().endswith(" --background")
        autostart.enable(False)
        assert autostart._run_value() is None
    else:
        expected = {"darwin": tmp_path / "Library" / "LaunchAgents" / "io.github.nivaca.py-pdftools.plist"}.get(
            sys.platform, tmp_path / "xdg" / "autostart" / "py-pdftools.desktop")
        assert not autostart.enabled()
        path = autostart.enable(True)
        assert path == expected and "--background" in path.read_text()
        if sys.platform.startswith("linux"):
            text = path.read_text()
            assert "Exec=" in text and text.split("Exec=")[1].split("\n")[0].endswith("--background")
        autostart.enable(False)
        assert not path.exists()
    if sys.platform.startswith("linux"):
        # (en un Flatpak, la sesión lo arranca con flatpak run)
        from py_pdftools.core import programs

        info = tmp_path / ".flatpak-info"
        info.write_text("[Application]\n")
        monkeypatch.setattr(programs, "FLATPAK_INFO", str(info))
        monkeypatch.setenv("FLATPAK_ID", "io.github.nivaca.py-pdftools")
        assert "Exec=flatpak run io.github.nivaca.py-pdftools --background" in autostart.enable(True).read_text()
        autostart.enable(False)
        monkeypatch.setattr(programs, "FLATPAK_INFO", str(tmp_path / "none"))
        monkeypatch.setenv("APPIMAGE", "/opt/My Apps/py-pdftools.AppImage")
        assert 'Exec="/opt/My Apps/py-pdftools.AppImage" --background' in autostart.enable(True).read_text()
        autostart.enable(False)
    win = gui.open_window(pdf(tmp_path / "doc.pdf"))
    dialog = SettingsDialog(win.prefs, win)
    assert not dialog.login.isChecked() and not dialog.background.isChecked()
    dialog.login.setChecked(True)
    assert dialog.background.isChecked()  # (it needs the background: turned on with it)
    dialog.accept()
    assert autostart.enabled() and config.get("background") is True
    dialog = SettingsDialog(win.prefs, win)
    assert dialog.login.isChecked()
    dialog.background.setChecked(False)
    assert not dialog.login.isChecked()
    dialog.accept()
    assert not autostart.enabled()


def test_the_exec_line_of_the_desktop_entry():
    """Exec= as the Desktop Entry Specification wants it: double quotes, ", `, $ and \\ escaped in them, the
    backslashes of the string doubled, % doubled (not a field code)."""
    import shutil
    import subprocess as sp

    from py_pdftools.gui import autostart

    assert autostart.exec_line(["/usr/bin/py-pdftools-gui", "--background"]) == \
        "/usr/bin/py-pdftools-gui --background"
    assert autostart.exec_line(["/opt/a b/x", "--background"]) == '"/opt/a b/x" --background'
    assert autostart.exec_line(["/opt/100%/x"]) == "/opt/100%%/x"
    assert autostart.exec_line(['/o/it\'s "$HOME" `x` \\y']) == \
        '"/o/it\'s \\\\"\\\\$HOME\\\\" \\\\`x\\\\` \\\\\\\\y"'
    # (lo que lee GLib, si este sistema lo tiene: los mismos argumentos)
    python = shutil.which("python3")
    args = ["/opt/My Apps/it's \"$HOME\" `x` \\y 100%", "--background"]
    script = ("import sys, json\n"
              "from gi.repository import GLib\n"
              "d = sys.stdin.read(); k = GLib.KeyFile()\n"
              "k.load_from_data(d, len(d.encode()), GLib.KeyFileFlags.NONE)\n"
              "line = k.get_string('Desktop Entry', 'Exec').replace('%%', '%')\n"
              "print(json.dumps(GLib.shell_parse_argv(line)[1]))\n")
    if python is None or sp.run([python, "-c", "from gi.repository import GLib"], capture_output=True).returncode:
        return
    import json

    out = sp.run([python, "-c", script], input=f"[Desktop Entry]\nExec={autostart.exec_line(args)}\n",
                 capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == args


class FakeRegistry:
    """winreg, for the tests of Windows on any system: the keys of HKEY_CURRENT_USER, in a dictionary."""

    HKEY_CURRENT_USER, KEY_SET_VALUE, REG_SZ = "HKCU", 2, 1

    def __init__(self):
        self.keys: dict[str, dict] = {}

    class Key:
        def __init__(self, values):
            self.values = values

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def CreateKey(self, root, name):
        return self.Key(self.keys.setdefault(name, {}))

    def OpenKey(self, root, name, reserved=0, access=0):
        if name not in self.keys:
            raise FileNotFoundError(name)
        return self.Key(self.keys[name])

    def QueryValueEx(self, key, name):
        if name not in key.values:
            raise FileNotFoundError(name)
        return key.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        key.values[name] = value

    def DeleteValue(self, key, name):
        del key.values[name]


def test_start_with_the_session_on_windows(tmp_path, monkeypatch):
    """On Windows, a value in the key Run of the user's registry (a .cmd in the folder Startup showed a
    console for a moment); the .cmd of an older version is removed."""
    from py_pdftools.gui import autostart

    registry = FakeRegistry()
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(autostart, "_windows", lambda: True)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(autostart, "command", lambda: [r"C:\Program Files\py\py-pdftools-gui.exe"])
    old = autostart.startup_cmd()
    old.parent.mkdir(parents=True)
    old.write_text("@echo off\r\n")
    assert autostart.enabled()  # (the older way counts: the setting shows it on)
    autostart.enable(True)
    assert not old.exists()
    value = registry.keys[autostart.RUN_KEY]["py-pdftools"]
    assert value == '"C:\\Program Files\\py\\py-pdftools-gui.exe" --background'
    assert autostart.enabled()
    autostart.enable(False)
    assert not autostart.enabled() and registry.keys[autostart.RUN_KEY] == {}
    autostart.enable(False)  # (nothing to remove: no error)


def test_the_launch_agent_takes_any_path(monkeypatch):
    import types

    from py_pdftools.gui import autostart

    # (solo el sys de autostart: cambiar el de todos rompe a otros módulos)
    monkeypatch.setattr(autostart, "sys", types.SimpleNamespace(platform="darwin"))
    text = autostart._contents(["/Users/a&b/<py>/py-pdftools-gui", "--background"])
    assert "<string>/Users/a&amp;b/&lt;py&gt;/py-pdftools-gui</string>" in text


def test_what_macos_says_to_the_program(app, tmp_path, monkeypatch):
    """The documents of the Finder come as FileOpen events; a click on the Dock, without a window, asks for
    one (not just after a start with the session)."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QFileOpenEvent

    from py_pdftools.gui import appevents

    opened, shown = [], [False]
    events = appevents.AppEvents(opened.append, lambda: shown[0])
    target = pdf(tmp_path / "finder.pdf")
    assert events.eventFilter(app, QFileOpenEvent(str(target)))
    activate = QEvent(QEvent.Type.ApplicationActivate)
    events.eventFilter(app, activate)
    shown[0] = True
    events.eventFilter(app, activate)  # (a window on the screen: nothing)
    assert opened == [str(target), None]
    quiet = appevents.AppEvents(opened.append, lambda: False, hidden=True)
    quiet.eventFilter(app, activate)
    assert opened == [str(target), None]
    monkeypatch.setattr(appevents, "QUIET_S", 0)
    later = appevents.AppEvents(opened.append, lambda: False, hidden=True)
    later.eventFilter(app, activate)
    assert opened == [str(target), None, None]
    # through the application, the window opens with the document
    filt = appevents.install(app, gui.open_window, gui.any_window_shown)
    try:
        QApplication.sendEvent(app, QFileOpenEvent(str(target)))
        assert any(w.path is not None and w.path.name == "finder.pdf" for w in _WINDOWS)
    finally:
        app.removeEventFilter(filt)


def test_the_tray_icon_of_macos():
    QApplication.instance() or QApplication([])
    icon = instance.tray_icon()
    assert icon.isMask() and not icon.pixmap(18, 18).isNull()
