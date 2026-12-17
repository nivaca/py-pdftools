#!/usr/bin/env python3
"""Hace una AppImage de py-pdftools, para Linux:

    uv run python tools/bundle-appimage.py [-o FOLDER] [--python APPIMAGE] [--appimagetool APPIMAGE]

La AppImage es build/release/py-pdftools-VERSION-x86_64.AppImage (la versión de
pyproject.toml; --output da otra carpeta). Lleva un Python propio (un Python
reubicable del proyecto python-appimage, https://github.com/niess/python-appimage)
con py-pdftools y todo lo que necesita instalado en él (PyMuPDF, pikepdf,
reportlab, PySide6), de modo que corre en cualquier Linux reciente (glibc 2.34 o
posterior: Ubuntu 22.04, Debian 12, Fedora 35 y posteriores) sin instalar nada.

    py-pdftools.AppImage [file.pdf]                 la ventana
    py-pdftools.AppImage impose booklet book.pdf    una orden de la línea de comandos

Lo que necesita se descarga la primera vez y se guarda en la carpeta de caché del
usuario (~/.cache/py-pdftools-build): el Python, appimagetool
(https://github.com/AppImage/appimagetool) y el runtime que este pone al principio
de la AppImage (https://github.com/AppImage/type2-runtime), tres archivos fijos cuya
suma SHA-256 se comprueba cada vez que se usan. La rueda del programa la hace "uv build", y
sus dependencias son las versiones de uv.lock, bajadas de PyPI y comprobadas con
sus sumas (por eso hace falta la red).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "build" / "release"  # (not dist/, which keeps only the RPM)
APP_ID = "py-pdftools"
ARCH = "x86_64"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]

# The Python put in the AppImage: one file of python-appimage, for manylinux_2_28
# (PySide6 needs glibc 2.34 anyway), with its SHA-256. Its release, python3.14, is
# made again with each new Python, and the file may change or go: the sum makes
# any change stop the build. To move to another, change both lines together.
PYTHON_RELEASE = "https://github.com/niess/python-appimage/releases/tag/python3.14"
PYTHON_APPIMAGE = f"python3.14.9-cp314-cp314-manylinux_2_28_{ARCH}.AppImage"
PYTHON_SHA256 = "7ef9bb242394de8f4d5ad23cd2d2f1d44e9f894887ce095d11bc392cfa4b8c8f"
PYTHON_URL = f"https://github.com/niess/python-appimage/releases/download/python3.14/{PYTHON_APPIMAGE}"
# appimagetool: una versión numerada (no "continuous", que cambia), con su SHA-256
APPIMAGETOOL_VERSION = "1.9.1"
APPIMAGETOOL_SHA256 = "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
APPIMAGETOOL = (f"https://github.com/AppImage/appimagetool/releases/download/{APPIMAGETOOL_VERSION}/"
                f"appimagetool-{ARCH}.AppImage")
# El runtime de la AppImage: appimagetool bajaría el de "continuous", sin comprobarlo; este, fechado y con su suma
RUNTIME_VERSION = "20251108"
RUNTIME_SHA256 = "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d"
RUNTIME = f"https://github.com/AppImage/type2-runtime/releases/download/{RUNTIME_VERSION}/runtime-{ARCH}"
# The extras installed with the program: pyHanko, to sign; pypdfium2, the engine
# PDFium; pyenchant, the spelling
EXTRAS = ("signatures", "pdfium", "spelling")

# Parts of PySide6/Qt the program doesn't use (QML/Quick, the designer and
# other tools, headers, type stubs), left out to make the AppImage smaller.
PRUNE = [
    "PySide6/Qt/qml", "PySide6/Qt/libexec", "PySide6/include", "PySide6/typesystems", "PySide6/glue",
    "PySide6/scripts", "PySide6/examples", "PySide6/doc",
    "PySide6/designer", "PySide6/assistant", "PySide6/linguist", "PySide6/lrelease", "PySide6/lupdate",
    "PySide6/qmlformat", "PySide6/qmllint", "PySide6/qmlls", "PySide6/qmlcachegen", "PySide6/qmlimportscanner",
    "PySide6/qmltyperegistrar", "PySide6/balsam", "PySide6/balsamui", "PySide6/svgtoqml", "PySide6/qsb",
    "PySide6/rcc", "PySide6/uic", "PySide6/Qt/plugins/designer", "PySide6/Qt/plugins/qmltooling",
    "PySide6/Qt/plugins/qmllint",
]
PRUNE_GLOBS = ["PySide6/*.pyi", "PySide6/Qt/lib/libQt6Designer*", "PySide6/Qt/lib/libQt6Qml*",
               "PySide6/Qt/lib/libQt6Quick*", "PySide6/Qt/lib/libQt6ShaderTools*", "PySide6/Qt/lib/libQt6Help*",
               "PySide6/QtQml*", "PySide6/QtQuick*", "PySide6/QtDesigner*", "PySide6/QtHelp*",
               "PySide6/Qt/translations/assistant_*", "PySide6/Qt/translations/designer_*",
               "PySide6/Qt/translations/linguist_*", "PySide6/Qt/translations/qtdeclarative_*",
               "PySide6/Qt/translations/qt_help_*"]

# Las bibliotecas de X11 que Qt pide desde la 6.5 y que muchos sistemas no traen (un Ubuntu 22.04 recién
# instalado no tiene libxcb-cursor, y la ventana no se abría): de Debian 10, para glibc 2.28 o posterior, cada
# paquete con su suma SHA-256. libxcb-util.so.1 no está en Debian 10 y viene de Debian 11 (solo pide símbolos
# viejos de glibc). Las carga packaging/appimage/x11_libs.py, solo si el sistema no las tiene.
DEBIAN = "https://archive.debian.org/debian/"
X11_DEBS = (
    ("pool/main/x/xcb-util/libxcb-util0_0.3.8-3+b2_amd64.deb",
     "175287e26cf38c72c8bbdb3fb1ce8bbea6bd8d5663b6c1cd24795df09da68f5d"),
    ("pool/main/x/xcb-util/libxcb-util1_0.4.0-1+b1_amd64.deb",
     "4c48af51fb2ac1be0490067e7450aeda27bf6c6c395165de02199eee4835336f"),
    ("pool/main/x/xcb-util-renderutil/libxcb-render-util0_0.3.9-1+b1_amd64.deb",
     "be4b38a63e65c84e2f1322f044d05a9baa677e0f3dc68b742a0a109a3ff40ae9"),
    ("pool/main/x/xcb-util-image/libxcb-image0_0.4.0-1+b2_amd64.deb",
     "ba84ffa64521f1cb49d672f8fb6d8761097239500b17cd7ce591c952f0529ec3"),
    ("pool/main/x/xcb-util-cursor/libxcb-cursor0_0.1.1-4_amd64.deb",
     "bab731cd0143303f77461dd0a03ad20807bd3d767d5d6af6a11ff99c3b7aeac3"),
    ("pool/main/x/xcb-util-wm/libxcb-icccm4_0.4.1-1.1_amd64.deb",
     "f323194cb04cd4e5ae064fafec39db6dcf8a431cbd65a0bc53fa6c359862d8ff"),
    ("pool/main/x/xcb-util-keysyms/libxcb-keysyms1_0.4.0-1+b2_amd64.deb",
     "aed1436db9a3e63b10d00c4ed16248b5c82b5dd2963a83a761f406af65eb4b49"),
    ("pool/main/libx/libxcb/libxcb-xkb1_1.13.1-2_amd64.deb",
     "9e5d709c0644ec44b4d73a7fcb48f87e3d0885fc1adaeb419dc6cc2394934754"),
    # (libxkbcommon with its x11 library: the two go together, of the same version)
    ("pool/main/libx/libxkbcommon/libxkbcommon0_0.8.2-1_amd64.deb",
     "a93729f1d325598ad9c6a7ffe00c464fbe276181a3a124855041c1e303175f0c"),
    ("pool/main/libx/libxkbcommon/libxkbcommon-x11-0_0.8.2-1_amd64.deb",
     "ba870cd0d5960ca62afa72e41b43ef24aec0f48f33f3f48e64dda6109e150f61"),
)
# Their folder in the AppDir (AppRun gives it in $PY_PDFTOOLS_X11_LIBS), and the code that loads them when
# Python starts, put at the end of its sitecustomize.py
X11_FOLDER = "opt/x11-libs"
X11_HOOK = ROOT / "packaging" / "appimage" / "x11_libs.py"

DESKTOP = (ROOT / "packaging" / f"{APP_ID}.desktop").read_text(encoding="utf-8")

# %(python)s: the interpreter, relative to the AppDir
APPRUN = r"""#!/bin/bash
#  Starts py-pdftools in the AppImage (made by tools/bundle-appimage.py).
ROOT="$(dirname "$(readlink -f -- "$0")")"
export APPDIR="${APPDIR:-$ROOT}"
PYTHON="$APPDIR/%(python)s"
#  (the AppImage cannot be written to)
export PYTHONDONTWRITEBYTECODE=1
#  Only what is inside the AppImage: not the user's site-packages, nor
#  another Python's settings
export PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP VIRTUAL_ENV
#  The X11 libraries Qt needs, for systems without them (loaded by the sitecustomize.py of the Python)
[ -d "$APPDIR/%(x11)s" ] && export PY_PDFTOOLS_X11_LIBS="$APPDIR/%(x11)s"
#  The window with nothing, a file (py-pdftools.AppImage book.pdf, book.pdf#page=3) or --background;
#  anything else is the command line (py-pdftools.AppImage impose booklet book.pdf, combine ...), so
#  that its new commands need no change here
FIRST="${1:-}"
case "$FIRST" in
    "" | --background) exec "$PYTHON" -m py_pdftools.gui "$@" ;;
    #  (Firefox's extension, through the launcher that 'firefox-bridge install' writes: see core/bridge.py)
    --firefox-host) shift; exec "$PYTHON" -m py_pdftools.core.bridge "$@" ;;
    -h | --help | --version | -V | --interface) exec "$PYTHON" -m py_pdftools "$@" ;;
esac
if [ -e "$FIRST" ] || [ -e "${FIRST%%#*}" ]; then
    exec "$PYTHON" -m py_pdftools.gui "$@"
fi
exec "$PYTHON" -m py_pdftools "$@"
"""


def say(text: str):
    print(text, file=sys.stderr, flush=True)


def name() -> str:
    return f"{APP_ID}-{VERSION}-{ARCH}.AppImage"


def cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    path = base / "py-pdftools-build"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, path: Path, expected: str, update: str) -> Path:
    """URL in PATH, checked by its SHA-256 (EXPECTED) each time; UPDATE says how to change the pin."""
    # Lo guardado en la caché se comprueba también: si no es lo esperado, se borra y se baja de nuevo
    if path.is_file() and sha256(path) != expected:
        say(f"{path.name} in the cache is not the file expected: downloading it again.")
        path.unlink()
    if not path.is_file():
        say(f"Downloading {url} ...")
        tmp = path.with_name(path.name + ".tmp")
        try:
            with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise OSError(f"{url}: {getattr(e, 'reason', e)}; if the file is no longer there, {update}") from None
        found = sha256(tmp)
        if found != expected:
            tmp.unlink()
            raise OSError(f"{path.name}: its SHA-256 is {found}, not {expected}: it was deleted. If it was made "
                          f"again upstream, {update}")
        os.replace(tmp, path)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def deb_files(deb: bytes) -> dict[str, bytes]:
    """{path: contents} of the files and links (as b"link:TARGET") of the data of the Debian package DEB."""
    if not deb.startswith(b"!<arch>\n"):
        raise OSError("not a Debian package")
    at, data = 8, None
    # Un archivo ar: cabeceras de 60 bytes, cada miembro de largo par
    while at + 60 <= len(deb):
        member = deb[at:at + 16].decode("ascii").strip().rstrip("/")
        size = int(deb[at + 48:at + 58].decode("ascii").strip())
        if member.startswith("data.tar"):
            data = deb[at + 60:at + 60 + size]
        at += 60 + size + (size % 2)
    if data is None:
        raise OSError("not a Debian package")
    out = {}
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t.getmembers():
            path = m.name.lstrip("./")
            if m.issym():
                out[path] = b"link:" + m.linkname.encode()
            elif m.isfile():
                out[path] = t.extractfile(m).read()
    return out


def x11_libs(folder: Path):
    """The libraries of X11_DEBS in FOLDER, each under its soname (libxcb-cursor.so.0), and the copyright notice
    of each package in FOLDER/copyright/; downloaded once and checked every time."""
    folder.mkdir(parents=True, exist_ok=True)
    for rel, expected in X11_DEBS:
        package = rel.rsplit("/", 1)[1]
        deb = download(DEBIAN + rel, cache_dir() / package, expected,
                       "find the package again in https://archive.debian.org/debian/ and put its path and "
                       "SHA-256 in X11_DEBS (tools/bundle-appimage.py)")
        files = deb_files(deb.read_bytes())
        # Su aviso de copyright y licencia, que debe ir con las copias
        short = package.split("_")[0]
        notice = files.get(f"usr/share/doc/{short}/copyright")
        if notice is not None and not notice.startswith(b"link:"):
            (folder / "copyright").mkdir(exist_ok=True)
            (folder / "copyright" / short).write_bytes(notice)
        for member, contents in files.items():
            # El soname es un enlace (libxcb-cursor.so.0 -> .so.0.0.0): se copia el archivo, con ese nombre
            base = member.rsplit("/", 1)[-1]
            if not re.fullmatch(r"lib[\w+-]+\.so\.\d+", base):
                continue
            if contents.startswith(b"link:"):
                contents = files.get(os.path.normpath(os.path.join(os.path.dirname(member), contents[5:].decode())))
            if contents is not None:
                (folder / base).write_bytes(contents)


def add_x11_libs(appdir: Path, site: Path):
    """The X11 libraries in the AppDir, and the hook that loads them at the end of the sitecustomize.py of the
    Python whose site-packages is SITE."""
    say("Adding the X11 libraries that Qt needs (from Debian 10) ...")
    x11_libs(appdir / X11_FOLDER)
    path = site / "sitecustomize.py"
    # (el de python-appimage ya trae uno: lo suyo se conserva, delante)
    old = path.read_text(encoding="utf-8").rstrip("\n") + "\n\n\n" if path.exists() else ""
    path.write_text(old + X11_HOOK.read_text(encoding="utf-8"), encoding="utf-8")


def python_appimage() -> Path:
    """The Python AppImage, the file pinned in PYTHON_APPIMAGE (downloaded once, checked every time)."""
    return download(PYTHON_URL, cache_dir() / PYTHON_APPIMAGE, PYTHON_SHA256,
                    f"choose the new {ARCH} manylinux_2_28 file at {PYTHON_RELEASE}, check it, and put its "
                    "name and SHA-256 in PYTHON_APPIMAGE and PYTHON_SHA256 (tools/bundle-appimage.py)")


def appimagetool() -> Path:
    """appimagetool, the version pinned in APPIMAGETOOL_VERSION (downloaded once, checked every time)."""
    # (con la versión en el nombre: la de "continuous" que haya en la caché no se confunde con esta)
    return download(APPIMAGETOOL, cache_dir() / f"appimagetool-{APPIMAGETOOL_VERSION}-{ARCH}.AppImage",
                    APPIMAGETOOL_SHA256,
                    "choose a release of https://github.com/AppImage/appimagetool/releases, check it, and put "
                    "its number and SHA-256 in APPIMAGETOOL_VERSION and APPIMAGETOOL_SHA256 "
                    "(tools/bundle-appimage.py)")


def locked_requirements(folder: Path, extras=EXTRAS) -> Path:
    """The versions of uv.lock (without the program itself), each with the SHA-256 of its files, as a
    requirements file for pip --require-hashes."""
    if not shutil.which("uv"):
        raise OSError("uv is needed to read uv.lock (https://docs.astral.sh/uv/)")
    command = ["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-header",
               "--format", "requirements-txt"]
    for extra in extras:
        command += ["--extra", extra]
    r = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise OSError(f"uv export failed:\n{r.stderr.strip()}")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "requirements.txt"
    path.write_text(r.stdout, encoding="utf-8")
    return path


def wheel(folder: Path) -> Path:
    """The program's wheel, made with uv build."""
    if not shutil.which("uv"):
        raise OSError("uv is needed to make the wheel (https://docs.astral.sh/uv/)")
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(folder)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    found = sorted(folder.glob(f"py_pdftools-{VERSION}-*.whl"))
    if not found:
        raise OSError("uv build made no wheel")
    return found[0]


def make_appdir(appdir: Path, whl: Path, requirements: Path):
    """Turn the AppDir of the Python into that of py-pdftools."""
    pythons = [p for p in sorted(appdir.glob("opt/python3*/bin/python3.*")) if not p.name.endswith("-config")]
    if not pythons:
        raise OSError(f"there is no Python in {appdir}")
    python = pythons[0]
    say(f"Installing py-pdftools and its dependencies into {python.relative_to(appdir)} ...")
    # Everything must go inside: pip must not see packages of the user's
    # site-packages (or another environment) as already installed.
    env = clean_env()
    pip = [str(python), "-s", "-m", "pip", "install", "--isolated", "--no-cache-dir", "--no-warn-script-location",
           "--disable-pip-version-check", "--quiet", "--no-deps"]
    # Primero las versiones de uv.lock, cada archivo comprobado con su suma; luego el programa, sin buscar más
    subprocess.run(pip + ["--require-hashes", "-r", str(requirements)], check=True, env=env)
    subprocess.run(pip + [str(whl)], check=True, env=env)
    site = next(appdir.glob("opt/python3*/lib/python3.*/site-packages"))
    for rel in PRUNE:
        path = site / rel
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    for pattern in PRUNE_GLOBS:
        for path in site.glob(pattern):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    add_x11_libs(appdir, site)
    # Out with what makes it the Python's AppImage
    for pattern in ("AppRun", "*.desktop", "*.png", "*.svg", ".DirIcon", "usr/share/applications",
                    "usr/share/metainfo"):
        for path in appdir.glob(pattern):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
    apprun = appdir / "AppRun"
    apprun.write_text(APPRUN % {"python": python.relative_to(appdir), "x11": X11_FOLDER},
                      encoding="utf-8", newline="\n")
    apprun.chmod(0o755)
    (appdir / f"{APP_ID}.desktop").write_text(DESKTOP, encoding="utf-8", newline="\n")
    icons = ROOT / "src" / "py_pdftools" / "icons" / "linux" / "hicolor"
    shutil.copy2(icons / "256x256" / "apps" / f"{APP_ID}.png", appdir / f"{APP_ID}.png")
    os.symlink(f"{APP_ID}.png", appdir / ".DirIcon")
    shutil.copytree(icons, appdir / "usr" / "share" / "icons" / "hicolor", dirs_exist_ok=True)


def clean_env(**extra) -> dict:
    """The environment without anything that would make a Python look outside its own folders."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("PYTHON", "PIP_", "VIRTUAL_ENV", "UV_", "CONDA"))}
    env.update(PYTHONNOUSERSITE="1", **extra)
    return env


def check_imports(appdir: Path):
    """Stop if the bundled Python can't import what the program needs, on its own."""
    python = next(p for p in sorted(appdir.glob("opt/python3*/bin/python3.*")) if not p.name.endswith("-config"))
    code = ("import io, pymupdf, pikepdf, reportlab, PySide6, py_pdftools.gui.window; "
            "from py_pdftools.annotate import annots; from py_pdftools.pages import labels; "
            "import py_pdftools.impose, py_pdftools.redact.redact; "
            "d = pymupdf.open(); d.new_page(); "
            "annots.apply(d, [annots.Annotation('rect', 0, (60, 50, 200, 80), '#ff0000')]); "
            "assert [a.kind for a in annots.read(d)] == ['rect']; "
            "p = pikepdf.open(io.BytesIO(d.tobytes())); labels.write_labels(p, [labels.Range(1, 'r')]); "
            "assert [r.style for r in labels.read_labels(p)] == ['r']; "
            "print(pymupdf.VersionBind, pikepdf.__version__, reportlab.Version, PySide6.__version__)")
    r = subprocess.run([str(python), "-s", "-c", code], capture_output=True, text=True,
                       env=clean_env(QT_QPA_PLATFORM="offscreen", APPDIR=str(appdir)))
    if r.returncode != 0:
        raise OSError(f"the bundled Python cannot run the program:\n{r.stderr.strip()}")
    say(f"Bundled PyMuPDF, pikepdf, reportlab, PySide6: {r.stdout.strip()} (an annotation and page labels "
        "are written and read)")


def smoke_test(appimage: Path):
    """Run the AppImage as a user with nothing installed would: an empty home folder."""
    # (absoluta: se corre desde otra carpeta, y una ruta relativa como la de --output no se hallaba)
    appimage = appimage.resolve()
    with tempfile.TemporaryDirectory() as home:
        env = clean_env(HOME=home, XDG_CONFIG_HOME=f"{home}/.config", XDG_CACHE_HOME=f"{home}/.cache",
                        XDG_DATA_HOME=f"{home}/.local/share", APPIMAGE_EXTRACT_AND_RUN="1")
        r = subprocess.run([str(appimage), "--version"], capture_output=True, text=True, env=env, cwd=home)
        if r.returncode != 0 or VERSION not in r.stdout:
            raise OSError(f"the AppImage failed (--version):\n{(r.stderr or r.stdout).strip()}")
    say("The AppImage runs on its own (empty home folder): --version.")


def open_to_all(appdir: Path):
    """Let everyone read the AppDir: folders 0755, files 0644, or 0755 if they can be run."""
    for folder, dirs, names in os.walk(appdir):
        for d in dirs:
            p = Path(folder, d)
            if not p.is_symlink():
                p.chmod(0o755)
        for n in names:
            p = Path(folder, n)
            if not p.is_symlink():
                p.chmod(0o755 if p.stat().st_mode & stat.S_IXUSR else 0o644)
    appdir.chmod(0o755)


def runtime() -> Path:
    """The AppImage runtime, the release pinned in RUNTIME_VERSION (downloaded once, checked every time)."""
    return download(RUNTIME, cache_dir() / f"runtime-{RUNTIME_VERSION}-{ARCH}", RUNTIME_SHA256,
                    "choose a release of https://github.com/AppImage/type2-runtime/releases, check it, and put "
                    "its tag and SHA-256 in RUNTIME_VERSION and RUNTIME_SHA256 (tools/bundle-appimage.py)")


def bundle(output: Path, python: Path | None = None, tool: Path | None = None) -> Path:
    python = python or python_appimage()
    tool = tool or appimagetool()
    start = runtime()
    path = output / name()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        subprocess.run([str(python.resolve()), "--appimage-extract"], cwd=tmp, check=True,
                       stdout=subprocess.DEVNULL)
        appdir = tmp / "squashfs-root"
        make_appdir(appdir, wheel(tmp / "wheel"), locked_requirements(tmp / "lock"))
        check_imports(appdir)
        open_to_all(appdir)
        # (without FUSE, as in a container, the tool runs extracted)
        env = dict(os.environ, ARCH=ARCH, APPIMAGE_EXTRACT_AND_RUN="1")
        tmp_out = path.with_name(path.name + ".tmp")
        # (el runtime fijado: sin él, appimagetool lo baja de la red sin comprobar nada)
        subprocess.run([str(tool.resolve()), "--no-appstream", "--comp", "zstd", "--runtime-file",
                        str(start.resolve()), str(appdir), str(tmp_out)], check=True, env=env,
                       stdout=subprocess.DEVNULL)
    os.replace(tmp_out, path)
    smoke_test(path)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tools/bundle-appimage.py",
                                     description=f"Make an AppImage of py-pdftools: {name()}, with a Python of "
                                                 "its own.")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="the folder to write it in (default: build/release/)")
    parser.add_argument("--python", type=Path, metavar="APPIMAGE",
                        help=f"the Python AppImage to use (default: {PYTHON_APPIMAGE}, downloaded and checked)")
    parser.add_argument("--appimagetool", type=Path, metavar="APPIMAGE",
                        help=f"the appimagetool to use (default: version {APPIMAGETOOL_VERSION}, downloaded and "
                             "checked)")
    args = parser.parse_args(argv)
    if not sys.platform.startswith("linux"):
        sys.exit("bundle-appimage.py: AppImages are made on Linux")
    # Ruta absoluta: la prueba del final ejecuta la AppImage desde otra carpeta (un home vacío), donde una
    # ruta relativa como la que pasa release.py (build/release) no se encuentra.
    output = (args.output or DIST).resolve()
    output.mkdir(parents=True, exist_ok=True)
    try:
        path = bundle(output, args.python, args.appimagetool)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, StopIteration) as e:
        sys.exit(f"bundle-appimage.py: {e}")
    print(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB).")


if __name__ == "__main__":
    main()
