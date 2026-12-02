"""El color detrás de las páginas (canvas.backdrop): el oscuro de la paleta, salvo que no sea más oscuro que el de
la ventana, como el que inventa el Qt de pip (Fusion) junto a un tema oscuro de KDE."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

from py_pdftools.gui.canvas import backdrop


def palette(window: str, dark: str) -> QPalette:
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor(window))
    p.setColor(QPalette.ColorRole.Dark, QColor(dark))
    return p


def test_the_dark_colour_when_it_is_darker():
    assert backdrop(palette("#2e3440", "#1b1f26")).name() == "#1b1f26"
    assert backdrop(palette("#eff0f1", "#888e93")).name() == "#888e93"


def test_not_pips_light_blue_beside_a_dark_window():
    colour = backdrop(palette("#2e3440", "#98acd4"))
    assert colour.name() != "#98acd4" and colour.lightness() < QColor("#2e3440").lightness()
