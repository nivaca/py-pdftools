"""La otra mitad del segundo plano (véase instance.py): el arranque que encuentra el programa ya corriendo le da
sus archivos y termina. Pasa antes de cargar Qt y la ventana, así que este módulo no importa nada pesado: en
Linux y macOS habla con el programa por un socket de Unix de la biblioteca estándar (el mismo que escucha el
QLocalServer de instance.py); solo en Windows, donde es una tubería con nombre, usa QLocalSocket. Antes,
pasar un documento costaba unos 130 ms, casi todos de importar Qt y PyMuPDF; ahora, unos 25."""

from __future__ import annotations

import getpass
import json
import os
import sys
from pathlib import Path

from ..core import config

TIMEOUT_MS = 1500  # (to reach the program running: if it doesn't answer by then, another one is started)
# La variable del permiso de activación de Wayland (xdg-activation): el lanzador la pone, Qt la lee al
# traer una ventana al frente
ACTIVATION = "XDG_ACTIVATION_TOKEN"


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


def enabled() -> bool:
    """Whether the setting says to keep running in the background."""
    try:
        return bool(config.get("background"))
    except config.ConfigError:
        return False


def socket_path(name: str) -> str:
    """The file of the socket NAME, as QLocalServer makes it on Unix: NAME itself if it is a path, else in Qt's
    temporary folder ($TMPDIR, or /tmp)."""
    if os.path.isabs(name):
        return name
    return os.path.join((os.environ.get("TMPDIR") or "/tmp").rstrip("/") or "/", name)


def _peer_uid(conn) -> int | None:
    """The user of the program at the other end of CONN (a socket of the standard library; Linux: SO_PEERCRED;
    macOS: LOCAL_PEERCRED); None if it can't be known (Windows, or the call fails)."""
    import socket as sockets
    import struct

    if os.name == "nt" or not isinstance(conn, sockets.socket):
        return None
    try:
        if hasattr(sockets, "SO_PEERCRED"):
            pid, uid, gid = struct.unpack("3i", conn.getsockopt(sockets.SOL_SOCKET, sockets.SO_PEERCRED,
                                                                struct.calcsize("3i")))
            return uid
        if sys.platform == "darwin":
            # xucred: cr_version (u_int), cr_uid (uid_t), ... (SOL_LOCAL = 0, LOCAL_PEERCRED = 1)
            data = conn.getsockopt(0, 1, 76)
            return struct.unpack_from("2I", data)[1]
    except (OSError, struct.error):
        return None
    return None


def _same_user(conn) -> bool:
    """Whether the program that answers on CONN is the user's own: the paths of the documents are not given
    to another. Where it can't be known, the private folder of the socket is the guard."""
    mine, theirs = _my_uid(), _peer_uid(conn)
    return mine is None or theirs is None or mine == theirs


def _connect():
    """A connection to the program running, the user's own (a socket of the standard library; on Windows a
    QLocalSocket); None if there is none."""
    name = server_name()
    if name is None:
        return None
    if os.name == "nt":
        from PySide6.QtNetwork import QLocalSocket

        conn = QLocalSocket()
        conn.connectToServer(name)
        return conn if conn.waitForConnected(TIMEOUT_MS) else None
    import socket as sockets

    conn = sockets.socket(sockets.AF_UNIX, sockets.SOCK_STREAM)
    conn.settimeout(TIMEOUT_MS / 1000)
    try:
        conn.connect(socket_path(name))
    except OSError:  # (no socket there, or nobody listening: no program running)
        conn.close()
        return None
    if not _same_user(conn):  # (otro usuario escucha ahí: nada se le dice)
        conn.close()
        return None
    return conn


def _ask(message: dict) -> bool:
    """Say MESSAGE (a line of JSON) to the program running; whether it answered that it read it."""
    conn = _connect()
    if conn is None:
        return False
    line = json.dumps(message).encode() + b"\n"
    if os.name == "nt":
        conn.write(line)
        ok = conn.waitForBytesWritten(TIMEOUT_MS) and conn.waitForReadyRead(TIMEOUT_MS) and \
            conn.readAll().data().strip() == b"ok"
        conn.disconnectFromServer()
        return ok
    # (la respuesta dice que lo leyó: si no, un programa que está terminando podría perder los archivos)
    answer = b""
    try:
        conn.sendall(line)
        while not answer.endswith(b"\n"):
            part = conn.recv(64)
            if not part:
                break
            answer += part
    except OSError:  # (no answer in TIMEOUT_MS, or it hung up)
        return False
    finally:
        conn.close()
    return answer.strip() == b"ok"


def running() -> bool:
    """Whether the program runs in the background already (it answers a ping, and opens nothing)."""
    return _ask({"ping": True})


def send(files: list[str]) -> bool:
    """Give FILES (paths; none: just a window) to the program running in the background, if there is one.
    Whether it took them."""
    from ..core.places import is_url, split_place

    def absolute(arg: str) -> str:  # (the file made absolute, its place kept: book.pdf#page=3)
        path, place = split_place(arg)
        rest = arg[len(path):] if place else ""
        return str(Path(path).resolve()) + rest

    # (una dirección de la web va tal cual: el programa que corre la baja)
    message = {"open": [f if is_url(f) else absolute(f) for f in files]}
    # El permiso de Wayland para pasar al frente, que el escritorio dio a este arranque (Dolphin, el menú): sin
    # él, KWin dejaba la ventana del programa que corre detrás de las otras, y el icono del arranque seguía
    # saltando hasta su plazo
    token = os.environ.get(ACTIVATION)
    if token:
        message["token"] = token
    return _ask(message)
