"""Los colores elegidos con Otro color… se guardan (gui/colors.pick): vuelven entre los colores propios del diálogo
de Qt la vez siguiente, y los últimos se ofrecen en los menús de color."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QColorDialog, QMenu

from py_pdftools.core import config
from py_pdftools.gui import colors


def test_picked_colours_are_kept(monkeypatch):
    QApplication.instance() or QApplication([])
    seen = []

    def dialog(initial, parent=None, title=""):
        seen.append(QColorDialog.customColor(0).name())
        return QColor("#123456")

    monkeypatch.setattr(QColorDialog, "getColor", dialog)
    assert colors.pick("#000000").name() == "#123456"
    assert config.get("custom_colors")[0] == "#123456"
    monkeypatch.setattr(QColorDialog, "getColor", lambda *a, **k: (seen.append(
        QColorDialog.customColor(0).name()), QColor())[1])  # (cancelled: nothing new)
    assert not colors.pick("#000000").isValid()
    assert seen[-1] == "#123456"  # (offered again among the dialog's own colours)
    menu = QMenu()
    sub = colors.colors_menu(menu, "Colour", None, lambda v: None, [("#ffeb3b", "Yellow")], lambda: None)
    assert "#123456" in [a.text() for a in sub.actions()]  # (the last ones picked, in the menu)
