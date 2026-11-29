"""El color del texto sobre un fondo de color, el que más contrasta con él según la fórmula de las WCAG (la
luminancia relativa de cada color y la razón entre ellas), como en las ventanas de las notas de Evince
(ev-color-contrast.c): negro sobre un amarillo claro, blanco sobre un azul oscuro."""

from __future__ import annotations


def _channel(v: float) -> float:
    # (de sRGB a lineal, como dice WCAG 2)
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(colour: str) -> float:
    """The relative luminance (0: black, 1: white) of COLOUR, '#rrggbb'."""
    c = colour.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def ratio(a: str, b: str) -> float:
    """The contrast ratio of two colours, from 1 (none) to 21 (black on white)."""
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def text_on(background: str) -> str:
    """'#000000' or '#ffffff': the text that reads better on BACKGROUND."""
    return "#000000" if ratio(background, "#000000") >= ratio(background, "#ffffff") else "#ffffff"
