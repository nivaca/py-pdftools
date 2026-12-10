"""Archivo > Este archivo (como en SumatraPDF): abrir el PDF siguiente o el anterior de la misma carpeta, por nombre,
en lugar del que se ve; darle otro nombre al archivo abierto, que sigue abierto (su archivo de anotaciones aparte,
su lugar guardado y su puesto en los recientes van con él); o mandarlo a la papelera y abrir el siguiente. Para
recorrer una carpeta de escaneos, de trabajos o de capítulos, y ordenarla mientras se lee."""

from __future__ import annotations

import json
import re
from pathlib import Path

from PySide6.QtCore import QFile
from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

from ..core.interface import tr


def natural(path: Path) -> list:
    """A key of PATH's name in natural order: chapter2 before chapter10."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


def siblings(path: Path) -> list[Path]:
    """The PDFs of PATH's folder (with PATH), in natural order of their names."""
    try:
        found = [p for p in path.parent.iterdir() if p.suffix.lower() == ".pdf" and p.is_file()]
    except OSError:
        return [path]
    if path not in found:
        found.append(path)
    return sorted(found, key=natural)


def neighbour(path: Path, step: int) -> Path | None:
    """The PDF after PATH in its folder (STEP 1) or before it (-1); None at the end."""
    files = siblings(path)
    i = files.index(path) + step
    return files[i] if 0 <= i < len(files) else None


class ThisFileMixin:
    """(Mixed into MainWindow: it uses its path, open_path, maybe_discard, the recent files and the places.)"""

    def open_neighbour(self, step: int) -> bool:
        """File > This file > Next (STEP 1) or Previous (-1) in the folder: that PDF in place of this one."""
        if self.path is None:
            return False
        other = neighbour(self.path.resolve(), step)
        if other is None:
            self.status(tr("This is the last PDF of the folder") if step > 0
                        else tr("This is the first PDF of the folder"))
            return False
        return self.open_path(other)

    def _side_files(self, path: Path) -> list[Path]:
        """The files of annotations apart of PATH (hidden or not) that there are."""
        from ..annotate import sidecar

        return [p for p in (sidecar.beside(path, True), sidecar.beside(path, False)) if p.exists()]

    def _must_be_saved(self, what: str) -> bool:
        """Changes not saved are saved first (asked); whether it can go on."""
        if not self.is_modified():
            return True
        answer = QMessageBox.question(
            self, what, tr("{file} has changes not saved: save them first?", file=self.path.name),
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel)
        return answer == QMessageBox.StandardButton.Save and self.save()

    def rename_file(self, name: str | None = None) -> bool:
        """File > This file > Rename: the file (and its annotations apart) with another NAME (else asked), in
        the same folder; it stays open where it was."""
        if self.path is None or not self._must_be_saved(tr("Rename")):
            return False
        old = self.path.resolve()
        if name is None:
            from ..core.filename import suggested

            # (un nombre que no dice nada, download (3): se propone el título del documento)
            name, ok = QInputDialog.getText(self, tr("Rename"), tr("The new name of {file}:", file=old.name),
                                            QLineEdit.EchoMode.Normal, suggested(self.doc, old.stem))
            if not ok:
                return False
        name = name.strip()
        if name and not name.lower().endswith(".pdf"):
            name += ".pdf"
        if not name or "/" in name or "\\" in name:
            self.status(tr("That is not a name of a file"), error=True)
            return False
        new = old.with_name(name)
        if new == old:
            return False
        if new.exists():
            self.status(tr("{file} exists already", file=new.name), error=True)
            return False
        self.remember_file_place()
        from ..core.replacing import replace

        # En Windows no se renombra un archivo abierto: el documento se cierra antes (y los procesos que dibujan
        # las páginas lo sueltan en un momento: replace lo reintenta); si falla, vuelve a abrirse donde estaba
        self._close_doc()
        try:
            # (un cambio de nombre: cada archivo conserva sus propios permisos)
            replace(old, new, keep=False)
            for side in self._side_files(old):
                replace(side, side.with_name(side.name.replace(old.name, new.name, 1)), keep=False)
        except OSError as e:
            self.path = None
            self.open_path(old if old.exists() else new)
            self.status(tr("Could not rename {file}: {error}", file=old.name, error=e), error=True)
            return False
        # El lugar guardado y el puesto en los recientes pasan al nombre nuevo
        places = self._places()
        if self._file_key(old) in places:
            places[self._file_key(new)] = places.pop(self._file_key(old))
            self.settings.setValue("places", json.dumps(places))
        self._set_recent([new if p.resolve() == old else p for p in self.recent_files()])
        self.path = None  # (the file is gone from its old name: nothing to ask, nothing to save there)
        done = self.open_path(new)
        if done:
            self.status(tr("Renamed to {file}", file=new.name))
        return done

    def trash_file(self, ask: bool = True) -> bool:
        """File > This file > Move to the trash: the file (and its annotations apart) to the trash of the system,
        after asking (ASK); then the next PDF of the folder, else none."""
        if self.path is None:
            return False
        old = self.path.resolve()
        if ask and QMessageBox.question(
                self, tr("Move to the trash"),
                tr("Move {file} to the trash, and open the next PDF of its folder?", file=old.name)
                + ("\n\n" + tr("Its changes not saved are lost.") if self.is_modified() else "")) \
                != QMessageBox.StandardButton.Yes:
            return False
        following = neighbour(old, 1) or neighbour(old, -1)
        sides = self._side_files(old)
        # Sus cambios, dados por perdidos (ya se preguntó); luego el siguiente en su lugar, o ninguno: así el archivo
        # queda libre (en Windows no se mueve uno abierto)
        self.drop_work()
        self.saved, self.saved_layers = list(self.annotations), self.layers
        if following is not None:
            if not self.open_path(following):
                return False
        elif not self.close_document():
            return False
        for target in [old, *sides]:
            if not QFile.moveToTrash(str(target)):
                self.status(tr("Could not move {file} to the trash", file=target.name), error=True)
                return False
        self._set_recent([p for p in self.recent_files() if p.resolve() != old])
        self.status(tr("{file} moved to the trash", file=old.name))
        return True
