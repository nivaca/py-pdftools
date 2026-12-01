"""Las páginas como imágenes para otros programas: la herramienta Imagen de una zona (un marco arrastrado sobre
una página, copiado al portapapeles como imagen, guardado como PNG o JPEG, o su texto copiado), y, en el menú de
la página, la imagen bajo el puntero (copiada o guardada tal como está guardada en el PDF) y la dirección del
enlace bajo él. La zona se dibuja con las anotaciones como están ahora, aunque no se hayan guardado. Las ideas
son de Okular (su selección de una zona), Skim, Xournal++, PDFCraft y Evince (copiar la imagen, la dirección de
un enlace)."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu

from ..annotate import annots
from ..core.interface import tr

DPI = 300  # (the resolution of a picture of an area: enough to print it, or for a slide)


def to_qimage(pix: pymupdf.Pixmap) -> QImage:
    """PIX (RGB, without alpha) as a QImage of its own."""
    return QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()


class PicturesMixin:
    """(Mixed into MainWindow: it uses its attributes.)"""

    # ----------------------------------------------------------------- the picture of an area

    def area_image(self, page: int, rect, dpi: int = DPI) -> QImage | None:
        """RECT (x0, y0, x1, y1, in points of PAGE as shown) as a picture at DPI, with the annotations as they
        are now (the document as last saved, with those of the window written in a copy in memory)."""
        if self.doc is None or not 0 <= page < self.count:
            return None
        try:
            doc = annots.open_pdf(self.file, self.password)
        except (annots.AnnotateError, RuntimeError, ValueError):
            return None
        try:
            # (las anotaciones de ahora, sin guardar todavía: la copia en memoria se tira al terminar)
            annots.apply(doc, list(self.annotations))
            clip = pymupdf.Rect(*rect) & doc[page].rect
            if clip.is_empty:
                return None
            return to_qimage(doc[page].get_pixmap(clip=clip, dpi=dpi, alpha=False))
        except (RuntimeError, ValueError):
            return None
        finally:
            doc.close()

    def area_menu(self, page: int, rect, where):
        """The menu of an area framed with the tool Picture of an area: copy it as a picture, save it, or copy
        its text."""
        menu = QMenu(self)
        menu.addAction(tr("Copy as a picture"), lambda: self.copy_area(page, rect))
        menu.addAction(tr("Save as a picture…"), lambda: self.save_area(page, rect))
        text = self.area_text(page, rect)
        act = menu.addAction(tr("Copy the text in it"), lambda: QApplication.clipboard().setText(text))
        act.setEnabled(bool(text))
        # (la tabla de la zona: su texto por columnas y una tabla HTML, para una hoja de cálculo o un procesador)
        menu.addAction(tr("Copy the table in it"), lambda: self.copy_table(page, rect))
        # (una ventana pequeña con la zona, a la vista mientras se lee otra parte: snapshots.py)
        menu.addAction(tr("Keep it in sight (snapshot)"), lambda: self.take_snapshot(page, rect))
        # (solo la zona, en la hoja entera: una tabla, una figura, una columna de una página grande)
        menu.addAction(tr("Print this area…"), lambda: self.print_area_dialog(page, rect))
        # (leer de nuevo la zona con el OCR, en otro idioma si se quiere: ocring.py)
        menu.addAction(tr("Read it again (OCR)…"), lambda: self.read_area_again(page, rect))
        menu.addSeparator()
        # (recortar las páginas a esta zona, como Recortar a la selección de Okular: pages/crop.py)
        menu.addAction(tr("Crop the pages to this area…"), lambda: self.crop_dialog(rect, page))
        self.show_menu(menu, where)

    def drag_area_out(self, page: int, rect) -> bool:
        """The picture of the area framed, dragged out of the window: as a picture, and as a PNG file (in the
        cache folder) for the programs that take files, as a file manager."""
        from PySide6.QtCore import QMimeData, QUrl
        from PySide6.QtGui import QDrag

        from .working import work_root

        image = self.area_image(page, rect)
        if image is None:
            return False
        root = work_root()
        import tempfile

        folder = (root.parent if root is not None else Path(tempfile.gettempdir()) / "py-pdftools") / "dragged"
        folder.mkdir(parents=True, exist_ok=True)
        stem = self.path.stem if self.path is not None else "page"
        target = folder / f"{stem}-{page + 1}.png"
        image.save(str(target), "PNG")
        drag = QDrag(self.canvas.viewport())
        data = QMimeData()  # (de QDrag, que lo borra al terminar el arrastre)
        data.setImageData(image)
        data.setUrls([QUrl.fromLocalFile(str(target))])
        drag.setMimeData(data)
        drag.setPixmap(QPixmap.fromImage(image).scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation))
        drag.exec(Qt.DropAction.CopyAction)
        return True

    def area_text(self, page: int, rect) -> str:
        if self.doc is None or not 0 <= page < self.count:
            return ""
        return annots.text_under(self.doc[page], [tuple(rect)]).strip()

    def copy_table(self, page: int, rect) -> bool:
        """The table in RECT of PAGE on the clipboard, as text with tabs and as an HTML table (a spreadsheet takes
        either); the first one found, if there are several."""
        from ..pages import tables

        found = tables.find(self.doc[page], rect) if self.doc is not None and 0 <= page < self.count else []
        if not found:
            self.status(tr("No table was found in the area"), error=True)
            return False
        table = found[0]
        # Los datos los hace Qt (setText), y se les añade el HTML: un QMimeData hecho en Python quedaría ligado a
        # Python, y Qt lo borra al salir, cuando Python ya terminó (el programa caía al cerrarse)
        board = QApplication.clipboard()
        board.setText(tables.to_tsv(table))
        board.mimeData().setHtml(tables.to_html(table))
        self.status(tr("A table of {rows} rows and {columns} columns is on the clipboard", rows=len(table),
                       columns=max(map(len, table))))
        return True

    def copy_area(self, page: int, rect) -> bool:
        image = self.area_image(page, rect)
        if image is None:
            return False
        QApplication.clipboard().setImage(image)
        self.status(tr("A picture of the area is on the clipboard ({width} × {height} pixels)",
                       width=image.width(), height=image.height()))
        return True

    def ask_picture_file(self, title: str, name: str) -> Path | None:
        """Where to save a picture (PNG, or JPEG by its extension); None if cancelled."""
        chosen, _ = QFileDialog.getSaveFileName(self, title, str(Path(self.last_dir()) / name),
                                                tr("Pictures (*.png *.jpg *.jpeg)"))
        if not chosen:
            return None
        target = Path(chosen)
        return target if target.suffix.lower() in (".png", ".jpg", ".jpeg") else target.with_suffix(".png")

    def save_area(self, page: int, rect) -> Path | None:
        image = self.area_image(page, rect)
        if image is None:
            return None
        stem = self.path.stem if self.path is not None else "page"
        target = self.ask_picture_file(tr("Save the area as a picture"), f"{stem}-p{page + 1}.png")
        if target is None:
            return None
        if not image.save(str(target)):
            self.status(tr("{path} cannot be written", path=target), error=True)
            return None
        self.status_made(target, tr("Saved {path}", path=target))
        return target

    # ----------------------------------------------------------------- the picture under the pointer, and links

    def image_under(self, page: int, point) -> tuple[int, tuple] | None:
        """(xref, rectangle as shown) of the picture of PAGE at POINT, the one on top; None if there is none."""
        if self.doc is None or not 0 <= page < self.count:
            return None
        p = self.doc[page]
        found = None
        try:
            infos = p.get_image_info(xrefs=True)
        except (RuntimeError, ValueError):
            return None
        for info in infos:
            r = (pymupdf.Rect(info["bbox"]) * p.rotation_matrix).normalize()
            # (en orden de dibujo: la última que contiene el punto es la de encima)
            if info.get("xref") and r.contains(pymupdf.Point(point.x(), point.y())):
                found = (info["xref"], (r.x0, r.y0, r.x1, r.y1))
        return found

    def picture_of(self, xref: int) -> tuple[bytes, str] | None:
        """The picture XREF as it is kept in the PDF: (its bytes, its extension)."""
        try:
            got = self.doc.extract_image(xref)
        except (RuntimeError, ValueError):
            return None
        return (got["image"], got.get("ext") or "png") if got and got.get("image") else None

    def copy_picture(self, xref: int) -> bool:
        found = self.picture_of(xref)
        image = QImage.fromData(found[0]) if found else QImage()
        if image.isNull():
            # (un formato que Qt no lee, como JPX: se dibuja con MuPDF)
            try:
                image = to_qimage(pymupdf.Pixmap(pymupdf.csRGB, pymupdf.Pixmap(self.doc, xref)))
            except (RuntimeError, ValueError):
                return False
        QApplication.clipboard().setImage(image)
        self.status(tr("The picture is on the clipboard ({width} × {height} pixels)", width=image.width(),
                       height=image.height()))
        return True

    def save_picture(self, xref: int) -> Path | None:
        found = self.picture_of(xref)
        if found is None:
            return None
        data, ext = found
        stem = self.path.stem if self.path is not None else "picture"
        chosen, _ = QFileDialog.getSaveFileName(self, tr("Save the picture"),
                                                str(Path(self.last_dir()) / f"{stem}-{xref}.{ext}"))
        if not chosen:
            return None
        target = Path(chosen)
        try:
            # (tal como está guardada, sin volver a comprimirla)
            target.write_bytes(data)
        except OSError as e:
            self.status(str(e), error=True)
            return None
        self.status_made(target, tr("Saved {path}", path=target))
        return target

    def add_picture_actions(self, menu: QMenu, page: int, point) -> None:
        """In the menu of PAGE, at POINT: the picture there (copy, save) and the address of the link there."""
        found = self.image_under(page, point) if point is not None else None
        if found is not None:
            xref = found[0]
            menu.addAction(tr("Copy the picture"), lambda: self.copy_picture(xref))
            menu.addAction(tr("Save the picture…"), lambda: self.save_picture(xref))
        link = self.canvas.link_at(page, point) if point is not None else None
        address = (link or {}).get("uri") or ""
        if address:
            menu.addAction(tr("Copy the address of the link"), lambda: QApplication.clipboard().setText(address))
