"""Los archivos para imprenta (mezclado en MainWindow; véase core/pressfile.py). Al abrir uno, sus anotaciones
se guardan aparte, en libro.pdf.pdfnotes (véase storing.py), de modo que el PDF no se toca; y lo que cambia el
contenido de sus páginas (escribir o borrar texto, mover objetos, sellos, aplanar, OCR...) pregunta antes,
una vez por documento. Un aviso lo dice al abrirlo, con un botón para tratarlo como un archivo cualquiera.

Configuración > Anotaciones elige cuáles cuentan: los que dicen ser PDF/X o tienen su perfil de salida (lo
usual), también los que tienen tintas planas o sangrado (que se buscan en otro hilo, después de abrir), o
ninguno."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox

from ..core import config, pressfile
from ..core.interface import N_, tr

# (which files count as files for print: Settings > Annotations)
PRESS_MODES = {"pdfx": N_("Those that say they are PDF/X"),
               "all": N_("Also those with spot colours or bleed"),
               "off": N_("None")}


def press_mode() -> str:
    """Which files count as files for print (PRESS_MODES)."""
    try:
        value = config.get("press_files")
    except config.ConfigError:
        return "pdfx"
    return value if value in PRESS_MODES else "pdfx"


class _Found(QObject):
    """What the search in another thread found: (the path searched, the signs)."""

    found = Signal(str, list)


class PressMixin:
    """(Mixed into MainWindow: it uses its document, storing.py and the notices.)"""

    press: list[str] = []  # the signs of print of the document shown (pressfile.SIGNS): none, an ordinary file
    _press_ok = False  # (the content of its pages may change: asked once for the document)

    def check_press(self, path: Path) -> None:
        """(The document at PATH just opened.) Whether it is a file for print: if so, its annotations go apart.
        The weak signs, if Settings asks for them, are looked for in another thread (see weak_press_found)."""
        self.press, self._press_ok = [], False
        mode = press_mode()
        if mode == "off" or self.doc is None:
            return
        self.press = pressfile.strong(self.doc)
        if self.press:
            self._press_apart()
        elif mode == "all":
            if "_press_signal" not in self.__dict__:
                self._press_signal = _Found()
                self._press_signal.found.connect(self.weak_press_found)
            signal, password = self._press_signal, self.password
            # (el archivo se abre otra vez en el hilo: un documento de PyMuPDF no se comparte entre hilos)
            threading.Thread(target=lambda: signal.found.emit(str(path), pressfile.weak_of(str(path), password)),
                             daemon=True).start()

    def weak_press_found(self, path: str, found: list) -> None:
        """The weak signs of print found in the document at PATH (in another thread): if it is still the one
        shown, it is treated as a file for print, and a notice says so."""
        if not found or self.path is None or str(self.path) != path or self.press:
            return
        self.press = list(found)
        self._press_apart()
        self.notify(self.press_text(), [(tr("Treat it as an ordinary file"), self.press_off)])

    def _press_apart(self) -> None:
        """Its annotations saved apart (unless it has its own file of them already)."""
        if not self.apart():
            self.storage = "file"
            self._show_storage()

    def press_text(self) -> str:
        """The notice of a file for print."""
        return tr("A file for print ({signs}): its annotations are kept beside it, in a file of their own, so "
                  "that the PDF is not changed; what changes the content of its pages asks first.",
                  signs=pressfile.describe(self.press))

    def press_off(self) -> None:
        """(The button of the notice.) The document treated as an ordinary file: its annotations where Settings
        says, if they are not in a file of their own yet, and no questions."""
        self.press, self._press_ok = [], False
        if self.kept_file is None:
            from .storing import default_storage

            self.storage = default_storage()
            self._show_storage()
        self.status(tr("Treated as an ordinary file"))

    def press_ok(self, what: str) -> bool:
        """Whether WHAT (a change of the content of the pages, as "Changing its text") may be done: always in an
        ordinary file; in a file for print, if the question says so (once for the document)."""
        if not self.press or self._press_ok:
            return True
        if not self.ask_press(what):
            self.status(tr("Nothing was changed"))
            return False
        self._press_ok = True
        return True

    def ask_press(self, what: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, tr("A file for print"),
                          tr("{file} is a file for print ({signs}).", file=self.path.name if self.path else "",
                             signs=pressfile.describe(self.press)), parent=self)
        box.setInformativeText(tr("{what} changes the content of its pages: the file would no longer be the one "
                                  "approved for press, nor conform to PDF/X. Save a copy first (File > Save as…) "
                                  "to keep this one as it is. Change it all the same?", what=what))
        change = box.addButton(tr("Change it"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        return box.clickedButton() is change
