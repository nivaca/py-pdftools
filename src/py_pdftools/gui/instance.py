"""Running in the background, to open documents faster (the setting 'background'): when the last window is
closed, the program goes on running, with its processes of rendering ready, and a tray icon (where the
desktop has one) to open a window again or quit; and py-pdftools-gui, started again, gives the files it is
asked to open to the program running (through a local socket), which opens them at once, instead of
starting another one.

The tray's Quit ends it, after each window has asked about what is not saved; File > Quit closes the windows
only, unless Settings > General says it ends the program too (the setting 'quit_ends_all').
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..core.interface import tr
# Lo que usa el arranque que da sus archivos al programa que corre: en handoff.py, sin Qt (aquí, para quien lo
# buscaba en este módulo)
from .handoff import (ACTIVATION, MAX_PATH, TIMEOUT_MS, enabled, running, send,  # noqa: F401
                      server_name)

TOKEN_MS = 3000  # (how long a start's permission to come to the front waits to be used)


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
        # Lo que llega se abre de uno en uno: un documento que se convierte espera en su diálogo (un bucle de
        # eventos propio), y el siguiente archivo, que llega mientras tanto, no debe abrirse dentro de él.
        self._waiting: list[str | None] = []
        self._opening = False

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
        token = message.get("token") if isinstance(message, dict) else None
        if isinstance(token, str) and token:
            self.hold_token(token)
        self.take(files or [None])

    def hold_token(self, token: str):
        """The other start's permission to come to the front (Wayland's xdg-activation, from whoever started it):
        put where Qt's plugin of Wayland reads it when a window is brought up (and then forgets it); one not
        used in TOKEN_MS is taken away, so that it never brings up a window later, for something else."""
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QGuiApplication

        # (only Wayland's: X11 and the other systems have nothing to do with it)
        if QGuiApplication.platformName() != "wayland" or len(token) > 512:
            return
        os.environ[ACTIVATION] = token
        QTimer.singleShot(TOKEN_MS, self, lambda: self._drop_token(token))

    @staticmethod
    def _drop_token(token: str):
        if os.environ.get(ACTIVATION) == token:  # (not used: a newer one stays)
            del os.environ[ACTIVATION]

    def take(self, files: list):
        """FILES (paths, or None for just a window) opened in order, each after the one before has finished:
        those that arrive while one opens (several Word documents chosen at once, each asking where its PDF
        goes) wait their turn instead of being lost in the middle of it."""
        self._waiting.extend(files)
        if self._opening:  # (the loop below, further up, takes them)
            return
        self._opening = True
        try:
            while self._waiting:
                self.open_window(self._waiting.pop(0) or None)
        finally:
            self._opening = False

    def _show_tray(self):
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        from . import app_icon

        if self.tray is not None or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(tray_icon() if sys.platform == "darwin" else app_icon(), self)
        self.tray.setToolTip(tr("py-pdftools (in the background)"))
        menu = QMenu()
        # (rehecho cada vez que se abre: los documentos recientes y los ajustes, como son en ese momento)
        menu.aboutToShow.connect(self._fill_menu)
        self._fill_menu(menu)
        self.tray.setContextMenu(menu)
        self._menu = menu  # (kept: the tray doesn't own it)
        self.tray.activated.connect(lambda reason: self.open_window(None)
                                    if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _fill_menu(self, menu=None):
        """The tray's menu: a new window, Open, the recent documents (as many as Settings > General says),
        Settings, the manual, What's new, About, and Quit."""
        menu = menu if menu is not None else self._menu
        menu.clear()
        menu.addAction(tr("New window"), lambda: self.open_window(None))
        menu.addAction(tr("Open…"), self._open)
        # Los recientes en un submenú, gris si no hay ninguno (fuera, con el ajuste en "ninguno")
        if recent_count():
            # (two non-breaking spaces after the name: the tray of Plasma put the arrow right against it)
            sub = menu.addMenu(tr("Recent documents") + "\u00a0\u00a0")
            for path in recent_documents():
                # (el nombre, con su carpeta en la ayuda emergente; un & del nombre no es una tecla de acceso)
                act = sub.addAction(path.name.replace("&", "&&"), lambda p=path: self._open_recent(p))
                act.setToolTip(str(path))
            sub.setToolTipsVisible(True)
            sub.setEnabled(not sub.isEmpty())
        menu.addSeparator()
        menu.addAction(tr("Settings…"), lambda: self._front().settings_dialog())
        from .window import MainWindow

        manual = MainWindow.manual_path()
        act = menu.addAction(tr("User manual"), lambda: self.open_window(str(manual)))
        act.setEnabled(manual is not None)  # (not installed with this copy)
        menu.addAction(tr("What's new…"), self._whats_new)
        menu.addAction(tr("About py-pdftools"), self._about)
        menu.addSeparator()
        menu.addAction(tr("Quit py-pdftools"), self.quit_all)

    @staticmethod
    def _shown():
        """The window in front, among those shown (a window of tabs: the one of its tab in view); None if none is."""
        from .window import _WINDOWS

        for w in reversed(_WINDOWS):  # (the last one opened first)
            if w.is_open() and w.window().isVisible() and (w.host is None or w.isVisible()):
                return w
        return None

    def _front(self):
        """A window to show a dialog over: the one in front, brought up, or a new one."""
        win = self._shown()
        if win is None:
            return self.open_window(None)
        win.window().raise_()
        win.window().activateWindow()
        return win

    def _open(self):
        """Open…: the dialog of a window (a new one, if none is shown: the documents chosen go there)."""
        self._front().open_dialog()

    def _open_recent(self, path: Path):
        from . import showing

        # Un documento ya abierto solo se trae al frente; uno que ya no está, se dice en una ventana
        if showing(path) is None:
            self.open_window(str(path))

    def _whats_new(self):
        from .whatsnew import WhatsNew

        win = self._shown()
        WhatsNew(win).exec()

    def _about(self):
        from .window import about_box

        about_box(self._shown())


def recent_count() -> int:
    """How many recent documents the tray's menu shows (the setting tray_recent: 5 at first, 0 none)."""
    from ..core import config

    try:
        return max(0, min(int(config.get("tray_recent")), 30))
    except (TypeError, ValueError, config.ConfigError):
        return 5


def recent_documents() -> list[Path]:
    """The recent documents of the tray's menu: the first of File > Open recent, as many as the setting
    tray_recent says (5 at first; 0, none), those that still exist."""
    from .state import State

    count = recent_count()
    if not count:
        return []
    try:
        names = json.loads(State("window").value("recent", "[]"))
    except (TypeError, ValueError):
        names = []
    paths = [Path(n) for n in names if isinstance(n, str)] if isinstance(names, list) else []
    return [p for p in paths if p.is_file()][:count]
