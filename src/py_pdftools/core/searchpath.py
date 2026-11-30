"""Dónde buscar los programas de fuera (LaTeX, Pandoc, Tesseract, Ghostscript...): abierto desde el menú del
escritorio, el programa recibe el PATH de la sesión, que no tiene lo que añaden los archivos de configuración del
intérprete de órdenes (config.fish, .zshrc, .bashrc), como /opt/texlive/.../bin. Al empezar se añaden las carpetas
habituales de TeX Live y el PATH hallado la vez anterior; luego, en otro hilo, se pregunta a cada intérprete
instalado (fish, zsh, bash) por el suyo, y lo que falte se añade y se guarda para la próxima vez. Solo se añade, al
final: lo que ya estaba manda."""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import config

FILE = "search-path.txt"  # (in the configuration folder: the folders found last time, one on each line)
MARK = "@@PATH@@"
WAIT = 4  # seconds a shell may take to answer
# Las carpetas de siempre de TeX Live y MacTeX, y las de los programas del usuario
KNOWN = ("/opt/texlive/current/bin/*", "/opt/texlive/*/bin/*", "/usr/local/texlive/*/bin/*", "~/texlive/*/bin/*",
         "/Library/TeX/texbin", "/opt/homebrew/bin", "/usr/local/bin", "~/.local/bin", "~/bin")


def _current() -> list[str]:
    return [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]


def add(folders) -> list[str]:
    """FOLDERS that exist and aren't in PATH yet, added at its end; those added."""
    have = _current()
    seen = set(have)
    new = []
    for folder in folders:
        folder = os.path.expanduser(folder.strip())
        if folder and folder not in seen and os.path.isdir(folder):
            seen.add(folder)
            new.append(folder)
    if new:
        os.environ["PATH"] = os.pathsep.join(have + new)
    return new


def known() -> list[str]:
    """The usual folders of TeX Live and of the user's programs that exist here (the newest TeX Live first)."""
    found = []
    for pattern in KNOWN:
        found += sorted(glob.glob(os.path.expanduser(pattern)), reverse=True)
    return found


def _saved_path() -> Path:
    return config.config_dir() / FILE


def saved() -> list[str]:
    try:
        return [line for line in _saved_path().read_text(encoding="utf-8").splitlines() if line.strip()]
    except OSError:
        return []


def _shells() -> list[str]:
    """The shells to ask: the user's own, then fish, zsh and bash if installed (one may be used in a terminal
    without being the login shell)."""
    names = [os.environ.get("SHELL", ""), "fish", "zsh", "bash"]
    out = []
    for name in names:
        path = shutil.which(name) if name and "/" not in name else name
        if path and os.access(path, os.X_OK) and Path(path).resolve() not in {Path(p).resolve() for p in out}:
            out.append(path)
    return out


def ask(shell: str) -> list[str]:
    """The PATH of SHELL as a terminal would have it (its configuration read): its folders, or none."""
    if Path(shell).name == "fish":
        command = [shell, "-l", "-i", "-c", f'printf "\\n{MARK}%s{MARK}\\n" (string join : $PATH)']
    else:
        command = [shell, "-l", "-i", "-c", f'printf "\\n{MARK}%s{MARK}\\n" "$PATH"']
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=WAIT,
                              start_new_session=True)  # (sin terminal: -i no debe apoderarse de ninguna)
    except (OSError, subprocess.SubprocessError):
        return []
    # (lo que el intérprete escriba al empezar, un saludo, queda fuera de las marcas)
    out = done.stdout
    start = out.find(MARK)
    end = out.find(MARK, start + len(MARK)) if start >= 0 else -1
    if start < 0 or end < 0:
        return []
    return [p for p in out[start + len(MARK):end].split(":") if p]


def refresh() -> list[str]:
    """Every shell asked; what they have that PATH hasn't, added and kept for the next start. Those added."""
    found = []
    for shell in _shells():
        found += ask(shell)
    added = add(found)
    keep = [p for p in dict.fromkeys(found + saved()) if os.path.isdir(os.path.expanduser(p))]
    try:
        if keep != saved():
            _saved_path().parent.mkdir(parents=True, exist_ok=True)
            _saved_path().write_text("\n".join(keep) + "\n", encoding="utf-8")
    except OSError:
        pass  # (la próxima vez se pregunta otra vez)
    return added


def widen(background: bool = True) -> list[str]:
    """At the start: the usual folders and those found last time added at once; the shells asked again (in another
    thread with BACKGROUND). Not on Windows, whose programs register their folders. Those added at once."""
    if sys.platform == "win32":
        return []
    added = add(known() + saved())
    if background:
        import threading

        threading.Thread(target=refresh, name="search-path", daemon=True).start()
    else:
        added += refresh()
    return added
