"""Las medidas que contienen texto se toman de la fuente, no en píxeles: con un texto más grande (Configuración >
Aspecto > Tamaño de la interfaz) crecen con él, y una etiqueta como "xxxviii" no se corta."""

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLineEdit


def sizes():
    from py_pdftools.gui.window import MainWindow

    w = MainWindow()
    box = next(b for b in w.findChildren(QLineEdit) if b.objectName() == "page")
    found = (box.width() or box.minimumWidth(), w.find_bar.said.minimumWidth(), w.comment.minimumHeight())
    w.close()
    w.deleteLater()
    return found


def test_the_sizes_follow_the_text():
    app = QApplication.instance() or QApplication([])
    font = app.font()
    try:
        small = sizes()
        big = QFont(font)
        big.setPointSizeF(font.pointSizeF() * 2)
        app.setFont(big)
        large = sizes()
    finally:
        app.setFont(font)
    for a, b in zip(small, large):
        assert b > a * 1.6, (small, large)
