"""Editar el texto de la página en su sitio, como en PDFCraft: el bloque se tapa con la página dibujada sin él, y
encima se escribe en un campo del mismo tamaño, color y familia de letra, que parte las líneas al ancho que el
texto podrá ocupar (hasta el margen o la columna de al lado). Al terminar (Ctrl+Intro, Escape o un clic fuera),
el texto se escribe en la página con su propia fuente (core/textedit.py); si no cabe, el campo sigue abierto y la
barra de estado lo dice. El menú del campo abre el diálogo para cambiar el tamaño, el color o la fuente."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QTextBlockFormat, QTextCursor, QTextOption
from PySide6.QtWidgets import QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsTextItem, QMenu

from ..core.interface import tr

# (la familia de una fuente del PDF, a la de las tres base que la pantalla sabe mostrar)
SCREEN_FAMILY = {"serif": "tiro", "monospace": "cour", "sans-serif": "helv"}


class InlineEditor(QGraphicsTextItem):
    """The field where a block of the page's own text is changed: Ctrl+Enter, Escape or a click elsewhere keeps
    it; Enter starts a new line."""

    def __init__(self, owner, parent):
        super().__init__(parent)
        self.owner = owner  # (the window: it writes the text into the page)
        self.busy = False  # (while its own menu or dialog is open)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        self.setZValue(7)

    def sceneEvent(self, event):
        # Escape y Ctrl+Intro son del campo mientras se escribe, no atajos de la ventana
        if event.type() == QEvent.Type.ShortcutOverride and (
                event.key() == Qt.Key.Key_Escape or
                (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and
                 event.modifiers() & Qt.KeyboardModifier.ControlModifier)):
            event.accept()
            return True
        return super().sceneEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape or (
                event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and
                event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            self.owner.finish_inline()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        if event.reason() != Qt.FocusReason.PopupFocusReason and not self.busy:
            # (después, no dentro de su propio focusOutEvent: quitarlo de la escena aquí no es seguro)
            QTimer.singleShot(0, self._finish_later)

    def _finish_later(self):
        self.owner.finish_inline(only=self)

    def contextMenuEvent(self, event):
        menu = QMenu()
        for name, slot in ((tr("Cut"), self._cut), (tr("Copy"), self._copy), (tr("Paste"), self._paste)):
            menu.addAction(name, slot)
        menu.addSeparator()
        menu.addAction(tr("Size, colour and font…"), self._look)
        menu.addAction(tr("Keep the text"), self._keep)
        menu.addAction(tr("Leave it as it was"), self._cancel)
        self.busy = True
        try:
            menu.exec(event.screenPos())
        finally:
            self.busy = False
        if self.scene() is not None:
            self.setFocus()

    def _cut(self):
        self._copy()
        self.textCursor().removeSelectedText()

    def _copy(self):
        from PySide6.QtWidgets import QApplication

        text = self.textCursor().selectedText().replace(" ", "\n")
        if text:
            QApplication.clipboard().setText(text)

    def _paste(self):
        from PySide6.QtWidgets import QApplication

        self.textCursor().insertText(QApplication.clipboard().text())

    def _look(self):
        QTimer.singleShot(0, self.owner.inline_look)

    def _keep(self):
        QTimer.singleShot(0, self.owner.finish_inline)

    def _cancel(self):
        QTimer.singleShot(0, self.owner.cancel_inline)


def screen_font(family: str, bold: bool, italic: bool, size: float):
    """A font of the screen like the text's (its family, bold, italic), SIZE points of the page high."""
    from .paint import _font

    pixmap = QPixmap(1, 1)
    painter = QPainter(pixmap)
    font = _font(painter, SCREEN_FAMILY.get(family, "helv"), size)
    painter.end()
    font.setBold(bold)
    font.setItalic(italic)
    return font


def cover(page_item, rect, image: QImage, zoom: float) -> QGraphicsPixmapItem:
    """IMAGE (the page without the block, drawn at ZOOM) over RECT of PAGE_ITEM, under the field."""
    item = QGraphicsPixmapItem(QPixmap.fromImage(image), page_item)
    item.setScale(1 / zoom)
    item.setPos(rect[0], rect[1])
    item.setZValue(5)
    return item


def margin_guide(page_item, left: float, top: float, right: float, bottom: float) -> QGraphicsRectItem:
    """A thin dotted frame of the room the text may take (to the margin, or the next column)."""
    frame = QGraphicsRectItem(QRectF(left, top, right - left, bottom - top), page_item)
    pen = QPen(QColor(30, 136, 229, 170), 1, Qt.PenStyle.DotLine)
    pen.setCosmetic(True)
    frame.setPen(pen)
    frame.setZValue(6)
    return frame


def set_up(editor: InlineEditor, text: str, font, colour: int, width: float, lead: float, align: str) -> None:
    """EDITOR with TEXT in FONT and COLOUR, wrapped WIDTH points wide, its lines LEAD points apart."""
    editor.setFont(font)
    editor.setDefaultTextColor(QColor(f"#{colour:06x}"))
    editor.document().setDocumentMargin(0)
    editor.setTextWidth(max(width, 20))
    option = editor.document().defaultTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    option.setAlignment({"center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight,
                         "justify": Qt.AlignmentFlag.AlignJustify}.get(align, Qt.AlignmentFlag.AlignLeft))
    editor.document().setDefaultTextOption(option)
    editor.setPlainText(text)
    # (la distancia entre líneas, la del bloque)
    cursor = QTextCursor(editor.document())
    cursor.select(QTextCursor.SelectionType.Document)
    fmt = QTextBlockFormat()
    fmt.setLineHeight(lead, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
    cursor.mergeBlockFormat(fmt)
    cursor = editor.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.End)
    editor.setTextCursor(cursor)
