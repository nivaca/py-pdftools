"""SyncTeX en la ventana (core/synctex.py): Ctrl+Mayús+clic, o el menú contextual de la página, abre el editor
en la línea de la fuente LaTeX; y un lugar "#src:LÍNEA:archivo.tex" (dado por el editor) lleva a la parte del
PDF que hizo esa línea, y la señala un momento."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from ..core import config, synctex
from ..core.interface import tr


def editor_setting() -> str:
    """The editor of the settings; at first, a known one that is installed."""
    return str(config.get("synctex_editor") or "").strip() or synctex.guess_editor()


class SyncingMixin:
    """(Mixed into MainWindow: it uses its document, its canvas and its status bar.)"""

    def _init_syncing(self):
        self.canvas.source_at = self.go_to_source

    def can_sync(self) -> bool:
        return self.doc is not None and synctex.available(self.path)

    def go_to_source(self, page: int, point) -> bool:
        """The editor opened at the source line that made POINT (as the page is shown) of PAGE. Whether the
        click was taken (the document has SyncTeX)."""
        if not self.can_sync():
            return False
        # (synctex cuenta desde la esquina de la página sin girar)
        spot = pymupdf.Point(point.x(), point.y()) * self.doc[page].derotation_matrix
        try:
            source = synctex.to_source(self.path, page, spot.x, spot.y)
            if source is None:
                self.status(tr("SyncTeX doesn't know what made this place"), error=True)
                return True
            synctex.open_editor(editor_setting(), source)
        except synctex.SyncTexError as e:
            self.status(tr("SyncTeX: {error}", error=e), error=True)
            return True
        self.status(tr("{file}, line {line}", file=source.file.name, line=source.line))
        return True

    def go_to_source_line(self, line: int, column: int, file: str) -> bool:
        """The part of the PDF that LINE of FILE (a LaTeX source) made, shown and marked a moment."""
        if not self.can_sync():
            self.status(tr("This document has no SyncTeX file (compile it with -synctex=1)"), error=True)
            return False
        source = Path(file)
        if not source.is_absolute():
            source = (self.path.parent / source)
        try:
            spots = synctex.to_pdf(self.path, source, line, column)
        except synctex.SyncTexError as e:
            self.status(tr("SyncTeX: {error}", error=e), error=True)
            return False
        if not spots or not 0 <= spots[0].page < self.count:
            self.status(tr("SyncTeX doesn't know where line {line} went", line=line), error=True)
            return False
        page = self.doc[spots[0].page]
        # (del sistema de synctex, sin girar, a la página como se muestra)
        shown = [pymupdf.Rect(s.rect) * page.rotation_matrix for s in spots]
        box = shown[0]
        for r in shown[1:]:
            box |= r
        self.remember_place()
        self.canvas.flash(spots[0].page, (box.x0, box.y0, box.x1, box.y1))
        return True
