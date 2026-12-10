"""Archivos que el escritorio ejecutaría en lugar de abrir: un programa, un guion, un acceso directo, un
instalador. Un PDF puede traer uno adjunto (o enlazar uno con una dirección file:), y abrirlo con el programa
del escritorio lo pondría en marcha (en Windows, factura.exe corre con un doble clic); el programa no los abre,
solo deja guardarlos, para que el usuario decida. La lista sigue la de Calibre (safe_open_url), ampliada."""

from __future__ import annotations

import os
import stat
from pathlib import Path, PurePath

# Extensions of files that run, or install, when they are opened: Windows, macOS, Linux and the interpreters.
RUNNABLE = frozenset("""
    exe com cmd bat pif scr cpl msc msi msp msix appx appxbundle application gadget hta jar jnlp lnk url scf
    reg inf vb vbs vbe js jse ws wsf wsh wsc ps1 ps1xml ps2 psc1 psd1 psm1 psh vba vbx
    app command tool action workflow pkg mpkg dmg
    sh bash zsh csh ksh fish run bin desktop appimage deb rpm flatpak flatpakref snap
    py pyw pyc pyz rb pl php lua tcl
    chm library-ms search-ms searchconnector-ms settingcontent-ms appref-ms xll xlam iso img vhd vhdx
    docm dotm xlsm xltm pptm potm ppam sldm website
""".split())


def could_run(name: str) -> bool:
    """Whether the file NAME would be run (or installed) by the desktop, if opened: by its extension, whatever
    its case, with the dots and spaces at its end that Windows drops ('bill.exe.' is bill.exe)."""
    clean = PurePath(name.strip().rstrip(". ")).name.lower()
    suffix = PurePath(clean).suffix.lstrip(".")
    return suffix in RUNNABLE


def runs_by_mode(path: str) -> bool:
    """Whether PATH, a local file without an extension, is marked executable (a program, or a script
    with its #! line): the desktop would run it too."""
    # En Windows no hay bit de ejecución: ahí manda solo la extensión (could_run).
    if os.name == "nt" or PurePath(path).suffix:
        return False
    try:
        # stat follows a link: what counts is the file it leads to.
        mode = Path(path).stat().st_mode
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(mode) and bool(mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
