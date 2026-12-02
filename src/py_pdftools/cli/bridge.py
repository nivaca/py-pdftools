"""py-pdftools firefox-bridge: el puente con la extensión de Firefox «Abrir en py-pdftools» (core/bridge.py). install
escribe el manifiesto que le dice a Firefox dónde está el programa que recibe los PDF (para la AppImage, pip o el
código fuente: el RPM y el .deb ya lo traen para todos), uninstall lo quita y status dice cuáles halla Firefox."""

from __future__ import annotations

import argparse

from ..core.interface import tr


def build_parser(prog: str = "py-pdftools firefox-bridge") -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=prog, description=tr(
        "The bridge with Firefox's extension 'Open in py-pdftools': the program Firefox gives the PDFs to. The RPM "
        "and the .deb install it for everyone; with the AppImage, pip or the source, install it for yourself."))
    sub = p.add_subparsers(dest="command", metavar=tr("COMMAND"), required=True)
    sub.add_parser("install", help=tr("let Firefox's extension give PDFs to this py-pdftools (for this user)"))
    sub.add_parser("uninstall", help=tr("take that away again"))
    sub.add_parser("status", help=tr("where Firefox finds the bridge, if it does"))
    return p


def main(argv: list[str] | None = None, prog: str = "py-pdftools firefox-bridge") -> int:
    from ..core import bridge

    a = build_parser(prog).parse_args(argv)
    try:
        if a.command == "install":
            path = bridge.install()
            print(tr("Firefox's extension can now give PDFs to py-pdftools (the manifest: {path})", path=path))
        elif a.command == "uninstall":
            gone = bridge.uninstall()
            for path in gone:
                print(tr("Removed {path}", path=path))
            if not gone:
                print(tr("Nothing to remove for this user"))
        else:
            found = bridge.installed()
            for path in found:
                print(path)
            if not found:
                print(tr("Firefox finds no bridge: run '{prog} install'", prog=prog))
                return 1
    except OSError as e:
        print(f"{prog}: {e}")
        return 1
    return 0
