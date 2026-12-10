#!/usr/bin/env python3
"""Hace un Flatpak de py-pdftools, para Linux, en un solo archivo:

    uv run python tools/bundle-flatpak.py [-o FOLDER]

El paquete es build/release/py-pdftools-VERSION-x86_64.flatpak (la versión de
pyproject.toml; --output da otra carpeta). Corre sobre el runtime
org.freedesktop.Platform 26.08, que trae Python 3.14; py-pdftools y lo que
necesita (PyMuPDF, pikepdf, reportlab, PySide6, pyHanko, pypdfium2) se instalan
en /app desde PyPI, en las versiones de uv.lock y comprobados con sus sumas
SHA-256, así que hace falta la red. Se instala con

    flatpak install --user py-pdftools-VERSION-x86_64.flatpak

y Flatpak trae el runtime de Flathub si no está. Se corre con

    flatpak run io.github.nivaca.py-pdftools [file.pdf]              la ventana
    flatpak run io.github.nivaca.py-pdftools impose booklet book.pdf  la línea de comandos

Hacen falta flatpak y flatpak-builder, y el SDK org.freedesktop.Sdk//26.08
(flatpak install --user flathub org.freedesktop.Sdk//26.08). Lo que
flatpak-builder guarda entre una vez y otra va a la caché del usuario
(~/.cache/py-pdftools-build/flatpak), no a build/ (que Dropbox sincroniza) ni a
/tmp (que es memoria).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "build" / "release"
APP_ID = "io.github.nivaca.py-pdftools"
ARCH = "x86_64"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]

# El runtime: el primero de freedesktop con Python 3.14 (25.08 trae 3.13)
RUNTIME = "org.freedesktop.Platform"
SDK = "org.freedesktop.Sdk"
RUNTIME_VERSION = "26.08"
FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"
# (with pyHanko, to sign, and pypdfium2, the engine PDFium, as in the AppImage)
EXTRAS = ("signatures", "pdfium")

# What the box lets the program reach
FINISH_ARGS = [
    "--share=ipc", "--socket=wayland", "--socket=fallback-x11", "--device=dri",
    # (online PDFs, the check for a new version, asking a language model)
    "--share=network",
    # (PDFs anywhere in the home folder and on removable drives, saved beside the original)
    "--filesystem=home", "--filesystem=/media", "--filesystem=/run/media",
    # Imprimir, el icono de la bandeja y los avisos
    "--socket=cups", "--talk-name=org.kde.StatusNotifierWatcher", "--talk-name=org.freedesktop.Notifications",
    # (the passwords kept in the system's keyring, if asked)
    "--talk-name=org.freedesktop.secrets",
]

# Lo mismo que se quita de PySide6 en la AppImage: QML, Quick, el diseñador y sus herramientas
PRUNE = ["Qt/qml", "Qt/libexec", "include", "typesystems", "glue", "scripts", "examples", "doc", "designer",
         "assistant", "linguist", "lrelease", "lupdate", "qmlformat", "qmllint", "qmlls", "qmlcachegen",
         "qmlimportscanner", "qmltyperegistrar", "balsam", "balsamui", "svgtoqml", "qsb", "rcc", "uic",
         "Qt/plugins/designer", "Qt/plugins/qmltooling", "Qt/plugins/qmllint"]
PRUNE_GLOBS = ["*.pyi", "Qt/lib/libQt6Designer*", "Qt/lib/libQt6Qml*", "Qt/lib/libQt6Quick*",
               "Qt/lib/libQt6ShaderTools*", "Qt/lib/libQt6Help*", "QtQml*", "QtQuick*", "QtDesigner*", "QtHelp*",
               "Qt/translations/assistant_*", "Qt/translations/designer_*", "Qt/translations/linguist_*",
               "Qt/translations/qtdeclarative_*", "Qt/translations/qt_help_*"]

# The command of the Flatpak: the window with nothing or a file, the command line with anything else (as the
# AppRun of the AppImage does)
LAUNCHER = r"""#!/bin/sh
#  Starts py-pdftools in its Flatpak (made by tools/bundle-flatpak.py).
export PYTHONNOUSERSITE=1
FIRST="${1:-}"
case "$FIRST" in
    "" | --background) exec python3 -m py_pdftools.gui "$@" ;;
    --firefox-host) shift; exec python3 -m py_pdftools.core.bridge "$@" ;;
    -h | --help | --version | -V | --interface) exec python3 -m py_pdftools "$@" ;;
esac
if [ -e "$FIRST" ] || [ -e "${FIRST%%#*}" ]; then
    exec python3 -m py_pdftools.gui "$@"
fi
exec python3 -m py_pdftools "$@"
"""


def say(text: str):
    print(text, file=sys.stderr, flush=True)


def name() -> str:
    return f"py-pdftools-{VERSION}-{ARCH}.flatpak"


def cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    path = base / "py-pdftools-build" / "flatpak"
    path.mkdir(parents=True, exist_ok=True)
    return path


def check_tools():
    """Stop at once if flatpak, flatpak-builder or the SDK are not there."""
    for tool in ("flatpak", "flatpak-builder", "uv"):
        if not shutil.which(tool):
            raise OSError(f"{tool} is needed to make the Flatpak")
    sdk = f"{SDK}//{RUNTIME_VERSION}"
    found = subprocess.run(["flatpak", "info", sdk], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if found.returncode != 0:
        raise OSError(f"the SDK {sdk} is not installed: flatpak install --user flathub {sdk}")


def wheel(folder: Path) -> Path:
    """The program's wheel, made with uv build."""
    shutil.rmtree(folder, ignore_errors=True)
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(folder)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    found = sorted(folder.glob(f"py_pdftools-{VERSION}-*.whl"))
    if not found:
        raise OSError("uv build made no wheel")
    return found[0]


def locked_requirements(folder: Path) -> Path:
    """The versions of uv.lock for the Flatpak, each with the SHA-256 of its files (requirements.txt for pip)."""
    command = ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-header", "--format",
               "requirements-txt"]
    for extra in EXTRAS:
        command += ["--extra", extra]
    r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise OSError(f"uv export failed:\n{r.stderr.strip()}")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "requirements.txt"
    path.write_text(r.stdout, encoding="utf-8")
    return path


def manifest(whl: Path, launcher: Path, requirements: Path) -> dict:
    """The manifest of flatpak-builder, for the wheel WHL, the command LAUNCHER (the text of LAUNCHER) and the
    locked versions of REQUIREMENTS."""
    site = "/app/lib/python3.14/site-packages"
    prune = [f"rm -rf {site}/PySide6/{rel}" for rel in PRUNE]
    prune += [f"rm -rf {site}/PySide6/{pattern}" for pattern in PRUNE_GLOBS]
    icons = "src/py_pdftools/icons/linux/hicolor"
    return {
        "app-id": APP_ID,
        "runtime": RUNTIME,
        "runtime-version": RUNTIME_VERSION,
        "sdk": SDK,
        "command": "py-pdftools-run",
        # (el lanzador, el archivo .desktop y los iconos toman el nombre del Flatpak)
        "rename-desktop-file": "py-pdftools.desktop",
        "rename-icon": "py-pdftools",
        "finish-args": FINISH_ARGS,
        "modules": [{
            "name": "py-pdftools",
            "buildsystem": "simple",
            # PyPI: a bundle made here, not a build of Flathub (which allows no network)
            # (las ruedas de PyPI van como vienen: sin quitarles los símbolos ni hacer paquetes de depuración)
            "build-options": {"build-args": ["--share=network"], "no-debuginfo": True, "strip": False},
            "sources": [
                {"type": "file", "path": str(whl)},
                {"type": "file", "path": str(requirements), "dest-filename": "requirements.txt"},
                {"type": "file", "path": str(ROOT / "packaging" / "py-pdftools.desktop")},
                {"type": "file", "path": str(ROOT / "packaging" / f"{APP_ID}.metainfo.xml")},
                {"type": "dir", "path": str(ROOT / icons), "dest": "hicolor"},
                {"type": "file", "path": str(launcher), "dest-filename": "py-pdftools-run"},
            ],
            "build-commands": [
                # Las versiones de uv.lock, cada archivo con su suma; luego el programa, sin buscar más
                # (--ignore-installed: what the SDK has in /usr, read-only, stays; /app gets its own copy)
                "pip3 install --prefix=/app --no-cache-dir --no-warn-script-location --disable-pip-version-check "
                "--no-deps --ignore-installed --require-hashes -r requirements.txt",
                f"pip3 install --prefix=/app --no-cache-dir --no-warn-script-location --disable-pip-version-check "
                f"--no-deps '{whl.name}'",
                *prune,
                "install -Dm755 py-pdftools-run /app/bin/py-pdftools-run",
                "install -Dm644 py-pdftools.desktop /app/share/applications/py-pdftools.desktop",
                f"install -Dm644 {APP_ID}.metainfo.xml /app/share/metainfo/{APP_ID}.metainfo.xml",
                # (el archivo .desktop y el icono toman el nombre del Flatpak, y los metadatos los nombran así)
                f"sed -i 's|<launchable type=\"desktop-id\">py-pdftools.desktop<|<launchable type=\"desktop-id\">"
                f"{APP_ID}.desktop<|; s|<icon type=\"stock\">py-pdftools<|<icon type=\"stock\">{APP_ID}<|' "
                f"/app/share/metainfo/{APP_ID}.metainfo.xml",
                "mkdir -p /app/share/icons && cp -r hicolor /app/share/icons/hicolor",
            ],
        }],
    }



def check(builder: list[str], build_dir: Path, manifest_path: Path):
    """Run the program in the box made: its version, and an annotation and page labels written and read."""
    code = ("import io, pymupdf, pikepdf, reportlab, PySide6, py_pdftools.gui.window; "
            "from py_pdftools.annotate import annots; from py_pdftools.pages import labels; "
            "d = pymupdf.open(); d.new_page(); "
            "annots.apply(d, [annots.Annotation('rect', 0, (60, 50, 200, 80), '#ff0000')]); "
            "assert [a.kind for a in annots.read(d)] == ['rect']; "
            "p = pikepdf.open(io.BytesIO(d.tobytes())); labels.write_labels(p, [labels.Range(1, 'r')]); "
            "assert [r.style for r in labels.read_labels(p)] == ['r']; "
            "print(pymupdf.VersionBind, pikepdf.__version__, reportlab.Version, PySide6.__version__)")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    r = subprocess.run(builder + ["--run", str(build_dir), str(manifest_path), "python3", "-s", "-c", code],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise OSError(f"the Flatpak cannot run the program:\n{r.stderr.strip()}")
    say(f"In the Flatpak, PyMuPDF, pikepdf, reportlab, PySide6: {r.stdout.strip()}")
    r = subprocess.run(builder + ["--run", str(build_dir), str(manifest_path), "py-pdftools-run", "--version"],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0 or VERSION not in r.stdout:
        raise OSError(f"the Flatpak failed (--version):\n{(r.stderr or r.stdout).strip()}")
    say("The Flatpak runs: --version.")


def bundle(output: Path) -> Path:
    check_tools()
    work = cache_dir()
    launcher = work / "py-pdftools-run"
    launcher.write_text(LAUNCHER, encoding="utf-8", newline="\n")
    whl = wheel(work / "wheel")
    manifest_path = work / f"{APP_ID}.json"
    requirements = locked_requirements(work / "lock")
    manifest_path.write_text(json.dumps(manifest(whl, launcher, requirements), indent=2) + "\n", encoding="utf-8")
    build_dir, repo = work / "build-dir", work / "repo"
    # (a new repository each time: the bundle has only this version)
    shutil.rmtree(repo, ignore_errors=True)
    builder = ["flatpak-builder", "--user", f"--state-dir={work / 'state'}"]
    say(f"Building the Flatpak {APP_ID} on {RUNTIME}//{RUNTIME_VERSION} ...")
    subprocess.run(builder + ["--force-clean", "--disable-rofiles-fuse", f"--repo={repo}", str(build_dir),
                              str(manifest_path)], check=True)
    # (--run doesn't take --user)
    check(["flatpak-builder", f"--state-dir={work / 'state'}"], build_dir, manifest_path)
    path = output / name()
    tmp_out = path.with_name(path.name + ".tmp")
    subprocess.run(["flatpak", "build-bundle", f"--runtime-repo={FLATHUB}", str(repo), str(tmp_out), APP_ID],
                   check=True)
    os.replace(tmp_out, path)
    # (lo grande se va: la carpeta de construcción y el repositorio; la caché de descargas se queda)
    shutil.rmtree(build_dir, ignore_errors=True)
    shutil.rmtree(repo, ignore_errors=True)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/bundle-flatpak.py",
                                     description=f"Make a Flatpak of py-pdftools in one file: {name()}.")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="the folder to write it in (default: build/release/)")
    args = parser.parse_args(argv)
    if not sys.platform.startswith("linux"):
        sys.exit("bundle-flatpak.py: Flatpaks are made on Linux")
    # Absolute, as in bundle-appimage.py: flatpak-builder runs in other folders
    output = (args.output or DIST).resolve()
    output.mkdir(parents=True, exist_ok=True)
    try:
        path = bundle(output)
    except (OSError, subprocess.CalledProcessError) as e:
        sys.exit(f"bundle-flatpak.py: {e}")
    print(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB).")


if __name__ == "__main__":
    main()
