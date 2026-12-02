#!/usr/bin/env python3
"""La extensión de Firefox «Abrir en py-pdftools» (carpeta firefox/) empaquetada como .xpi, un ZIP con los archivos
en orden y con fecha fija (el mismo archivo cada vez), en build/firefox/. Firefox, en sus versiones de siempre, solo
instala las extensiones que firma Mozilla: esta sirve sin firmar para probarla (about:debugging > Este Firefox >
Cargar complemento temporal) y es la que se manda a firmar."""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "firefox"
STAMP = (2026, 1, 1, 0, 0, 0)  # (a fixed date: the same .xpi from the same files)


def version() -> str:
    for line in (ROOT / "pyproject.toml").read_text(encoding="utf-8").splitlines():
        if line.startswith("version"):
            return line.split('"')[1]
    raise SystemExit("no version in pyproject.toml")


def build(output: Path | None = None) -> Path:
    manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    # La versión de la extensión es la del programa (una prueba lo comprueba también)
    if manifest["version"] != version():
        raise SystemExit(f"firefox/manifest.json has version {manifest['version']}, the program {version()}")
    target = output or ROOT / "build" / "firefox" / f"py-pdftools-firefox-{version()}.xpi"
    target.parent.mkdir(parents=True, exist_ok=True)
    # Solo la última: las de versiones anteriores, en la misma carpeta, se borran
    for old in target.parent.glob("py-pdftools-firefox-*.xpi"):
        if old != target:
            old.unlink()
    files = sorted(p for p in SOURCE.rglob("*") if p.is_file() and not p.name.startswith("."))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(SOURCE).as_posix(), STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, path.read_bytes())
    return target


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Pack the Firefox extension 'Open in py-pdftools' as an .xpi.")
    p.add_argument("-o", "--output", type=Path, help="where (default: build/firefox/py-pdftools-firefox-VERSION.xpi)")
    a = p.parse_args(argv)
    print(build(a.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
