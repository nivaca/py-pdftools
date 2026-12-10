#!/usr/bin/env python3
"""Hace los instaladores de py-pdftools para Windows y macOS, con un Python propio:

    uv run python tools/bundle-installer.py --system windows|macos [--arch ARQ] [-o CARPETA]
                                            [--stage-only] [--iscc ISCC]

Cada uno lleva un Python 3.14 del proyecto python-build-standalone
(https://github.com/astral-sh/python-build-standalone), sin lo que el programa no usa, con py-pdftools y sus
paquetes instalados dentro (PyMuPDF, pikepdf, reportlab, pyHanko para las firmas digitales, y PySide6
recortado como en la AppImage):

* Windows: build/installers/py-pdftools-VERSIÓN-windows-x64-setup.exe, hecho con Inno Setup
  (packaging/installer/py-pdftools.iss): para el usuario (sin permisos de administrador) o para todos, con
  la entrada del menú Inicio, un ícono en el escritorio si se pide, py-pdftools en «Abrir con» de los PDF y
  el desinstalador en Configuración > Aplicaciones. Necesita ISCC, es decir, Windows.
* macOS: build/installers/py-pdftools-VERSIÓN-macos-arm64.dmg (Apple Silicon, macOS 15 o posterior: pikepdf y PyMuPDF ya
  no publican nada para los Mac con Intel), una imagen de disco con py-pdftools.app,
  que se arrastra a Aplicaciones; la aplicación abre los PDF («Abrir con» del Finder). Necesita macOS
  (hdiutil y codesign).

Desde diciembre de 2026 ninguna publicación los trae: quien necesite uno lo hace con este guion en su sistema,
desde el código (necesita uv e internet), y no lleva firma alguna (ni GPG ni de Microsoft o Apple).

Los paquetes de Python son las versiones de uv.lock, cada archivo comprobado con su suma SHA-256 (uv export
--frozen, y pip --require-hashes). Se instalan con el Python del instalador cuando este corre en el sistema
para el que es (así se hace en GitHub, en .github/workflows/installers.yml); en otro sistema, con --stage-only, uv los
instala para esa plataforma, y queda solo la carpeta del instalador, para revisarla (y para las pruebas). El
Python se descarga la primera vez, se comprueba con su SHA-256 y se guarda en ~/.cache/py-pdftools-build.
"""

from __future__ import annotations

import argparse
import compileall
import hashlib
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Fuera de dist/, que guarda solo el RPM, el ZIP y el .tar.gz: los instaladores no se publican
OUTPUT = ROOT / "build" / "installers"
INSTALLER = ROOT / "packaging" / "installer"
ICONS = ROOT / "src" / "py_pdftools" / "icons"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
APP = "py-pdftools"
MODULE = "py_pdftools.gui"  # (la ventana)
BUNDLE_ID = "io.github.nivaca.py-pdftools"
# pikepdf publishes its builds for macOS 15 and later, and, like PyMuPDF, only for Apple Silicon (since 10.14):
# no installer for the Macs with Intel
MACOS_MINIMUM = "15.0"

# El Python de los instaladores: una versión fija de python-build-standalone, sin símbolos de depuración, con la
# suma SHA-256 de cada tarball (de su SHA256SUMS). Para cambiarla, cambiar las tres cosas juntas.
PYTHON_VERSION = "3.14.10"
PBS_RELEASE = "20261123"
PBS_URL = ("https://github.com/astral-sh/python-build-standalone/releases/download/{release}/"
           "cpython-{version}+{release}-{triple}-install_only_stripped.tar.gz")
TRIPLES = {
    ("windows", "x64"): "x86_64-pc-windows-msvc",
    ("macos", "arm64"): "aarch64-apple-darwin",
}
PBS_SHA256 = {
    "x86_64-pc-windows-msvc": "a0fb3d44b5c890c45679b398a685bd4a9e885d6a6100d9565de17545d5ef985c",
    "aarch64-apple-darwin": "f4b4683e628b86490baccd466d9fb9d4f1e73d57c96690634b6a1c0e91f3c5f7",
}
PYTHON_MINOR = ".".join(PYTHON_VERSION.split(".")[:2])
# Los extras que se instalan con el programa: pyHanko (firmar), pypdfium2 (el motor PDFium), pyenchant (ortografía)
EXTRAS = ("signatures", "pdfium", "spelling")

# Lo que se quita del Python: las pruebas, IDLE, Tk (la ventana es de Qt), los archivos para compilar...
STDLIB_LEFT_OUT = ("test", "idlelib", "turtledemo", "tkinter", "turtle.py", "ensurepip", "lib2to3")
UNIX_LEFT_OUT = ("include", "share/man", "lib/pkgconfig", f"lib/python{PYTHON_MINOR}/config-*", "bin/idle*",
                 "bin/pydoc*", "bin/2to3*", "bin/*-config", "lib/tcl*", "lib/tk*", "lib/itcl*", "lib/thread*",
                 "lib/libtcl*", "lib/libtk*", f"lib/python{PYTHON_MINOR}/lib-dynload/_tkinter*")
WINDOWS_LEFT_OUT = ("include", "libs", "tcl", "DLLs/_tkinter.pyd", "DLLs/tcl*.dll", "DLLs/tk*.dll")

# El ejecutable de py-pdftools.app: el Python de la aplicación, con la ventana del programa
MACOS_LAUNCHER = r"""#!/bin/sh
# Starts py-pdftools with the Python inside the application (see tools/bundle-installer.py).
here=$(cd -- "$(dirname -- "$0")/../Resources" && pwd -P)
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP VIRTUAL_ENV
exec "$here/python/bin/python3" -m py_pdftools.gui "$@"
"""

def say(text: str):
    print(text, file=sys.stderr, flush=True)


def host() -> tuple[str, str]:
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x86_64" if system == "macos" else "x64", "arm64": "arm64",
            "aarch64": "arm64"}.get(machine, machine)
    return system, arch


def default_arch(system: str) -> str:
    here_system, here_arch = host()
    if system == "windows":
        return "x64"
    return "arm64"  # (the only Mac there is an installer for)


def name(system: str, arch: str) -> str:
    return {"windows": f"{APP}-{VERSION}-windows-{arch}-setup.exe",
            "macos": f"{APP}-{VERSION}-macos-{arch}.dmg"}[system]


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


def python_tarball(system: str, arch: str) -> Path:
    """The Python of the installer, downloaded once and checked by its SHA-256."""
    triple = TRIPLES[system, arch]
    url = PBS_URL.format(release=PBS_RELEASE, version=PYTHON_VERSION, triple=triple)
    path = cache_dir() / url.rsplit("/", 1)[1]
    if not path.is_file():
        say(f"Downloading {url}")
        tmp = path.with_name(path.name + ".tmp")
        with urllib.request.urlopen(url, timeout=300) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        os.replace(tmp, path)
    found = sha256(path)
    if found != PBS_SHA256[triple]:
        path.unlink()
        raise OSError(f"{path.name}: its SHA-256 is {found}, not the one expected; it was deleted (try again)")
    return path


def remove(path: Path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def interpreter(python: Path, system: str) -> Path:
    return python / "python.exe" if system == "windows" else python / "bin" / "python3"


def site_packages(python: Path, system: str) -> Path:
    if system == "windows":
        return python / "Lib" / "site-packages"
    return python / "lib" / f"python{PYTHON_MINOR}" / "site-packages"


def unpack_python(tarball: Path, into: Path, system: str) -> Path:
    """The Python of TARBALL in INTO/python, without what the program doesn't use."""
    with tarfile.open(tarball) as tar:
        tar.extractall(into, filter="data")
    python = into / "python"
    stdlib = python / "Lib" if system == "windows" else python / "lib" / f"python{PYTHON_MINOR}"
    for entry in STDLIB_LEFT_OUT:
        remove(stdlib / entry)
    for pattern in WINDOWS_LEFT_OUT if system == "windows" else UNIX_LEFT_OUT:
        for path in python.glob(pattern):
            remove(path)
    return python


def wheel(folder: Path) -> Path:
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(folder)], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    return next(folder.glob(f"py_pdftools-{VERSION}-*.whl"))


def install_packages(python: Path, system: str, arch: str, whl: Path, native: bool):
    """py-pdftools and the packages it needs, into the Python of the installer."""
    site = site_packages(python, system)
    # The versions of uv.lock, with the sums of all their files (those of every system: the right ones are
    # chosen by the markers and the tags of the wheels), and the program after them, with nothing more
    requirements = _appimage_tool().locked_requirements(whl.parent / "lock", EXTRAS)
    if native:
        # En su propio sistema: el pip del Python del instalador elige los paquetes justos.
        env = clean_env()
        # (--only-binary: nunca compilar un paquete; sin uno hecho para este sistema, pip lo dice y se para)
        pip = [str(interpreter(python, system)), "-s", "-m", "pip", "install", "--isolated", "--no-cache-dir",
               "--no-warn-script-location", "--disable-pip-version-check", "--quiet", "--only-binary", ":all:",
               "--no-deps"]
        subprocess.run(pip + ["--require-hashes", "-r", str(requirements)], check=True, env=env)
        subprocess.run(pip + [str(whl)], check=True, env=env)
    else:
        # En otro sistema (--stage-only), uv los elige para el de destino.
        # (MACOSX_DEPLOYMENT_TARGET: los paquetes hechos para el macOS mínimo de la aplicación)
        uv = ["uv", "pip", "install", "--quiet", "--target", str(site), "--python-platform", TRIPLES[system, arch],
              "--python-version", PYTHON_MINOR, "--only-binary", ":all:", "--no-deps"]
        env = {**os.environ, "MACOSX_DEPLOYMENT_TARGET": MACOS_MINIMUM}
        subprocess.run(uv + ["--require-hashes", "-r", str(requirements)], check=True, env=env)
        subprocess.run(uv + [str(whl)], check=True, env=env)
    prune(site, system)
    remove(site / "bin")  # (las órdenes que uv --target deja, para otro sistema)
    for path in (python / "Scripts" if system == "windows" else python / "bin").glob("pip*"):
        remove(path)
    remove(site / "pip")
    for path in site.glob("pip-*.dist-info"):
        remove(path)


# Las mismas partes de Qt que deja fuera la AppImage, con los nombres de sus archivos en Windows y en macOS
QT_LEFT_OUT = {
    "windows": ("PySide6/Qt6Qml*.dll", "PySide6/Qt6Quick*.dll", "PySide6/Qt6Designer*.dll",
                "PySide6/Qt6ShaderTools*.dll", "PySide6/Qt6Help*.dll", "PySide6/designer.exe",
                "PySide6/assistant.exe", "PySide6/linguist.exe", "PySide6/lrelease.exe", "PySide6/lupdate.exe",
                "PySide6/qml*.exe", "PySide6/qsb.exe", "PySide6/balsam*.exe", "PySide6/svgtoqml.exe"),
    "macos": ("PySide6/Qt/lib/QtQml*.framework", "PySide6/Qt/lib/QtQuick*.framework",
              "PySide6/Qt/lib/QtDesigner*.framework", "PySide6/Qt/lib/QtShaderTools.framework",
              "PySide6/Qt/lib/QtHelp.framework", "PySide6/Designer.app", "PySide6/Assistant.app",
              "PySide6/Linguist.app"),
}


def _appimage_tool():
    """tools/bundle-appimage.py, read from its file: its lists of what Qt leaves out, and uv.lock read for pip."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("bundle_appimage", ROOT / "tools" / "bundle-appimage.py")
    appimage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(appimage)
    return appimage


def prune(site: Path, system: str):
    """Out with the parts of PySide6 the program doesn't use (the lists of the AppImage)."""
    appimage = _appimage_tool()
    for rel in appimage.PRUNE:
        remove(site / rel)
    for pattern in appimage.PRUNE_GLOBS + list(QT_LEFT_OUT[system]):
        for path in site.glob(pattern):
            remove(path)


def clean_env(**extra) -> dict:
    """The environment without anything that would make a Python look outside its own folders."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("PYTHON", "PIP_", "VIRTUAL_ENV", "UV_", "CONDA"))}
    env.update(PYTHONNOUSERSITE="1", **extra)
    return env


def check(python: Path, system: str):
    """Stop unless the Python of the installer can, on its own, write and read annotations and page labels, make
    a PDF and open one in the window (packaging/installer/check.py)."""
    result = subprocess.run([str(interpreter(python, system)), "-s", str(INSTALLER / "check.py")],
                            capture_output=True, text=True, check=False,
                            env=clean_env(QT_QPA_PLATFORM="offscreen"))
    if result.returncode != 0:
        raise OSError(f"the Python of the installer cannot run the program:\n{result.stdout}{result.stderr}")
    say(result.stdout.strip())


def make_image(work: Path, system: str, arch: str, native: bool) -> Path:
    """The folder of the installed program: python/ (with py-pdftools inside) and its icon."""
    image = work / "image"
    image.mkdir()
    python = unpack_python(python_tarball(system, arch), image, system)
    install_packages(python, system, arch, wheel(work / "wheel"), native)
    if native:
        check(python, system)
        # (compilado de antemano: en Archivos de programa o en /Applications no se puede escribir el caché)
        compileall.compile_dir(str(site_packages(python, system)), quiet=1, workers=0)
    shutil.copy2(ROOT / "LICENSE", image / "LICENSE.txt")
    if system == "windows":
        shutil.copy2(ICONS / "windows" / f"{APP}.ico", image / f"{APP}.ico")
    return image


# --------------------------------------------------------------------------- Windows: Inno Setup

def find_iscc() -> str | None:
    for command in ("iscc", "ISCC"):
        if shutil.which(command):
            return shutil.which(command)
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            found = sorted(Path(base).glob("Inno Setup */ISCC.exe"))
            if found:
                return str(found[-1])
    return None


def file_version() -> str:
    numbers = [n for n in VERSION.split(".") if n.isdigit()]
    return ".".join((numbers + ["0"] * 4)[:4])


def build_windows(image: Path, output: Path, arch: str, iscc: str | None) -> Path:
    iscc = iscc or find_iscc()
    if not iscc:
        raise OSError("Inno Setup (ISCC.exe) is not installed; it makes the installer for Windows "
                      "(choco install innosetup), or use --stage-only")
    out_name = name("windows", arch)[: -len(".exe")]
    subprocess.run([iscc, "/Q", f"/DAppVersion={VERSION}", f"/DFileVersion={file_version()}",
                    f"/DSourceDir={image}", f"/DOutputDir={output}", f"/DOutputName={out_name}",
                    str(INSTALLER / f"{APP}.iss")], check=True)
    return output / name("windows", arch)


# --------------------------------------------------------------------------- macOS: py-pdftools.app in a .dmg

def _formats():
    """src/py_pdftools/core/formats.py, read from its file (it imports nothing as it loads): the files offered."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("formats", ROOT / "src" / "py_pdftools" / "core" / "formats.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def info_plist() -> dict:
    formats = _formats()
    others = formats.EBOOKS + formats.DOCUMENTS
    return {
        "CFBundleName": APP,
        "CFBundleDisplayName": APP,
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleVersion": VERSION,
        "CFBundleShortVersionString": VERSION,
        "CFBundlePackageType": "APPL",
        "CFBundleExecutable": APP,
        "CFBundleIconFile": APP,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleDevelopmentRegion": "en",
        "CFBundleLocalizations": ["en", "es"],
        "LSMinimumSystemVersion": MACOS_MINIMUM,
        "LSApplicationCategoryType": "public.app-category.productivity",
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "© 2026 Nicolas Vaughan. GPL-3.0-or-later.",
        # Los PDF, por su extensión y su tipo MIME (como la aplicación que hace install/install.py): py-pdftools
        # en su «Abrir con», sin quitarle a nadie su programa
        "CFBundleDocumentTypes": [{
            "CFBundleTypeName": "PDF document",
            "CFBundleTypeRole": "Editor",
            "LSHandlerRank": "Alternate",
            "CFBundleTypeExtensions": ["pdf"],
            "CFBundleTypeMIMETypes": ["application/pdf"],
        }, {
            # (los libros electrónicos y los documentos que se abren hechos PDF: core/formats.py)
            "CFBundleTypeName": "Document opened as a PDF",
            "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Alternate",
            "CFBundleTypeExtensions": formats.extensions(others),
            "CFBundleTypeMIMETypes": sorted({mime for _, mime in others if mime}),
        }],
    }


def make_app(image: Path, work: Path) -> Path:
    app = work / "dmg" / f"{APP}.app"
    contents = app / "Contents"
    (contents / "MacOS").mkdir(parents=True)
    resources = contents / "Resources"
    resources.mkdir()
    shutil.move(str(image / "python"), resources / "python")
    shutil.copy2(image / "LICENSE.txt", resources / "LICENSE.txt")
    shutil.copy2(ICONS / "macos" / f"{APP}.icns", resources / f"{APP}.icns")
    launcher = contents / "MacOS" / APP
    launcher.write_text(MACOS_LAUNCHER, encoding="utf-8")
    launcher.chmod(0o755)
    with open(contents / "Info.plist", "wb") as f:
        plistlib.dump(info_plist(), f)
    return app


def build_macos(image: Path, work: Path, output: Path, arch: str) -> Path:
    for tool in ("hdiutil", "codesign"):
        if not shutil.which(tool):
            raise OSError(f"{tool} is needed: the installer for macOS is made on macOS (or use --stage-only)")
    app = make_app(image, work)
    # Una firma ad hoc (sin certificado de Apple): sella la aplicación, como macOS exige en Apple Silicon.
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
    (work / "dmg" / "Applications").symlink_to("/Applications")
    target = output / name("macos", arch)
    remove(target)
    subprocess.run(["hdiutil", "create", "-volname", f"{APP} {VERSION}", "-srcfolder", str(work / "dmg"),
                    "-fs", "HFS+", "-format", "UDZO", "-imagekey", "zlib-level=9", "-ov", str(target)],
                   check=True, stdout=subprocess.DEVNULL)
    return target


# ---------------------------------------------------------------------------

def build(system: str, arch: str, output: Path, stage_only: bool = False, iscc: str | None = None) -> Path:
    native = host() == (system, arch) or (system == "windows" and host()[0] == "windows")
    if not native and not stage_only:
        raise OSError(f"the installer for {system} ({arch}) is made on {system}; here, use --stage-only")
    output.mkdir(parents=True, exist_ok=True)
    if stage_only:
        stage = output / f"{APP}-{system}-{arch}-stage"
        remove(stage)
        stage.mkdir()
        image = make_image(stage, system, arch, native)
        remove(stage / "wheel")
        if system == "macos":
            make_app(image, stage)
            remove(image)
        return stage
    with tempfile.TemporaryDirectory(prefix="py-pdftools-installer-") as tmp:
        work = Path(tmp)
        image = make_image(work, system, arch, native)
        path = build_windows(image, output, arch, iscc) if system == "windows" else build_macos(
            image, work, output, arch)
    # Solo el de esta versión en la carpeta, por sistema y arquitectura
    for old in output.glob(name(system, arch).replace(VERSION, "*")):
        if old.name != path.name:
            old.unlink()
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tools/bundle-installer.py",
                                     description="Make the installer of py-pdftools for Windows or macOS.")
    parser.add_argument("--system", choices=("windows", "macos"), required=True)
    parser.add_argument("--arch", help="x64 (Windows), arm64 (macOS); default: this machine's")
    parser.add_argument("-o", "--output", type=Path, default=OUTPUT,
                        help="the folder to write it in (build/installers)")
    parser.add_argument("--stage-only", action="store_true",
                        help="only lay out the folder of the installer (on any system)")
    parser.add_argument("--iscc", help="the ISCC.exe of Inno Setup (default: found)")
    args = parser.parse_args(argv)
    arch = args.arch or default_arch(args.system)
    if (args.system, arch) not in TRIPLES:
        sys.exit(f"bundle-installer.py: no installer for {args.system} {arch}")
    try:
        path = build(args.system, arch, args.output, args.stage_only, args.iscc)
    except (OSError, subprocess.CalledProcessError, tarfile.TarError, StopIteration) as error:
        sys.exit(f"bundle-installer.py: {error}")
    size = sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size
    print(f"Wrote {path} ({size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
