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
import sys
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ..core.interface import tr
# Lo que usa el arranque que da sus archivos al programa que corre: en handoff.py, sin Qt (aquí, para quien lo
# buscaba en este módulo)
from .handoff import MAX_PATH, TIMEOUT_MS, enabled, running, send, server_name  # noqa: F401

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
