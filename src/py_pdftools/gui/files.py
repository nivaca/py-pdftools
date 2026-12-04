"""The copies of the document (flattened, without annotations, as PDF/A or PDF/X), printing, and
the export and import of the annotations: the part of the main window (see window.py) that writes
or reads other files than the document itself."""

from __future__ import annotations

import dataclasses
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from ..core import conform

from ..annotate import annots, exchange
from ..annotate.annots import AnnotateError, PasswordError
from ..core.interface import ntr, tr
from . import colors
from .colors import color_name


def ask_existing(parent, title: str, text: str) -> str | None:
    """What to do with files already there (as PDFsam asks): 'replace', 'rename' (the new ones get another
    name), 'skip' (those already there are left), or None (cancelled)."""
    box = QMessageBox(QMessageBox.Icon.Question, title, text, parent=parent)
    # (Reemplazar no es la opción por omisión: perder un archivo no debe hacerse con Intro)
    keep = box.addButton(tr("Keep both"), QMessageBox.ButtonRole.AcceptRole)
    replace = box.addButton(tr("Replace them"), QMessageBox.ButtonRole.DestructiveRole)
    skip = box.addButton(tr("Skip those"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    keep.setToolTip(tr("The new files get another name: name (2)"))
    skip.setToolTip(tr("The files already there stay; only the others are written"))
    box.setDefaultButton(keep)
    box.exec()
    return {id(keep): "rename", id(replace): "replace", id(skip): "skip"}.get(id(box.clickedButton()))


def ask_save(parent, title: str, text: str) -> QMessageBox.StandardButton:
    """Ask whether to save what is unsaved before going on: Save (the default), Discard or Cancel."""
    box = QMessageBox(QMessageBox.Icon.Warning, title, text,
                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                      | QMessageBox.StandardButton.Cancel, parent)
    box.setDefaultButton(QMessageBox.StandardButton.Save)
    return QMessageBox.StandardButton(box.exec())


class FilesMixin:
    """Methods of MainWindow (which has the document, its annotations and the status line)."""

    # ----------------------------------------------------------------- new documents, from others

    def ask_new_pdf(self, title: str, name: str) -> Path | None:
        """Where to write a new PDF (NAME, in the last folder used, at first, or where NAME says if it is a whole
        path; if NAME begins with the name of the document's file and that says nothing, download (3)..., with
        its title instead: core/filename.py)."""
        path = getattr(self, "path", None)
        if path is not None and self.doc is not None and name.startswith(path.stem):
            from ..core.filename import suggested

            name = suggested(self.doc, path.stem) + name[len(path.stem):]
        chosen, _ = QFileDialog.getSaveFileName(self, title, str(Path(self.last_dir()) / name),
                                                tr("PDF files (*.pdf)"))
        if not chosen:
            return None
        target = Path(chosen)
        return target if target.suffix.lower() == ".pdf" else target.with_suffix(".pdf")

    def open_made(self, target: Path, place: dict | None = None, password: str = ""):
        """A PDF just made or come to (TARGET), opened here if this window has no document, else in a new tab
        beside it: the document open stays open (always). Its window, or None."""
        if self.doc is None:
            return self if self.open_path(target, place, password) else None
        from .tabs import open_in_tab

        win = open_in_tab(None, near=self)
        return win if win.open_path(target, place, password) else None

    def ask_combine(self, more: list | None = None):
        """(parts, options) chosen in the dialog of Combine files (with MORE files after this one: those dropped on
        it); None if cancelled."""
        from PySide6.QtWidgets import QDialog

        from .combine_dialog import CombineDialog

        dialog = CombineDialog(self, (self.path, self.password) if self.path is not None else None)
        if more:
            dialog.add_paths(list(more), {self.path: self.password} if self.path is not None else None)
        return (dialog.parts(), dialog.options()) if dialog.exec() == QDialog.DialogCode.Accepted else None

    def combine_dialog(self, more: list | None = None):
        """File > Combine files: the PDF made of those chosen, opened (MORE: files to add after this one). Returns its
        window (None if not made)."""
        from ..pages import combine
        from .redact import background

        chosen = self.ask_combine(more) if more else self.ask_combine()
        if chosen is None:
            return None
        parts, options = chosen
        if self.path is not None and self.is_modified() and any(p.path == self.path for p in parts):
            # Se combina el archivo tal como está guardado: lo que no se guardó, antes.
            answer = ask_save(self, tr("Unsaved changes"),
                              tr("The files are combined as they are saved. Save the changes of this one first?"))
            if answer == QMessageBox.StandardButton.Cancel or \
                    answer == QMessageBox.StandardButton.Save and not self.save():
                return None
        target = self.ask_new_pdf(tr("Combine files"), "combined.pdf")
        if target is None:
            return None
        if self.path is not None and self._same_file(target):
            return None
        try:
            import functools

            # (las opciones de PDFsam: una página en blanco tras un archivo impar, el nombre al pie, un mismo ancho,
            # los campos aparte)
            job = functools.partial(combine.combine, **{k: options.get(k, False) for k in
                                                         ("blank_after_odd", "footer", "same_width", "fields_apart")})
            count = background.run(self, tr("Combining the files…"), job, parts, target,
                                   options["bookmarks"], options["labels"], cancel=True, made=target)
        except combine.CombineError as e:
            self.status(str(e), error=True)
            return None
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return None
        made = self.open_made(target)
        if made is not None:
            made.status_made(target, tr("Saved {path}", path=target) + " (" + ntr("{count} page", "{count} pages", count) + ")")
        return made

    def ask_images(self):
        """(pictures, options, OCR afterwards) chosen in the dialog of New PDF from pictures; None if cancelled."""
        from PySide6.QtWidgets import QDialog

        from ..core import ocr
        from .combine_dialog import ImagesDialog

        dialog = ImagesDialog(self, ocr=ocr.available())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.paths(), dialog.options(), dialog.ocr.isVisible() and dialog.ocr.isChecked()

    def scan_dialog(self, dialog=None):
        """File > New > New PDF from a scanner: the pages scanned (scan_dialog.py), made a PDF and opened (cleaned,
        and in the mode OCR, if asked). Its window, or None."""
        from PySide6.QtWidgets import QDialog, QMessageBox

        from ..core import ocr, scanner
        from ..pages import combine, scans
        from .scan_dialog import ScanDialog

        if not scanner.available() and dialog is None:
            QMessageBox.information(self, tr("New PDF from a scanner"),
                                    tr("Scanning needs scanimage, of SANE: on Fedora, the packages sane-backends "
                                       "and sane-backends-drivers-scanners; on macOS, Homebrew's sane-backends."))
            return None
        if dialog is None:
            dialog = ScanDialog(self, ocr=ocr.available())
            dialog.find_devices()
            if dialog.exec() != QDialog.DialogCode.Accepted:
                dialog.cleanup()
                return None
        try:
            images = dialog.paths()
            if not images:
                return None
            target = self.ask_new_pdf(tr("New PDF from a scanner"), "scan.pdf")
            if target is None or self.path is not None and self._same_file(target):
                return None
            try:
                count = combine.from_images(images, target)
            except combine.CombineError as e:
                self.status(str(e), error=True)
                return None
        finally:
            dialog.cleanup()
        made = self.open_made(target)
        if made is None:
            return None
        if dialog.clean.isChecked():
            made.clean_scans_dialog((scans.Options(), False))
        if dialog.ocr.isVisible() and dialog.ocr.isChecked():
            made.set_mode("ocr")
        made.status_made(target, tr("Saved {path}", path=target) + " (" + ntr("{count} page", "{count} pages", count) + ")")
        return made

    def images_dialog(self):
        """File > New PDF from pictures: the PDF made, opened (in the mode OCR, if asked). Returns its window."""
        from ..pages import combine
        from .redact import background

        chosen = self.ask_images()
        if chosen is None:
            return None
        images, options, read_text = chosen
        target = self.ask_new_pdf(tr("New PDF from images"), f"{images[0].stem}.pdf")
        if target is None or self.path is not None and self._same_file(target):
            return None
        try:
            count = background.run(self, tr("Making the PDF…"), combine.from_images, images, target,
                                   options["paper"], options["landscape"], options["margin"], None,
                                   options.get("straighten", False), options.get("corners"), cancel=True,
                                   made=target)
        except combine.CombineError as e:
            self.status(str(e), error=True)
            return None
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return None
        made = self.open_made(target)
        if made is not None:
            if read_text:  # (el modo OCR, con todas las páginas para leer)
                made.set_mode("ocr")
            made.status_made(target, tr("Saved {path}", path=target) + " (" + ntr("{count} page", "{count} pages", count) + ")")
        return made

    # ----------------------------------------------------------------- the PDF version

    def ask_version(self, current: str):
        """The version chosen for the copy; None if cancelled."""
        from PySide6.QtWidgets import QDialog

        from ..pages import version
        from .version_dialog import VersionDialog

        dialog = VersionDialog(current, lambda v: version.newer_than(self.file, v, self.password), self)
        return dialog.chosen() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def save_version_dialog(self) -> bool:
        """File > Save a copy > With another PDF version (from the document as last saved, or its working copy)."""
        from ..pages import version

        if self.path is None:
            return False
        try:
            current = version.version_of(self.file, self.password)
        except version.VersionError as e:
            self.status(str(e), error=True)
            return False
        chosen = self.ask_version(current)
        if chosen is None:
            return False
        target = self.ask_new_pdf(tr("Save a copy with another PDF version"),
                                  f"{self.path.stem}-pdf{chosen.replace('.', '')}.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            version.set_version(self.file, target, chosen, self.password)
        except version.VersionError as e:
            self.status(str(e), error=True)
            return False
        self.status_made(target, tr("Saved {path}, as PDF {version} (it was {before})", path=target, version=chosen,
                       before=current))
        return True

    def ask_colours(self) -> int | None:
        """The colours of the copy (1 grey, 3 RGB, 4 CMYK); None if cancelled."""
        from PySide6.QtWidgets import QInputDialog

        from ..pages.recolor import SPACES

        names = [tr(name) for name in SPACES.values()]
        name, ok = QInputDialog.getItem(self, tr("Save a copy in other colours"),
                                        tr("Every colour of the pages, their pictures and the annotations, in:"),
                                        names, 0, False)
        return list(SPACES)[names.index(name)] if ok else None

    def save_recolored_dialog(self) -> bool:
        """File > Save a copy > In grey or CMYK: the document as last saved, its colours changed."""
        from ..pages import recolor
        from .redact import background

        if self.path is None:
            return False
        components = self.ask_colours()
        if components is None:
            return False
        suffix = {1: "grey", 3: "rgb", 4: "cmyk"}[components]
        target = self.ask_new_pdf(tr("Save a copy in other colours"), f"{self.path.stem}-{suffix}.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            background.run(self, tr("Changing the colours…"), recolor.recolor, self.file, target, components,
                           self.password, cancel=True, made=target)
        except recolor.RecolorError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        self.status(tr(recolor.SAVED[components], path=target))
        return True

    def ask_reading_copy(self) -> tuple[int, int, bool] | None:
        """(text, paper, whether pictures keep their colours) for a copy in reading colours; None if cancelled.
        The schemes of View > Reading colours (not that which keeps the hues: blend modes can't make it), and
        one's own colours, if chosen once; at first, those of the view now."""
        from PySide6.QtWidgets import (
            QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QVBoxLayout,
        )

        from . import reading

        dialog = QDialog(self)
        dialog.setWindowTitle(tr("A copy in reading colours"))
        schemes = QComboBox()
        for key, title, text, paper in reading.SCHEMES:
            if text is not None and text != reading.HUES:
                schemes.addItem(tr(title), (text, paper))
        custom = str(self.settings.value("reading_custom", ""))
        try:
            mine = tuple(int(v) for v in custom.split(",")) if custom else None
        except ValueError:
            mine = None
        if mine and len(mine) == 2:
            schemes.addItem(tr("My own colours"), mine)
        now = reading.TINT[:2] if reading.TINT is not None else None
        at = schemes.findData(now) if now is not None else -1
        schemes.setCurrentIndex(max(at, 0))
        spare = QCheckBox(tr("Leave the pictures in their colours"))
        spare.setChecked(reading.SPARE)
        note = QLabel(tr("The text stays text. The annotations keep their colours."))
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        form = QFormLayout()
        form.addRow(tr("Colours:"), schemes)
        form.addRow("", spare)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        lay = QVBoxLayout(dialog)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        text, paper = schemes.currentData()
        return text, paper, spare.isChecked()

    def save_reading_copy_dialog(self) -> bool:
        """File > Save a copy > In reading colours: the document as last saved, its text and paper in the colours
        chosen, in the file itself (pages/reading_copy.py)."""
        from ..pages import reading_copy
        from .redact import background

        if self.path is None:
            return False
        chosen = self.ask_reading_copy()
        if chosen is None:
            return False
        text, paper, spare = chosen
        target = self.ask_new_pdf(tr("Save a copy in reading colours"), f"{self.path.stem}-reading.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            background.run(self, tr("Changing the colours…"), reading_copy.write, self.file, target, text, paper,
                           spare, self.password, cancel=True, made=target)
        except reading_copy.ReadingCopyError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        self.status_made(target, tr("Saved {path}, in reading colours", path=target))
        return True

    def ask_reflow(self) -> tuple[str, float] | None:
        """(the size of the screen, the size of the letters) for a copy for a small screen; None if cancelled."""
        from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel

        from ..pages import reflow

        dialog = QDialog(self)
        dialog.setWindowTitle(tr("A copy for a small screen"))
        sizes = QComboBox()
        for key, (name, (w, h)) in reflow.SIZES.items():
            sizes.addItem(f"{tr(name)} ({w} × {h} mm)", key)
        kept = str(self.settings.value("reflow_size", "reader"))
        sizes.setCurrentIndex(max(sizes.findData(kept), 0))
        letters = QDoubleSpinBox(minimum=6, maximum=24, decimals=1, suffix=" pt")
        letters.setValue(float(self.settings.value("reflow_font", 11.0)))
        note = QLabel(tr("The text is set again to the width of the screen, in the order of its columns, without "
                         "running heads or page numbers. A scanned book needs its text read first (OCR), or "
                         "k2pdfopt."))
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        form = QFormLayout(dialog)
        form.addRow(tr("Screen:"), sizes)
        form.addRow(tr("Letters:"), letters)
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        self.settings.setValue("reflow_size", sizes.currentData())
        self.settings.setValue("reflow_font", letters.value())
        return sizes.currentData(), letters.value()

    def save_reflowed_dialog(self) -> bool:
        """File > Save a copy > For a small screen: the text set again for a phone or an e-reader (pages/reflow.py)."""
        from ..pages import reflow
        from .redact import background

        if self.path is None:
            return False
        chosen = self.ask_reflow()
        if chosen is None:
            return False
        size, letters = chosen
        target = self.ask_new_pdf(tr("Save a copy for a small screen"), f"{self.path.stem}-{size}.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            count = background.run(self, tr("Setting the text again…"), reflow.reflow, self.file, target, size,
                                   letters, self.password, cancel=True, made=target)
        except reflow.ReflowError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:
            self.status(tr("Stopped: nothing was saved"))
            return False
        self.status_made(target, ntr("Saved {path}, of {count} page", "Saved {path}, of {count} pages", count,
                                     path=target))
        return True

    def save_embedded_fonts_dialog(self) -> bool:
        """File > Save a copy > With every font embedded: the document as last saved, the fonts it only names
        embedded by Ghostscript (pages/embedfonts.py)."""
        from ..pages import embedfonts
        from .redact import background

        if self.path is None or self.doc is None:
            return False
        named = embedfonts.missing(self.doc)
        if not named:
            self.status(tr("Every font of {name} is embedded already", name=self.path.name))
            return False
        target = self.ask_new_pdf(tr("Save a copy with every font embedded"), f"{self.path.stem}-fonts.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            done, still = background.run(self, tr("Embedding the fonts…"), embedfonts.embed, self.file, target,
                                         self.password, cancel=True, made=target)
        except embedfonts.EmbedError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        text = ntr("Saved {path}, {count} font embedded", "Saved {path}, {count} fonts embedded", len(done),
                   path=target)
        if still:  # (las que Ghostscript no halló, dichas)
            text += " " + tr("(not found: {names})", names=", ".join(still))
        self.status_made(target, text)
        return True

    def ask_repair(self, report) -> bool:
        """Whether to save a repaired copy of the document, damaged as REPORT says."""
        box = QMessageBox(QMessageBox.Icon.Warning, tr("Check the file"),
                          tr("{name} is damaged", name=self.path.name), parent=self)
        lines = list(report.problems[:12]) + (["…"] if len(report.problems) > 12 else [])
        if report.repaired:
            lines.insert(0, tr("MuPDF had to repair it to open it: what is changed in it may come out wrong."))
        box.setInformativeText("\n".join(lines) + "\n\n" + tr("A repaired copy has its structure made anew."))
        save = box.addButton(tr("Save a repaired copy…"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        return box.clickedButton() is save

    def accessibility_dialog(self):
        """Tools > Check the accessibility: accessibility_dialog.py. The dialog, or None."""
        from .accessibility_dialog import AccessibilityDialog

        if self.path is None:
            return None
        dialog = AccessibilityDialog(self)
        if not dialog.results:
            return None
        dialog.exec()
        return dialog

    def inspect_dialog(self):
        """Tools > Inspect the file: its objects and statistics (inspector.py), as the file is now on disk (with
        the changes not saved, if there are: those of the working copy)."""
        from ..core import inspect
        from .inspector import InspectorDialog

        if self.path is None:
            return None
        try:
            dialog = InspectorDialog(self.work or self.path, self.password, self)
        except inspect.InspectError as e:
            self.status(str(e), error=True)
            return None
        dialog.setWindowTitle(tr("Inspect {name}", name=self.path.name))
        dialog.exec()
        return dialog

    def check_file_dialog(self):
        """Tools > Check the file: whether the file of the document is damaged (qpdf, MuPDF), and a repaired
        copy if it is and it is wished. The report, or None."""
        from ..core import checkfile

        if self.path is None:
            return None
        try:
            report = checkfile.check(self.path, self.password)
        except checkfile.CheckError as e:
            self.status(str(e), error=True)
            return None
        if not report.damaged:
            QMessageBox.information(self, tr("Check the file"),
                                    tr("No damage was found in {name}: qpdf has checked its structure.",
                                       name=self.path.name))
            return report
        if not self.ask_repair(report):
            return report
        target = self.ask_new_pdf(tr("Save a repaired copy"), f"{self.path.stem}-repaired.pdf")
        if target is None or self._same_file(target):
            return report
        try:
            checkfile.repair(self.path, target, self.password)
            after = checkfile.check(target, self.password)
        except checkfile.CheckError as e:
            self.status(str(e), error=True)
            return report
        # (lo que quede, si queda algo, se dice: la copia puede no estar entera)
        self.status_made(target, tr("Saved {path}, repaired", path=target) if not after.damaged else
                    ntr("Saved {path}; it still has {count} problem", "Saved {path}; it still has {count} problems",
                        len(after.problems), path=target), error=after.damaged)
        return report

    def save_outlined_dialog(self) -> bool:
        """File > Save a copy > With text as outlines: the document as last saved, its text made paths."""
        from ..pages import outlines
        from .redact import background

        if self.path is None:
            return False
        target = self.ask_new_pdf(tr("Save a copy with text as outlines"), f"{self.path.stem}-outlines.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            count = background.run(self, tr("Making the text outlines…"), outlines.outline_text, self.file, target,
                                   self.password, cancel=True, made=target)
        except outlines.OutlinesError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        self.status_made(target, tr("Saved {path}, its text made outlines", path=target) + " ("
                    + ntr("{count} page", "{count} pages", count) + ")")
        return True

    def save_linearized_dialog(self) -> bool:
        """File > Save a copy > Linearized (fast web view): the document as last saved, its first page first."""
        from ..pages import version
        from .redact import background

        if self.path is None:
            return False
        target = self.ask_new_pdf(tr("Save a linearized copy"), f"{self.path.stem}-web.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            # (qpdf es rápido, pero un documento grande tarda: en segundo plano, con su aviso)
            background.run(self, tr("Writing the linearized copy…"), version.linearize, self.file, target,
                           self.password)
        except version.VersionError as e:
            self.status(str(e), error=True)
            return False
        self.status_made(target, tr("Saved {path}, linearized (fast web view)", path=target))
        return True

    # ----------------------------------------------------------------- exports

    def ask_export(self, kind: str):
        """(options, folder) for exporting the pages as pictures ('pages') or the pictures ('images'); None if
        cancelled."""
        from PySide6.QtWidgets import QDialog

        from .export_dialog import ExportDialog

        dialog = ExportDialog(kind, self.count, self.page, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        folder = QFileDialog.getExistingDirectory(self, tr("The folder to export to"), self.last_dir())
        return (dialog.options(), Path(folder)) if folder else None

    def ask_existing(self, count: int, folder: Path) -> str | None:
        """What to do with COUNT files of those names already in FOLDER (see ask_existing)."""
        return ask_existing(self, tr("Files already there"),
                            ntr("{count} file of those names is already in {folder}.",
                                "{count} files of those names are already in {folder}.", count, folder=folder))

    def _existing_in(self, folder: Path, there: list[Path]) -> str | None:
        """For an export into FOLDER where THERE are already: 'replace' if there are none; else what to do with
        them, asked (None: cancelled)."""
        return self.ask_existing(len(there), folder) if there else "replace"

    def export_pages_dialog(self) -> list[Path]:
        """File > Export > Pages as pictures (with the annotations as last saved)."""
        from ..pages import export
        from .redact import background

        if self.path is None:
            return []
        chosen = self.ask_export("pages")
        if chosen is None:
            return []
        options, folder = chosen
        try:
            planned = export.page_paths(self.file, folder, options["pages"], options["fmt"], self.password,
                                        self.path.stem)
        except export.ExportError as e:
            self.status(str(e), error=True)
            return []
        existing = self._existing_in(folder, [p for p in planned if p.exists()])
        if existing is None:
            return []
        try:
            import functools

            job = functools.partial(export.export_pages, existing=existing)
            made = background.run(self, tr("Drawing the pages…"), job, self.file, folder,
                                  options["pages"], options["fmt"], options["dpi"], options["gray"],
                                  options["quality"], self.password, self.path.stem, cancel=True)
        except export.ExportError as e:
            self.status(str(e), error=True)
            return []
        except background.Cancelled:  # (the pictures drawn until then stay: each is whole)
            self.status(tr("Stopped: the pictures drawn so far are in {folder}", folder=folder))
            return []
        self.status_made(folder, ntr("{count} picture saved in {folder}", "{count} pictures saved in {folder}", len(made),
                        folder=folder))
        return made

    def export_images_dialog(self) -> list[Path]:
        """File > Export > The pictures of the document."""
        from ..pages import export

        if self.path is None:
            return []
        chosen = self.ask_export("images")
        if chosen is None:
            return []
        options, folder = chosen
        existing = self._existing_in(folder, export.image_paths_there(folder, self.path.stem))
        if existing is None:
            return []
        try:
            made = export.export_images(self.file, folder, options["pages"], options["smallest"], self.password,
                                        self.path.stem, existing=existing)
        except export.ExportError as e:
            self.status(str(e), error=True)
            return []
        self.status_made(folder, ntr("{count} picture saved in {folder}", "{count} pictures saved in {folder}", len(made),
                        folder=folder) if made else tr("The document has no pictures (of that size)"))
        return made

    def ask_text_target(self, fmt: str = "md") -> Path | None:
        """Where to export the text, as FMT ('md' or 'txt') at first; the dialog lists the other types too."""
        filters = {"md": tr("Markdown (*.md)"), "txt": tr("Plain text (*.txt)"), "html": tr("HTML (*.html)")}
        # (el tipo pedido va primero: es el que el diálogo muestra elegido)
        order = [fmt] + [f for f in filters if f != fmt]
        name, chosen = QFileDialog.getSaveFileName(
            self, tr("Export the text"), str(Path(self.last_dir()) / f"{self.path.stem}.{fmt}"),
            ";;".join(filters[f] for f in order))
        if not name:
            return None
        target = Path(name)
        if target.suffix.lower() not in (".md", ".markdown", ".html", ".htm", ".txt"):
            ext = ".html" if "html" in chosen else ".txt" if "txt" in chosen else ".md"
            target = target.with_suffix(ext)
        return target

    def export_text_dialog(self, fmt: str = "md") -> Path | None:
        """File > Export > Text (Markdown or plain, UTF-8, FMT at first; HTML too, by the type chosen)."""
        from ..pages import export

        if self.path is None:
            return None
        target = self.ask_text_target(fmt)
        if target is None:
            return None
        try:
            count = export.export_text(self.file, target, password=self.password)
        except export.ExportError as e:
            self.status(str(e), error=True)
            return None
        self.status_made(target, tr("Saved {path}", path=target) if count else
                    tr("Saved {path}, but the document has no text (scanned pages: OCR first)", path=target),
                    error=not count)
        return target

    def ask_tables_target(self) -> Path | None:
        """Where to export the tables: a Markdown file, or (a name ending in .csv) a folder of CSV files."""
        name, chosen = QFileDialog.getSaveFileName(
            self, tr("Export the tables"), str(Path(self.last_dir()) / f"{self.path.stem}-tables.md"),
            ";;".join((tr("Markdown, all in one file (*.md)"), tr("CSV, one file for each table, in a folder (*.csv)"))))
        if not name:
            return None
        target = Path(name)
        if "csv" in chosen or target.suffix.lower() == ".csv":
            return target.with_suffix("")  # (the folder, named so)
        return target if target.suffix.lower() in (".md", ".markdown") else target.with_suffix(".md")

    def export_tables_dialog(self) -> Path | None:
        """File > Export > Tables: every table of the document (as last saved), in Markdown or as CSV files."""
        from ..pages import tables

        if self.path is None:
            return None
        target = self.ask_tables_target()
        if target is None:
            return None
        try:
            count = tables.export(self.file, target, password=self.password)
        except tables.TableError as e:
            self.status(str(e), error=True)
            return None
        self.status(ntr("{count} table exported: {path}", "{count} tables exported: {path}", count, path=target)
                    if count else tr("No table was found in the document"), error=not count)
        return target if count else None

    # ----------------------------------------------------------------- a smaller copy

    def ask_reduce(self, found):
        from PySide6.QtWidgets import QDialog

        from .reduce_dialog import ReduceDialog

        dialog = ReduceDialog(found, self)
        return dialog.options() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def save_smaller_dialog(self) -> bool:
        """File > Save a copy > Smaller: the document as saved, made smaller (see pages/reduce.py)."""
        from ..pages import reduce
        from .redact import background

        if self.path is None:
            return False
        if self.is_modified():
            # La copia se hace del archivo tal como está guardado: lo que no se guardó, antes.
            answer = ask_save(self, tr("Unsaved changes"),
                              tr("The copy is made from the file as it is saved. Save the changes first?"))
            if answer == QMessageBox.StandardButton.Cancel or \
                    answer == QMessageBox.StandardButton.Save and not self.save():
                return False
        try:
            found = reduce.where(self.path, self.password)
        except reduce.ReduceError:
            found = None
        options = self.ask_reduce(found)
        if options is None:
            return False
        target = self.ask_new_pdf(tr("Save a smaller copy"), f"{self.path.stem}-smaller.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            before, after = background.run(self, tr("Making the copy smaller…"), reduce.reduce, self.path, target,
                                           options, self.password, cancel=True, made=target)
        except reduce.ReduceError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        if after >= before:
            self.status_made(target, tr("Saved {path}: it could not be made smaller", path=target))
        else:
            self.status_made(target, tr("Saved {path}: {before} → {after} ({percent} % less)", path=target,
                           before=reduce.size_text(before), after=reduce.size_text(after),
                           percent=round(100 * (before - after) / before)))
        return True

    # ----------------------------------------------------------------- pages as pictures

    def ask_rasterize(self):
        """(options, pages) chosen in the dialog; None if cancelled."""
        from PySide6.QtWidgets import QDialog

        from .rasterize_dialog import RasterizeDialog

        dialog = RasterizeDialog(self.count, self.page, self)
        return dialog.values() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def save_rasterized_dialog(self) -> bool:
        """File > Save a copy > With pages as pictures: the pages chosen, of the document as saved, made
        pictures without text (see pages/rasterize.py); the copy is then opened in a new tab."""
        from ..pages import rasterize
        from .redact import background

        if self.path is None:
            return False
        if self.is_modified():
            # Las imágenes se hacen del archivo tal como está guardado: lo que no se guardó, antes.
            answer = ask_save(self, tr("Unsaved changes"),
                              tr("The copy is made from the file as it is saved. Save the changes first?"))
            if answer == QMessageBox.StandardButton.Cancel or \
                    answer == QMessageBox.StandardButton.Save and not self.save():
                return False
        chosen = self.ask_rasterize()
        if chosen is None:
            return False
        options, pages = chosen
        target = self.ask_new_pdf(tr("Save a copy with pages as pictures"), f"{self.path.stem}-pictures.pdf")
        if target is None or self._same_file(target):
            return False
        try:
            count = background.run(self, tr("Drawing the pages…"), rasterize.rasterize, self.path, target,
                                   options, pages, self.password, cancel=True, made=target)
        except rasterize.RasterizeError as e:
            self.status(str(e), error=True)
            return False
        except background.Cancelled:  # (Cancelar: lo escrito a medias ya se quitó)
            self.status(tr("Stopped: nothing was saved"))
            return False
        self.status_made(target, ntr("Saved {path}, with {count} page as a picture",
                        "Saved {path}, with {count} pages as pictures", count, path=target))
        # La copia se abre enseguida, en una pestaña junto a este documento.
        from .tabs import open_in_tab

        open_in_tab(target, near=self)
        return True

    # ----------------------------------------------------------------- passwords

    def protection_dialog(self) -> bool:
        """Protect the document's file with passwords, or remove its protection (see core/protection.py); the
        document is then opened again from it."""
        from ..core import protection

        if self.path is None:
            return False
        if self.is_modified():
            # La protección se pone al archivo tal como está guardado: lo que no se guardó, antes.
            answer = ask_save(self, tr("Unsaved changes"),
                              tr("The protection is put on the file as it is saved. Save the changes first?"))
            if answer != QMessageBox.StandardButton.Save or not self.save():
                return False
        key = self.password
        try:
            current = protection.read(self.path, key)
            if current.encrypted and not current.owner:
                # Abierto sin la contraseña de permisos: solo con ella se cambia la protección.
                key = self.ask_owner_password()
                if key is None:
                    return False
                current = protection.read(self.path, key)
                if not current.owner:
                    self.status(tr("That is not its permissions password"), error=True)
                    return False
        except protection.ProtectionError as e:
            self.status(str(e), error=True)
            return False
        chosen = self.ask_protection(current)
        if chosen is None:
            return False
        # The file is written over: the document is closed first, as when it is saved (Windows doesn't let a
        # file open be replaced), and shown again from it if the protection fails.
        page = self.page
        self._close_doc()
        try:
            if chosen.get("remove"):
                protection.unprotect(self.path, self.path, key)
                opening = ""
            else:
                protection.protect(self.path, self.path, password=key, **chosen)
                opening = chosen["open_password"]
        except protection.ProtectionError as e:
            self._load_work(self.file, page)
            self.refresh()
            self.status(str(e), error=True)
            return False
        # The file changed under the window: opened again, with the new password, where it was.
        self.drop_work()
        if not self.open_path(self.path, password=opening):
            return False
        self.status(tr("{file} is no longer protected", file=self.path.name) if chosen.get("remove")
                    else tr("{file} is protected", file=self.path.name))
        return True

    def ask_owner_password(self) -> str | None:
        from PySide6.QtWidgets import QInputDialog, QLineEdit

        text, ok = QInputDialog.getText(self, tr("Permissions password"),
                                        tr("Its protection can be changed only with its permissions password:"),
                                        QLineEdit.EchoMode.Password)
        return text if ok and text else None

    def ask_protection(self, current) -> dict | None:
        """The protection chosen (see ProtectDialog.result_values); None if cancelled."""
        from PySide6.QtWidgets import QDialog

        from .protect_dialog import ProtectDialog

        dialog = ProtectDialog(current, self)
        return dialog.result_values() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def _same_file(self, target: Path) -> bool:
        # resolve() sigue los enlaces simbólicos: un enlace al documento abierto también cuenta como él.
        if target.resolve() == self.path.resolve():
            self.status(tr("Choose another name: the document stays open"), error=True)
            return True
        return False

    def save_flattened_dialog(self) -> bool:
        """File > Save a copy > With annotations flattened: the dialog of flattening, a copy chosen."""
        return self.flatten_dialog(copy=True)

    def ask_flatten(self, candidates: list[int], copy: bool):
        from .flatten_dialog import ask_flatten

        return ask_flatten(self, self.annotations, candidates, self.selected, copy)

    def flatten_dialog(self, copy: bool = False) -> bool:
        """Flatten annotations (all, those selected or those of some kinds, with their comments written beside
        them or not), in the document itself, as a change Undo takes back, or in a copy: see annotate/flatten.py."""
        from ..annotate import flatten

        if self.path is None:
            return False
        # Lo que se está escribiendo en la página y en el campo de comentario entra también.
        self.canvas.commit_text()
        self.keep_comment()
        # (never the redaction boxes: flattened, a box would only cover what is still in the file)
        candidates = [i for i, a in enumerate(self.annotations) if a.kind not in (annots.OTHER, "redact")]
        if not candidates:
            self.status(tr("There are no annotations to flatten"), error=True)
            return False
        choice = self.ask_flatten(candidates, copy)
        if choice is None or not choice.chosen:
            return False
        if choice.copy:
            target = self._ask_target(tr("Save a flattened copy"), "-flattened")
            if target is None or self._same_file(target):
                return False
            # En la copia, sin los recuadros de censura (unmarked); los índices elegidos, en esa lista.
            kept = [i for i, a in enumerate(self.annotations) if a.kind != "redact"]
            listing = [self.annotations[i] for i in kept]
            chosen = [kept.index(i) for i in choice.chosen]
            try:
                count = flatten.flatten(self.file, listing, chosen, target, self.password, choice.comments)
            except AnnotateError as e:
                self.status(str(e), error=True)
                return False
            self.status_made(target, tr("Saved {path}", path=target) + " — "
                        + ntr("{count} annotation flattened", "{count} annotations flattened", count))
            return True
        # In the document itself: a change of the document, on a working copy, as a step of the history.
        if not self.press_ok(tr("Flattening the annotations")):
            return False
        before = self._state()
        target = self._new_work()
        try:
            count = flatten.flatten(self.file, self.annotations, choice.chosen, target, self.password,
                                    choice.comments)
        except AnnotateError as e:
            self.status(str(e), error=True)
            return False
        found = self._load_work(target, self.page)
        if found is None:
            return False
        self._step(before, found, ntr("{count} annotation flattened", "{count} annotations flattened", count),
                   self.page)
        return True

    def save_without_dialog(self) -> bool:
        if self.path is None:
            return False
        target = self._ask_target(tr("Save a copy without annotations"), "-clean")
        if target is None or self._same_file(target):
            return False
        try:
            # Aquí no se llama a commit_text: el texto a medio escribir no importa en una copia sin anotaciones.
            count = exchange.save_without(self.file, target, self.password)
        except AnnotateError as e:
            self.status(str(e), error=True)
            return False
        self.status_made(target, tr("Saved {path}", path=target) + " — "
                    + ntr("{count} annotation taken out", "{count} annotations taken out", count))
        return True

    def save_standard_dialog(self, standard: str) -> bool:
        """Save a copy with the annotations as STANDARD ('a-2b', 'x-4'...), made by pdf2iso."""
        if self.path is None:
            return False
        # pdf2iso is an external script (it calls Ghostscript); without it there is nothing to do.
        if not conform.available():
            self.warn(conform.label(standard), tr("{command} is not installed (or not where Settings say)",
                                                  command=conform.COMMAND))
            return False
        target = self._ask_target(tr("Save a copy as {standard}", standard=conform.label(standard)),
                                  "-pdfx" if standard.startswith("x") else "-pdfa")
        if target is None or self._same_file(target):
            return False
        return self.save_standard(target, standard)

    def save_standard(self, target: Path, standard: str, flatten: set[str] = frozenset()) -> bool:
        """Write TARGET: a copy with the annotations (those of the kinds FLATTEN, made part of the
        pages), made STANDARD by pdf2iso. If Ghostscript leaves out annotations of some kinds,
        offer to do it again with those flattened."""
        self.canvas.commit_text()
        self.keep_comment()
        # El archivo intermedio va en la carpeta de destino, no en /tmp: así está en el mismo disco y
        # pdf2iso puede leerlo aunque /tmp sea pequeño o esté aislado.
        fd, tmp = tempfile.mkstemp(suffix=".pdf", dir=target.parent)
        os.close(fd)
        tmp = Path(tmp)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self.status(tr("Making {standard} with {command}…", standard=conform.label(standard),
                       command=conform.COMMAND))
        # Let the status line and the wait cursor be drawn before the long conversion starts.
        QApplication.processEvents()
        try:
            if flatten:
                exchange.save_partly_flattened(self.file, self.annotations, tmp, self.password, set(flatten))
            else:
                annots.write(self.file, self.annotations, tmp, self.password)
            check = conform.convert(tmp, target, standard, self.password)
            # Se comprueba en la copia hecha qué anotaciones se perdieron: Ghostscript descarta en silencio
            # algunos tipos al hacer PDF/A o PDF/X.
            kept = [a for a in self.annotations if a.kind not in flatten]
            lost = exchange.kinds_lost(kept, target)
        except (AnnotateError, conform.ConformError) as e:
            QApplication.restoreOverrideCursor()
            self.status("", error=False)
            self.warn(conform.label(standard), tr("The copy could not be made {standard}:\n\n{error}",
                                                  standard=conform.label(standard), error=e))
            return False
        finally:
            # The intermediate file goes away in every case, also after an error.
            tmp.unlink(missing_ok=True)
        QApplication.restoreOverrideCursor()
        if lost:
            from .window import tool_name

            names = ", ".join(f"{tool_name(kind).lower()} ({count})" for kind, count in lost.items())
            if self.ask_flatten_lost(conform.label(standard), names):
                # Ghostscript reads clouds as polygons, so a lost polygon may be a cloud: both are flattened.
                kinds = set(lost) | ({"cloud"} if "polygon" in lost else set())
                # Se repite todo con esos tipos aplanados; como cada vuelta aplana más tipos, termina.
                return self.save_standard(target, standard, set(flatten) | kinds)
        message = tr("Saved {path} as {standard}", path=target, standard=conform.label(standard))
        if check:
            message += f" ({check})"
        if flatten:
            message += " — " + tr("some annotations were made part of the pages")
        elif lost:
            message += " — " + ntr("{count} annotation was left out", "{count} annotations were left out",
                                   sum(lost.values()))
        # PDF/A and PDF/X forbid encryption, so the password is dropped from the copy.
        if self.password:
            message += " — " + tr("PDF/A and PDF/X can't be protected: the copy has no password")
        self.status(message)
        return True

    def save_searchable_dialog(self) -> bool:
        """Save a copy in which the text of the scanned pages is read (OCR), and offer to open it."""
        if self.path is None:
            return False
        from ..annotate import ocr

        if not ocr.available():
            self.warn(tr("Searchable (OCR)"), tr("Tesseract is not installed: there is no OCR"))
            return False
        # Solo tiene sentido si alguna página es una imagen sin texto.
        if not any(ocr.scanned(page) for page in self.doc):
            self.status(tr("No page of this document is a scan without text"), error=True)
            return False
        target = self._ask_target(tr("Save a searchable copy"), "-ocr")
        if target is None or self._same_file(target):
            return False
        return self.save_searchable(target)

    def save_searchable(self, target: Path) -> bool:
        from PySide6.QtWidgets import QProgressDialog

        from ..annotate import ocr

        self.canvas.commit_text()
        self.keep_comment()
        progress = QProgressDialog(tr("Reading the scanned pages…"), tr("Stop"), 0, 1, self)
        # Window-modal: the document cannot be changed while its pages are being read.
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(500)

        # Llamada por ocr.save_searchable tras cada página; devolver False detiene la lectura.
        def step(done: int, of: int) -> bool:
            progress.setMaximum(of)
            progress.setValue(done)
            progress.setLabelText(tr("Reading page {done} of {of}…", done=done + 1, of=of))
            QApplication.processEvents()
            return not progress.wasCanceled()

        try:
            from ..core import config

            # (las páginas de lado, giradas antes si Configuración > OCR lo pide)
            pages, words = ocr.save_searchable(self.file, self.unmarked(), target, self.password,
                                               self.prefs.ocr_language, step, rotate=bool(config.get("ocr_rotate")))
        except AnnotateError as e:
            self.status(str(e), error=True)
            return False
        finally:
            progress.close()
        self.status_made(target, tr("Saved {path}", path=target) + " — "
                    + ntr("{count} page read", "{count} pages read", pages) + ", "
                    + ntr("{count} word", "{count} words", words))
        if self.ask_open_copy(target):
            self.open_made(target)  # (in a new tab: the document here stays as it is)
        return True

    def ask_open_copy(self, target: Path) -> bool:
        return QMessageBox.question(self, tr("Searchable (OCR)"),
                                    tr("Open {name}, to mark its text?", name=target.name)) \
            == QMessageBox.StandardButton.Yes

    def compare_dialog(self) -> bool:
        if self.doc is None:
            return False
        name, _ = QFileDialog.getOpenFileName(self, tr("Compare with another version"), self.last_dir(),
                                              tr("PDF files (*.pdf)"))
        return self.compare_with(Path(name)) if name else False

    # Naranja: palabras cambiadas; rojo: solo aquí; azul: faltan aquí (están en la otra versión).
    COMPARE_COLORS = {"changed": "#ffb74d", "only_here": "#ef9a9a", "only_there": "#1e88e5"}

    def open_other(self, other: Path):
        """Another PDF, OTHER, opened (its password asked for while it is wrong); None if it can't be, or the
        user cancelled."""
        # Se prueba sin contraseña y se pide una mientras sea incorrecta; None es que el usuario canceló.
        password = ""
        while True:
            try:
                return annots.open_pdf(other, password)
            except PasswordError:
                password = self.ask_password(other, again=bool(password))
                if password is None:
                    return None
            except AnnotateError as e:
                self.status(str(e), error=True)
                return None

    def visual_compare_dialog(self):
        """File > Compare > Compare visually: another PDF chosen, and the two shown page by page, with what
        differs (see visualcompare.py)."""
        if self.doc is None or self.path is None:
            return None
        name, _ = QFileDialog.getOpenFileName(self, tr("Compare visually with"), self.last_dir(),
                                              tr("PDF files (*.pdf)"))
        return self.visual_compare(Path(name)) if name else None

    def visual_compare(self, other: Path):
        from .visualcompare import VisualCompare

        there = self.open_other(other)
        if there is None:
            return None
        try:
            here = annots.open_pdf(self.path, self.password or "")
        except AnnotateError as e:
            there.close()
            self.status(str(e), error=True)
            return None
        view = VisualCompare(self, here, there, self.path.name, other.name)
        view.show()
        return view

    def compare_with(self, other: Path) -> bool:
        """Mark on this document what differs from OTHER (another version of its text): words changed
        (with the other version's in the comment), words only here, and where words of the other are
        missing (an insert-text mark, with them); all tagged with the other's name, so that the list
        shows them alone, and one undo takes them back."""
        from ..annotate import compare

        there = self.open_other(other)
        if there is None:
            return False
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            found = compare.differences(self.doc, there)
            # Sin texto en alguno de los dos, 'sin diferencias' sería engañoso: se avisa aparte.
            empty = not compare.words(self.doc) or not compare.words(there)
        finally:
            there.close()
            QApplication.restoreOverrideCursor()
        if empty:
            self.status(tr("One of the two has no text to compare (a scan? Save a searchable copy first)"),
                        error=True)
            return False
        if not found:
            self.status(tr("No difference: the words of {name} are those of this document", name=other.name))
            return True
        # Una sola etiqueta con el nombre del otro archivo, para filtrarlas en la lista o borrarlas juntas.
        tag = tr("Compared with {name}", name=other.name)
        w, h = annots.CARET_SIZE
        new = []
        for d in found:
            color = self.COMPARE_COLORS[d.kind]
            if d.kind == "only_there":
                # The caret goes at the bottom right corner of the word before the gap, where the missing words go.
                x, y = d.rects[0][2], d.rects[0][3]
                a = self.new_annotation("caret", d.page, (x - w / 2, y - h / 2, x + w / 2, y + h / 2))
                text = tr("In {name}, here: {words}", name=other.name, words=d.there)
            else:
                a = self.new_annotation("highlight", d.page, annots.union(list(d.rects)), quads=d.rects)
                text = (tr("In {name}: {words}", name=other.name, words=d.there) if d.kind == "changed"
                        else tr("Not in {name}", name=other.name))
            new.append(dataclasses.replace(a, color=color, contents=text, tags=(tag,), layer=self.layer))
        # A single change: one undo takes back all the marks of the comparison.
        self.change(self.annotations + new, [])
        self.status(ntr("{count} difference marked, tagged “{tag}”", "{count} differences marked, tagged “{tag}”",
                        len(new), tag=tag))
        return True

    def ask_flatten_lost(self, standard: str, names: str) -> bool:
        """Whether to make part of the pages the annotations (NAMES: their kinds and how many) that
        Ghostscript could not keep in STANDARD."""
        box = QMessageBox(QMessageBox.Icon.Warning, standard,
                          tr("Ghostscript could not keep these annotations in {standard}, and left them out: "
                             "{kinds}.\n\nThey can be made part of the pages instead: they will be seen and "
                             "printed, but no longer edited. The other annotations stay as they are.",
                             standard=standard, kinds=names), QMessageBox.StandardButton.NoButton, self)
        flatten = box.addButton(tr("Make them part of the pages"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Leave them out"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(flatten)
        box.exec()
        return box.clickedButton() is flatten

    def print_area_dialog(self, page: int, rect) -> bool:
        """Print only RECT of PAGE (the menu of an area framed with Picture of an area), fitted to the paper."""
        from .printing import print_area

        if self.path is None:
            return False
        self.canvas.commit_text()
        self.keep_comment()
        try:
            chosen = [self.annotations[i] for i in self.shown() if self.annotations[i].kind != "redact"]
            done = print_area(self, self.file, chosen, self.password, page, rect)
        except (AnnotateError, RuntimeError, ValueError) as e:
            self.status(str(e), error=True)
            return False
        if done:
            self.status(tr("Sent to the printer"))
        return done

    def print_dialog(self) -> bool:
        if self.path is None:
            return False
        from .printing import print_document

        self.canvas.commit_text()
        self.keep_comment()
        try:
            # Se imprimen las anotaciones que dejan ver los filtros, pero no los recuadros de censura sin
            # aplicar: en papel parecerían una censura hecha, y el texto seguiría en el archivo.
            chosen = [self.annotations[i] for i in self.shown() if self.annotations[i].kind != "redact"]
            done = print_document(self, self.file, chosen, self.password, self.page, with_them=True)
        except (AnnotateError, RuntimeError, ValueError) as e:
            self.status(str(e), error=True)
            return False
        if done:
            self.status(tr("Sent to the printer"))
        return done

    def export_dialog(self, kind: str) -> bool:
        """Export the annotations the list shows (all, if nothing is filtered) as KIND: 'json',
        'md', 'csv', 'xfdf', 'skim' (Skim's notes), or 'pdf' (a summary of the comments)."""
        if self.doc is None:
            return False
        self.canvas.commit_text()
        self.keep_comment()
        chosen = [self.annotations[i] for i in self._rows]
        # Exports follow the list: what is filtered out there is not exported.
        if self.f_kind.currentData() != annots.OTHER:  # (links and the like, only if the list shows only them)
            chosen = [a for a in chosen if a.kind != annots.OTHER]
        # El aparato crítico solo reúne las anotaciones con una entrada de crítica textual.
        if kind in ("apparatus", "apparatus-doc"):
            chosen = [a for a in chosen if a.critical]
        if not chosen:
            self.status(tr("There are no annotations to export"), error=True)
            return False
        if kind in ("report-doc", "apparatus-doc"):  # (en Markdown, convertido por Pandoc)
            return self._export_annotations_document(kind, chosen)
        target = self._ask_target(tr("Export the annotations"),
                                  # (Skim busca book.skim junto a book.pdf: el mismo nombre, sin más)
                                  {"pdf": "-summary", "apparatus": "-apparatus", "skim": ""}.get(kind, "-annotations"),
                                  "md" if kind == "apparatus" else kind)
        if target is None:
            return False
        # Only the PDF summary could overwrite the document itself; the other formats have other extensions.
        if kind == "pdf" and self._same_file(target):
            return False
        try:
            if kind == "json":
                exchange.export_json(self.doc, self.file, chosen, target)
            elif kind == "csv":
                exchange.export_csv(self.doc, chosen, target, colors.color_meaning)
            elif kind == "xfdf":
                exchange.export_xfdf(self.doc, self.file, chosen, target)
            elif kind == "skim":
                from ..annotate import skim

                written = skim.export_skim(self.doc, chosen, target)
                left = len(chosen) - written
                self.status(ntr("{count} annotation exported to {path}", "{count} annotations exported to {path}",
                                written, path=target)
                            + (" — " + ntr("{count} has no kind in Skim, and was left out",
                                           "{count} have no kind in Skim, and were left out", left)
                               if left else ""))
                return True
            elif kind == "apparatus":
                exchange.export_apparatus(self.doc, self.file, chosen, target)
            elif kind == "pdf":
                exchange.save_summary(self.file, chosen, target, self.password, color_name)
            else:  # (el informe: en Markdown, o en texto plano con KIND 'txt')
                exchange.export_markdown(self.doc, self.file, chosen, target, color_name, plain=kind == "txt")
        except (OSError, AnnotateError) as e:
            self.status(tr("{path} cannot be written: {error}", path=target, error=e), error=True)
            return False
        self.status(ntr("{count} annotation exported to {path}", "{count} annotations exported to {path}",
                        len(chosen), path=target))
        return True

    # ----------------------------------------------------------------- documents, through Pandoc

    def ask_document_target(self, title: str, name: str) -> Path | None:
        """Where to write a document that Pandoc makes (Word at first; the format by the type chosen, or by the
        extension written)."""
        from ..core import pandoc

        filters = [tr(shown) for _, shown in pandoc.OUTPUTS.values()]
        path, chosen = QFileDialog.getSaveFileName(self, title, str(Path(self.last_dir()) / f"{name}.docx"),
                                                   ";;".join(filters))
        if not path:
            return None
        target = Path(path)
        if target.suffix.lower().lstrip(".") not in pandoc.OUTPUTS:
            ext = next((e for e, (_, shown) in pandoc.OUTPUTS.items() if tr(shown) == chosen), "docx")
            target = target.with_name(target.name + f".{ext}")
        return target

    def _export_annotations_document(self, kind: str, chosen: list) -> bool:
        """The report of the annotations CHOSEN (KIND 'report-doc') or their critical apparatus
        ('apparatus-doc') as a document made by Pandoc."""
        from ..core import pandoc
        from .redact import background

        apparatus = kind == "apparatus-doc"
        target = self.ask_document_target(tr("Export the annotations"),
                                          self.path.stem + ("-apparatus" if apparatus else "-annotations"))
        if target is None:
            return False
        text = exchange.apparatus(self.doc, self.file, chosen) if apparatus else \
            exchange.report(self.doc, self.file, chosen, color_name)
        try:
            background.run(self, tr("Making the document…"), pandoc.from_markdown, text, target, thread=True)
        except pandoc.PandocError as e:
            self.status(str(e), error=True)
            return False
        count = sum(1 for a in chosen if a.critical) if apparatus else len(chosen)
        self.status(ntr("{count} annotation exported to {path}", "{count} annotations exported to {path}",
                        count, path=target))
        return True

    def export_document_dialog(self) -> Path | None:
        """File > Export > Text as a document: the text of the pages (headings, lists, pictures) as Markdown,
        made a Word, ODT, EPUB, HTML or LaTeX document by Pandoc."""
        from ..core import pandoc
        from ..pages import export
        from .redact import background

        if self.path is None:
            return None
        target = self.ask_document_target(tr("Export the text as a document"), self.path.stem)
        if target is None:
            return None
        title = (self.doc.metadata or {}).get("title") or ""
        try:
            with tempfile.TemporaryDirectory(prefix="py-pdftools-text-") as tmp:
                background.run(self, tr("Making the document…"), _text_document, self.file, target,
                               self.password, Path(tmp), title, thread=True)
        except (export.ExportError, pandoc.PandocError, OSError) as e:
            self.status(str(e), error=True)
            return None
        self.status_made(target, tr("Saved {path}", path=target))
        return target

    def ask_document_source(self) -> Path | None:
        from ..core import pandoc

        patterns = " ".join(f"*.{ext}" for ext in pandoc.INPUTS)
        name, _ = QFileDialog.getOpenFileName(self, tr("New PDF from a document"), self.last_dir(),
                                              tr("Documents ({patterns})", patterns=patterns) + ";;"
                                              + tr("All files (*)"))
        return Path(name) if name else None

    def from_document_dialog(self, source: Path | None = None):
        """File > New > PDF from a document: the document chosen (or SOURCE, one opened, as with Open with)
        made a PDF by Pandoc, and opened. Returns its window."""
        from ..core import pandoc
        from .redact import background

        source = source or self.ask_document_source()
        if source is None:
            return None
        if not pandoc.available():
            self.status(tr("{path} is made a PDF by {command}, which is not installed", path=source.name,
                           command=pandoc.COMMAND), error=True)
            return None
        if pandoc.input_kind(source) is None:
            self.status(tr("{path}: not a kind of document {command} can read", path=source.name,
                           command=pandoc.COMMAND), error=True)
            return None
        # (en la carpeta del documento, al principio: el PDF junto a su original; el diálogo deja elegir otra)
        target = self.ask_new_pdf(tr("New PDF from a document"), str(source.parent / f"{source.stem}.pdf"))
        if target is None or self.path is not None and self._same_file(target) or target == source:
            return None
        try:
            maker = background.run(self, tr("Making the PDF…"), pandoc.to_pdf, source, target, thread=True)
        except pandoc.PandocError as e:
            self.status(str(e), error=True)
            return None
        made = self.open_made(target)
        if made is not None:
            made.status_made(target, tr("Saved {path}", path=target) + f" ({pandoc.COMMAND}, {maker})")
        return made

    def import_dialog(self, kind: str) -> bool:
        """Bring in annotations from a JSON file (KIND 'json'), an XFDF file ('xfdf'), Skim's notes ('skim') or
        another PDF ('pdf')."""
        if self.doc is None:
            return False
        filters = {"json": tr("Annotations (*.json)"), "xfdf": tr("XFDF files (*.xfdf)"),
                   "skim": tr("Notes of Skim (*.skim)"), "pdf": tr("PDF files (*.pdf)")}[kind]
        name, _ = QFileDialog.getOpenFileName(self, tr("Import annotations"), self.last_dir(), filters)
        if not name:
            return False
        return self.import_from(Path(name), kind)

    def import_from(self, source: Path, kind: str) -> bool:
        try:
            if kind == "json":
                found = exchange.import_json(source)
            elif kind == "xfdf":
                found = exchange.import_xfdf(self.doc, source)
            elif kind == "skim":
                from ..annotate import skim

                found = skim.import_skim(self.doc, source)
            else:
                password = ""
                while True:
                    try:
                        found = exchange.import_pdf(source, password)
                        break
                    except PasswordError:
                        password = self.ask_password(source, again=bool(password))
                        if password is None:
                            # Al cancelar se relanza PasswordError, que es un AnnotateError:
                            # lo recoge el except de fuera.
                            raise
        except AnnotateError as e:
            self.status(str(e), error=True)
            return False
        # Las anotaciones de páginas que este documento no tiene se descartan sin aviso.
        found = [a for a in found if 0 <= a.page < self.count]
        # merged() quita las que ya están en el mismo sitio, así que importar dos veces no las duplica.
        new = exchange.merged(self.annotations, found)
        if new:
            # The imported annotations become the selection, so they can be seen and moved at once.
            self.change(self.annotations + new, list(range(len(self.annotations), len(self.annotations) + len(new))))
        self.status(ntr("{count} annotation imported", "{count} annotations imported", len(new))
                    + (" — " + ntr("{count} was here already", "{count} were here already", len(found) - len(new))
                       if len(found) > len(new) else ""))
        return True


def _text_document(source: Path, target: Path, password: str, pictures: Path, title: str) -> None:
    """(In the background.) The text of SOURCE, with its pictures (written in the folder PICTURES), made the
    document TARGET by Pandoc."""
    from ..core import pandoc
    from ..pages import export

    text = export.markdown(source, password=password, pictures=pictures)
    pandoc.from_markdown(text, target, title=title, resources=pictures)
