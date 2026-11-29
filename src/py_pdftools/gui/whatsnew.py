"""Ayuda > Novedades: los cambios de las últimas versiones, del registro de cambios (CHANGELOG.md, o CHANGELOG_es.md
con la interfaz en español), la más nueva primero. El paquete lleva copias de los dos en help/, porque los de la
raíz del proyecto no se instalan; una prueba comprueba que son iguales."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from .. import __version__
from ..core import interface
from ..core.interface import tr

FOLDER = Path(__file__).resolve().parent.parent / "help"
SHOWN = 6  # (versions shown; the whole list is on the forges)
ALL = "https://github.com/nivaca/py-pdftools/blob/main/{name}"  # (the whole list, in its language)


def changelog(code: str | None = None) -> str:
    """The changelog in the language CODE (the interface's), else in English; '' if it isn't there."""
    code = interface.code() if code is None else code
    for name in (f"CHANGELOG_{code}.md", "CHANGELOG_en.md"):
        path = FOLDER / name
        if path.is_file():
            return path.read_text(encoding="utf-8")
    return ""


def latest(text: str, count: int = SHOWN) -> str:
    """The first COUNT versions of the changelog TEXT (its '## ' sections), without what comes before them."""
    parts = re.split(r"(?m)^(?=## )", text)
    sections = [p for p in parts if p.startswith("## ")]
    return "".join(sections[:count]).strip()


class WhatsNew(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("What's new in py-pdftools {version}", version=__version__))
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        body = latest(changelog())
        name = "CHANGELOG_es.md" if interface.code() == "es" else "CHANGELOG.md"
        more = tr("The older changes are in [the full list]({address}).", address=ALL.format(name=name))
        self.text.setMarkdown(f"{body}\n\n{more}\n" if body else tr("The list of changes is not installed."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.text)
        lay.addWidget(buttons)
        self.resize(640, 560)
