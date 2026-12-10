"""Running in the background, to open documents faster (the setting 'background'): when the last window is
closed, the program goes on running, with its processes of rendering ready, and a tray icon (where the
desktop has one) to open a window again or quit; and py-pdftools-gui, started again, gives the files it is
asked to open to the program running (through a local socket), which opens them at once, instead of
starting another one.

The tray's Quit ends it, after each window has asked about what is not saved; File > Quit closes the windows
only, unless Settings > General says it ends the program too (the setting 'quit_ends_all').
"""

from __future__ import annotations

import getpass
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..core import config
from ..core.interface import tr

TIMEOUT_MS = 1500  # (to reach the program running: if it doesn't answer by then, another one is started)


# (a Unix socket's path can't be longer than about 108 bytes)
MAX_PATH = 100


def server_name() -> str | None:
    """The local socket of the program running: PY_PDFTOOLS_SOCKET if set (the tests' own); in the user's
    runtime folder where there is one (only the user can reach it); else in a folder of the program's own,
    only the user's (see core/private.py); on Windows a pipe named after a secret of the user's. None if
    there is no safe place: then no program runs in the background, rather than one others could reach."""
    if os.environ.get("PY_PDFTOOLS_SOCKET"):
        return os.environ["PY_PDFTOOLS_SOCKET"]
    if os.name == "nt":
        return _pipe_name()
    from ..core import private

    runtime = os.environ.get("XDG_RUNTIME_DIR")
    # (in a Flatpak each instance has its own runtime folder: only app/ID is shared by all of them)
    from ..core.programs import flatpak

    if runtime and flatpak():
        runtime = str(Path(runtime) / "app" / flatpak())
    # (la carpeta de ejecución vale si es del usuario y nadie más escribe en ella)
    if runtime and private.checked(Path(runtime), tighten=False):
        name = str(Path(runtime) / "py-pdftools.socket")
        if len(name.encode()) <= MAX_PATH:
            return name
    # Else a folder of the program's own: in the cache, or (a shorter path) in the temporary folder
    for place in (lambda: private.cache_base() / "run", private.temp_root):
        folder = place()
        if folder is None:
            continue
        name = str(folder / "py-pdftools.socket")
        if len(name.encode()) <= MAX_PATH and private.make(folder) is not None:
            return name
    return None


def _pipe_name() -> str:
    """The pipe of Windows: named after a secret kept in the user's own folder (LOCALAPPDATA), and the
    session, so that another user can't guess it and make it first; today's name if there is no secret."""
    import hashlib
    import secrets

    from ..core import private

    session = _session_id()
    try:
        folder = private.make(private.cache_base())
        if folder is None:
            raise OSError("no folder")
        secret_file = folder / "instance.key"
        try:
            secret = secret_file.read_text(encoding="ascii").strip()
        except FileNotFoundError:
            secret = secrets.token_hex(16)
            try:
                private.write_new(secret_file, secret.encode("ascii"))
            except FileExistsError:  # (otro arranque lo escribió a la vez: el suyo vale)
                secret = secret_file.read_text(encoding="ascii").strip()
        if len(secret) < 32:
            raise OSError("short secret")
        digest = hashlib.sha256(secret.encode("ascii")).hexdigest()[:32]
        return f"py-pdftools-{digest}-{session}"
    except (OSError, ValueError):
        pass
    # Sin el secreto: el nombre de antes
    try:
        user = getpass.getuser()
    except (OSError, KeyError):
        user = "user"
    return f"py-pdftools-{user}"


def _session_id() -> int:
    """The Windows session of this process (0 if it can't be known)."""
    try:
        import ctypes

        session = ctypes.c_ulong(0)
        if ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session)):
            return int(session.value)
    except (OSError, AttributeError, ImportError):
        pass
    return 0


def _my_uid() -> int | None:
    return os.getuid() if hasattr(os, "getuid") else None


def _peer_uid(socket: QLocalSocket) -> int | None:
    """The user of the program at the other end of SOCKET (Linux: SO_PEERCRED; macOS: LOCAL_PEERCRED); None if
    it can't be known (Windows, or the call fails)."""
    import socket as sockets
    import struct

    fd = int(socket.socketDescriptor())
    if fd < 0 or os.name == "nt":
        return None
    try:
        # (fromfd lo duplica: cerrar la copia no cierra el de Qt)
        peer = sockets.fromfd(fd, sockets.AF_UNIX, sockets.SOCK_STREAM)
    except OSError:
        return None
    try:
        if hasattr(sockets, "SO_PEERCRED"):
            pid, uid, gid = struct.unpack("3i", peer.getsockopt(sockets.SOL_SOCKET, sockets.SO_PEERCRED,
                                                                struct.calcsize("3i")))
            return uid
        if sys.platform == "darwin":
            # xucred: cr_version (u_int), cr_uid (uid_t), ... (SOL_LOCAL = 0, LOCAL_PEERCRED = 1)
            data = peer.getsockopt(0, 1, 76)
            return struct.unpack_from("2I", data)[1]
    except (OSError, struct.error):
        return None
    finally:
        peer.close()
    return None


def _same_user(socket: QLocalSocket) -> bool:
    """Whether the program that answers on SOCKET is the user's own: the paths of the documents are not given
    to another. Where it can't be known, the private folder of the socket is the guard."""
    mine, theirs = _my_uid(), _peer_uid(socket)
    return mine is None or theirs is None or mine == theirs


def _connect() -> QLocalSocket | None:
    """A socket connected to the program running, the user's own; None if there is none."""
    name = server_name()
    if name is None:
        return None
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(TIMEOUT_MS):
        return None
    if not _same_user(socket):  # (otro usuario escucha ahí: nada se le dice)
        socket.abort()
        return None
    return socket


def enabled() -> bool:
    """Whether the setting says to keep running in the background."""
    try:
        return bool(config.get("background"))
    except config.ConfigError:
        return False


def running() -> bool:
    """Whether the program runs in the background already (it answers a ping, and opens nothing)."""
    socket = _connect()
    if socket is None:
        return False
    socket.write(json.dumps({"ping": True}).encode() + b"\n")
    ok = socket.waitForBytesWritten(TIMEOUT_MS) and socket.waitForReadyRead(TIMEOUT_MS) and \
        socket.readAll().data().strip() == b"ok"
    socket.disconnectFromServer()
    return ok


def send(files: list[str]) -> bool:
    """Give FILES (paths; none: just a window) to the program running in the background, if there is one.
    Whether it took them."""
    socket = _connect()
    if socket is None:
        return False
    from .navigation import split_place

    def absolute(arg: str) -> str:  # (the file made absolute, its place kept: book.pdf#page=3)
        path, place = split_place(arg)
        rest = arg[len(path):] if place else ""
        return str(Path(path).resolve()) + rest

    from ..core.fetch import is_url

    # (una dirección de la web va tal cual: el programa que corre la baja)
    message = json.dumps({"open": [f if is_url(f) else absolute(f) for f in files]}).encode() + b"\n"
    socket.write(message)
    if not socket.waitForBytesWritten(TIMEOUT_MS):
        return False
    # (the answer says it was read: else a program that is ending could lose the files)
    ok = socket.waitForReadyRead(TIMEOUT_MS) and socket.readAll().data().strip() == b"ok"
    socket.disconnectFromServer()
    return ok


def tray_icon():
    """The icon of the menu bar of macOS: in black, a template that the system colours for the bar (light or
    dark), as the others there; the icon in colour looked out of place."""
    from PySide6.QtGui import QIcon

    icon = QIcon(str(Path(__file__).resolve().parent.parent / "icons" / "macos" / "tray.svg"))
    icon.setIsMask(True)
    return icon


class Instance(QObject):
    """The program running in the background: its server (see send) and its tray icon. OPEN(path or None)
    opens a window (with the document at path)."""

    def __init__(self, open_window, quit_all, parent=None):
        super().__init__(parent)
        self.open_window, self.quit_all = open_window, quit_all
        self.server: QLocalServer | None = None
        self.tray = None

    def start(self) -> bool:
        """Listen for the files of other starts, and show the tray icon. Whether the server could start."""
        from PySide6.QtWidgets import QApplication

        if self.server is None:
            name = server_name()
            if name is None:  # (no safe place for the socket)
                return False
            # (a socket left by a program that stopped is removed first; one that runs answers send, and then
            # this one is never started)
            QLocalServer.removeServer(name)
            self.server = QLocalServer(self)
            self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
            self.server.newConnection.connect(self._connection)
            if not self.server.listen(name):
                self.server = None
                return False
        QApplication.instance().setQuitOnLastWindowClosed(False)
        self._show_tray()
        return True

    def stop(self):
        """Back to a program that ends with its last window."""
        from PySide6.QtWidgets import QApplication

        if self.server is not None:
            self.server.close()
            self.server = None
        if self.tray is not None:
            self.tray.hide()
            self.tray = None
        QApplication.instance().setQuitOnLastWindowClosed(True)

    def _connection(self):
        while self.server is not None and self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            # The other start writes its line as soon as it is connected: it is waited for here (a moment, at
            # most TIMEOUT_MS), rather than left to a signal that may come before it is connected.
            while not socket.canReadLine() and socket.waitForReadyRead(TIMEOUT_MS):
                pass
            self._read(socket)

    def _read(self, socket: QLocalSocket):
        if not socket.canReadLine():
            return
        try:
            message = json.loads(socket.readLine().data().decode())
            files = message.get("open", [])
        except (ValueError, AttributeError, RecursionError):
            message, files = {}, []
        # Un solo nombre es un archivo, no una lista de letras; y solo cuentan los nombres
        if isinstance(files, str):
            files = [files]
        if not isinstance(files, list):
            files = []
        files = [f for f in files if isinstance(f, str) or f is None]
        socket.write(b"ok\n")
        # (written before hanging up: else the answer may be lost, and the other start opens a window too)
        socket.waitForBytesWritten(TIMEOUT_MS)
        socket.disconnectFromServer()
        if isinstance(message, dict) and message.get("ping"):  # (only whether it runs: see running)
            return
        for path in files or [None]:
            self.open_window(path or None)

    def _show_tray(self):
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        from . import app_icon

        if self.tray is not None or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(tray_icon() if sys.platform == "darwin" else app_icon(), self)
        self.tray.setToolTip(tr("py-pdftools (in the background)"))
        menu = QMenu()
        menu.addAction(tr("New window"), lambda: self.open_window(None))
        menu.addSeparator()
        menu.addAction(tr("Quit py-pdftools"), self.quit_all)
        self.tray.setContextMenu(menu)
        self._menu = menu  # (kept: the tray doesn't own it)
        self.tray.activated.connect(lambda reason: self.open_window(None)
                                    if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
