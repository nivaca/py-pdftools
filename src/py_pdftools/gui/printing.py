"""Printing the document with its annotations (or without them): each page is
rendered at the printer's resolution and drawn on a sheet, fitted to it."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter, QTransform
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLineEdit, QPushButton, QWidget

from ..annotate import annots
from ..annotate.annots import Annotation
from ..core.interface import tr

# A 300 ppp el texto ya sale nítido en casi cualquier impresora; más solo engorda el trabajo enviado.
MAX_DPI = 300  # (more only makes the job heavier)


def printable(source: Path, annotations: list[Annotation], password: str = "", with_them: bool = True
              ) -> pymupdf.Document:
    """SOURCE with ANNOTATIONS made part of its pages (or with none, if not WITH_THEM), in memory."""
    doc = annots.open_pdf(source, password)
    # Las anotaciones de la ventana se escriben en una copia en memoria; el archivo en disco no se toca.
    if with_them:
        annots.apply(doc, annotations)
    else:
        annots.remove_editable(doc)
    # bake() turns annotations and form fields into page content, so get_pixmap draws them all.
    doc.bake(annots=True, widgets=True)
    return doc


class PrintOptions(QWidget):
    """The tab of the print dialog with this program's own options (as Okular's PDF Options): the annotations or
    not, the pages fitted to the sheet or at their size, and landscape pages turned to fill a portrait sheet."""

    def __init__(self, kept: dict, chosen: int = 0):
        super().__init__()
        self.setWindowTitle(tr("Options of py-pdftools"))
        form = QFormLayout(self)
        self.annotations = QCheckBox(tr("Print the annotations"))
        self.annotations.setChecked(kept.get("annotations", True))
        self.scale = QComboBox()
        self.scale.addItem(tr("Fit to the sheet"), "fit")
        self.scale.addItem(tr("Actual size"), "actual")
        self.scale.setCurrentIndex(max(0, self.scale.findData(kept.get("scale", "fit"))))
        self.scale.setToolTip(tr("Actual size prints the page as large as it is: for forms, and for measuring"))
        self.turn = QCheckBox(tr("Turn landscape pages to fill the sheet"))
        self.turn.setChecked(kept.get("turn", True))
        # Páginas sueltas y rangos ("1-3, 7"), que el diálogo de Qt no admite: mandan sobre su rango
        self.pages = QLineEdit()
        self.pages.setPlaceholderText(tr("e.g. 1-3, 7 (empty: as in the first tab)"))
        self.pages.setToolTip(tr("Pages and ranges, separated by commas; also odd, even, last"))
        # (las elegidas en las miniaturas, cuando hay más de una)
        self.only_chosen = QCheckBox(tr("The pages chosen ({count})", count=chosen))
        self.only_chosen.setVisible(chosen > 1)
        self.only_chosen.toggled.connect(lambda on: self.pages.setEnabled(not on))
        self.preview = QPushButton(tr("Preview…"))
        self.preview.setToolTip(tr("The sheets as they will be printed, with these options"))
        form.addRow(self.annotations)
        form.addRow(tr("Size:"), self.scale)
        form.addRow(self.turn)
        form.addRow(tr("Pages:"), self.pages)
        form.addRow(self.only_chosen)
        form.addRow(self.preview)

    def values(self) -> dict:
        return {"annotations": self.annotations.isChecked(), "scale": self.scale.currentData(),
                "turn": self.turn.isChecked()}


def chosen_numbers(printer: QPrinter, options: PrintOptions, count: int, page: int, chosen: list[int]
                   ) -> list[int]:
    """The pages to print (from 0): those chosen, if ticked; else those written in Pages; else the range of the
    dialog's first tab. A page written that isn't in the document raises PageError."""
    from ..core.pagesel import parse_pages

    if chosen and options.only_chosen.isChecked():
        return [n for n in chosen if 0 <= n < count]
    if options.pages.text().strip():
        return parse_pages(options.pages.text(), count, keep_order=True)
    if printer.printRange() == QPrinter.PrintRange.PageRange:
        # El diálogo cuenta las páginas desde 1; aquí se pasan a índices desde 0, sin salir del documento.
        return list(range(max(printer.fromPage() - 1, 0), min(printer.toPage(), count)))
    if printer.printRange() == QPrinter.PrintRange.CurrentPage:
        return [page]
    return list(range(count))


def preview(parent, printer: QPrinter, make_doc, numbers, options: PrintOptions) -> None:
    """The sheets drawn as they will be printed, in Qt's preview (MAKE_DOC gives the document with or without
    the annotations; NUMBERS, the pages from it)."""
    chosen = options.values()
    doc = make_doc(chosen["annotations"])
    try:
        pages = numbers(doc.page_count)
        dialog = QPrintPreviewDialog(printer, parent)
        dialog.setWindowTitle(tr("Print preview"))
        dialog.paintRequested.connect(lambda p: render(p, doc, pages, actual=chosen["scale"] == "actual",
                                                       turn=chosen["turn"]))
        dialog.exec()
        dialog.deleteLater()
    finally:
        doc.close()


def _kept(settings) -> dict:
    import json

    try:
        found = json.loads(str(settings.value("printing", "{}"))) if settings is not None else {}
    except ValueError:
        found = {}
    return found if isinstance(found, dict) else {}


def _printer(settings, kept: dict) -> QPrinter:
    """A printer with the settings of the last time (as Evince keeps them): the printer, colour, both sides."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    if kept.get("printer"):
        printer.setPrinterName(kept["printer"])
    if "color" in kept:
        printer.setColorMode(QPrinter.ColorMode.Color if kept["color"] else QPrinter.ColorMode.GrayScale)
    if "duplex" in kept:
        try:
            printer.setDuplex(QPrinter.DuplexMode(kept["duplex"]))
        except ValueError:
            pass
    return printer


def _keep(settings, printer: QPrinter, options: dict) -> None:
    import json

    if settings is None:
        return
    settings.setValue("printing", json.dumps({
        **options, "printer": printer.printerName(), "color": printer.colorMode() == QPrinter.ColorMode.Color,
        "duplex": printer.duplex().value}))


def print_document(parent, source: Path, annotations: list[Annotation], password: str = "", page: int = 0,
                   with_them: bool = True, chosen: list[int] | None = None) -> bool:
    """Ask for a printer and the pages, and print (CHOSEN: the pages chosen, from 0, offered as a choice).
    Returns whether it was printed."""
    settings = getattr(parent, "settings", None)
    kept = _kept(settings)
    printer = _printer(settings, kept)
    printer.setDocName(source.name)
    # The document is not open yet, so the page count is unknown: the range is left wide open and
    # print_document clips it to the real number of pages.
    printer.setFromTo(1, 1)
    dialog = QPrintDialog(printer, parent)
    dialog.setWindowTitle(tr("Print"))
    dialog.setOption(QPrintDialog.PrintDialogOption.PrintPageRange, True)
    dialog.setOption(QPrintDialog.PrintDialogOption.PrintCurrentPage, True)
    dialog.setMinMax(1, 999999)
    chosen = list(chosen or [])
    options = PrintOptions(kept if with_them else {**kept, "annotations": False}, len(chosen))
    dialog.setOptionTabs([options])

    def numbers(count: int) -> list[int]:
        # (en la vista previa, el rango de la primera pestaña aún no está en la impresora: todas, o lo escrito)
        if options.pages.text().strip() or (chosen and options.only_chosen.isChecked()):
            return chosen_numbers(printer, options, count, page, chosen)
        return list(range(count))

    def show_preview():
        from ..core.pagesel import PageError

        try:
            preview(dialog, printer, lambda them: printable(source, annotations, password, them), numbers,
                    options)
        except PageError as e:
            options.pages.setFocus()
            options.pages.setToolTip(str(e))

    options.preview.clicked.connect(show_preview)
    if dialog.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    values = options.values()
    _keep(settings, printer, values)
    doc = printable(source, annotations, password, values["annotations"])
    try:
        numbers = chosen_numbers(printer, options, doc.page_count, page, chosen)
        return render(printer, doc, numbers, actual=values["scale"] == "actual", turn=values["turn"])
    finally:
        doc.close()


AREA_DPI = 1200  # (an area framed, fitted to the paper, is drawn at most at this resolution)


def print_area(parent, source: Path, annotations: list[Annotation], password: str, page: int, rect,
               with_them: bool = True) -> bool:
    """Ask for a printer, and print only RECT of PAGE (in points of the page as shown), fitted to the paper, as
    SumatraPDF prints a selection: a table, a figure, a column of a large page."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setDocName(source.name)
    dialog = QPrintDialog(printer, parent)
    dialog.setWindowTitle(tr("Print the area"))
    if dialog.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    doc = printable(source, annotations, password, with_them)
    try:
        return render(printer, doc, [page], clip=tuple(rect))
    finally:
        doc.close()


def render(printer, doc: pymupdf.Document, numbers: list[int], clip: tuple | None = None, actual: bool = False,
           turn: bool = False) -> bool:
    """Draw pages NUMBERS of DOC on PRINTER (any QPagedPaintDevice: a QPdfWriter too), one on each sheet; only
    CLIP of them (points of the page as shown), if given, at the resolution that fills the sheet. ACTUAL: at
    their size, not fitted; TURN: a page lying across on a sheet standing (or the other way) turned to fill it."""
    painter = QPainter()
    if not painter.begin(printer):
        return False
    try:
        # Se renderiza a la resolución de la impresora, con un tope: una impresora de 1200 ppp no gana nada.
        dpi = min(printer.resolution(), MAX_DPI)
        for i, n in enumerate(numbers):
            if i:
                printer.newPage()
            # Sin .copy(): pix sigue vivo hasta que drawImage termina en esta misma vuelta.
            if clip is not None:
                # Una zona, a la resolución que llena la hoja (agrandada), con un tope
                area = painter.viewport()
                width, height = max(clip[2] - clip[0], 1), max(clip[3] - clip[1], 1)
                fit = min(area.width() / (width / 72 * dpi), area.height() / (height / 72 * dpi))
                pix = doc[n].get_pixmap(dpi=int(min(dpi * max(fit, 1), AREA_DPI)), alpha=False,
                                        clip=pymupdf.Rect(clip))
            else:
                pix = doc[n].get_pixmap(dpi=dpi, alpha=False)
            image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
            area = painter.viewport()
            # Una página apaisada en una hoja vertical (o al revés), girada para llenarla
            if turn and clip is None and (image.width() > image.height()) != (area.width() > area.height()):
                image = image.transformed(QTransform().rotate(90))
            # Ajustada a la hoja, o a su tamaño (los píxeles a DPI, en los puntos de la impresora)
            if actual and clip is None:
                scale = printer.resolution() / dpi
            else:
                scale = min(area.width() / image.width(), area.height() / image.height())
            w, h = image.width() * scale, image.height() * scale
            # La página se centra en la hoja, con sus proporciones.
            painter.drawImage(QRectF((area.width() - w) / 2, (area.height() - h) / 2, w, h), image)
    finally:
        painter.end()
    return True
