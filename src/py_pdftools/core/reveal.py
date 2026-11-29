"""Abrir la carpeta que contiene un archivo, con el archivo señalado si el sistema lo permite (como «Abrir la
carpeta contenedora» de Evince): en Linux, por el servicio de los gestores de archivos de freedesktop
(org.freedesktop.FileManager1.ShowItems, que Dolphin, Nautilus y otros atienden), y si no, la carpeta sin más; en
Windows, el Explorador con /select; en macOS, open -R."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def command(path: Path) -> list[str] | None:
    """The command that shows PATH selected in its folder; None: only the folder can be opened (see reveal)."""
    path = path.resolve()
    if sys.platform == "win32":
        return ["explorer", f"/select,{path}"]
    if sys.platform == "darwin":
        return ["open", "-R", str(path)]
    import shutil

    if shutil.which("gdbus") and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return ["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1",
                "--object-path", "/org/freedesktop/FileManager1",
                "--method", "org.freedesktop.FileManager1.ShowItems", f"['{path.as_uri()}']", ""]
    return None


def reveal(path: Path, open_folder) -> bool:
    """PATH shown in its folder; OPEN_FOLDER(folder) opens the folder itself when nothing better works (the
    desktop's own way: QDesktopServices). Whether it was asked for."""
    found = command(path)
    if found is not None:
        try:
            done = subprocess.run(found, capture_output=True, timeout=10)
            # (Explorer answers 1 even when it worked)
            if done.returncode == 0 or sys.platform == "win32":
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
    return bool(open_folder(path.resolve().parent))
