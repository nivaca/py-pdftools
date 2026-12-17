"""Colours offered in the menus (the palette of the settings, each with what
it means to the user), their names, and the squares that show them."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QActionGroup, QColor, QIcon, QIconEngine, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu

from ..annotate import settings
from ..core.interface import tr

# Estado del módulo: la ventana lo cambia con set_palette al leer o cambiar los ajustes.
_palette: list[tuple[str, str | None]] = [(c, None) for c, _, _ in settings.PALETTE]
_NAMES = {c: name for c, name, _ in settings.PALETTE}


def set_palette(palette) -> None:
    """Use PALETTE ((colour, meaning or None for the usual one), from the settings)."""
    global _palette
    _palette = list(palette)


def meaning(index: int) -> str:
    color, text = _palette[index]
    # None es 'el de fábrica'; '' es que el usuario lo dejó vacío a propósito.
    if text is None:  # (the usual one, if the colour is the usual one)
        usual = settings.PALETTE[index]
        # If the user changed the colour, the usual meaning (of the old colour) no longer applies.
        return tr(usual[2]) if color == usual[0] and usual[2] else ""
    return text


def swatches() -> list[tuple[str, str]]:
    """(colour, its name with its meaning) of each colour of the palette."""
    return [(color, label(color, meaning(i))) for i, (color, _) in enumerate(_palette)]


def label(color: str, means: str = "") -> str:
    # Un color fuera de la paleta se nombra por su código, p. ej. #3a7bd5.
    name = tr(_NAMES[color]) if color in _NAMES else color
    return f"{name} — {means}" if means else name


def color_meaning(color: str) -> str:
    """What COLOR means to the user ('' if it isn't in the palette, or means nothing)."""
    for i, (c, _) in enumerate(_palette):
        # Comparación en minúsculas: los colores leídos de un PDF pueden venir como #FFEB3B.
        if c == (color or "").lower():
            return meaning(i)
    return ""


def color_name(color: str) -> str:
    """COLOR's name, with its meaning: 'Yellow — Important'."""
    if not color:
        return tr("No colour")
    return label(color.lower(), color_meaning(color))


def swatch(color: str, size: int = 16, width: int | None = None) -> QIcon:
    """A square of COLOR (SIZE high, and WIDTH wide if given); for no colour (''), an empty square crossed
    out."""
    width = size if width is None else width
    pixmap = QPixmap(width, size)
    # Sin color, el cuadro es transparente y lleva una raya roja en diagonal, como un 'prohibido'.
    pixmap.fill(QColor(color) if color else QColor(0, 0, 0, 0))
    p = QPainter(pixmap)
    if not color:
        p.setPen(QColor(208, 48, 48))
        p.drawLine(1, size - 2, width - 2, 1)
    # A grey border, so that white and very light colours can be seen on a light menu.
    p.setPen(QColor(128, 128, 128))
    p.drawRect(0, 0, width - 1, size - 1)
    p.end()
    return QIcon(pixmap)


def colors_menu(menu: QMenu, title: str, current: str | None, choose, choices, other) -> QMenu:
    """A submenu TITLE of MENU with the colours CHOICES ((value, name)), CURRENT ticked, each given to
    CHOOSE; and 'Other colour…', which calls OTHER (it shows CURRENT if that isn't among them)."""
    sub = menu.addMenu(swatch(current) if current else QIcon(), title)
    group = QActionGroup(sub)
    for value, name in choices:
        act = sub.addAction(swatch(value), name, lambda v=value: choose(v))
        act.setCheckable(True)
        act.setChecked(value == current)
        group.addAction(act)
    # Los últimos colores elegidos a mano, que no están en la paleta
    recent = [c for c in picked() if c not in [v for v, _ in choices]][:IN_MENUS]
    if recent:
        sub.addSeparator()
        for value in recent:
            act = sub.addAction(swatch(value), value, lambda v=value: choose(v))
            act.setCheckable(True)
            act.setChecked(value == current)
            group.addAction(act)
    sub.addSeparator()
    entry = sub.addAction(tr("Other colour…"), other)
    # Un color fuera de la paleta se muestra en «Otro color», para que se vea cuál es.
    if current and current not in [v for v, _ in choices]:
        entry.setText(tr("Other colour ({color})…", color=current))
        entry.setIcon(swatch(current))
    return sub


# ----------------------------------------------------------------- the colours picked by hand

KEPT = 16  # (as many as the custom colours of Qt's colour dialog)
IN_MENUS = 4  # (the newest, offered in the colour menus)


def picked() -> list[str]:
    """The colours picked with Other colour… (and those added as custom in the dialog), the newest first."""
    from ..core import config

    value = config.get("custom_colors")
    return [c for c in value if isinstance(c, str) and QColor(c).isValid()] if isinstance(value, list) else []


def pick(initial, parent=None, title: str = ""):
    """Qt's colour dialog, with the colours picked before among its custom ones (Qt forgets them when the
    program ends, as calibre noted); the one chosen is kept first. Returns the QColor (invalid if cancelled)."""
    from PySide6.QtWidgets import QColorDialog

    from ..core import config

    kept = picked()
    for i in range(min(KEPT, QColorDialog.customCount())):
        QColorDialog.setCustomColor(i, QColor(kept[i]) if i < len(kept) else QColor("white"))
    chosen = QColorDialog.getColor(QColor(initial), parent, title)
    # (los que se añadieron en el diálogo, y el elegido delante; el blanco de las casillas vacías, fuera)
    added = [QColorDialog.customColor(i).name() for i in range(min(KEPT, QColorDialog.customCount()))]
    new = ([chosen.name()] if chosen.isValid() else []) + kept + added
    new = [c for c in dict.fromkeys(new) if c != "#ffffff"][:KEPT]
    if new != kept:
        try:
            config.set("custom_colors", new)
        except OSError:
            pass  # (se pierden al salir, como antes)
    return chosen


# ----------------------------------------------------------------- tool icons with their colour

class _Striped(QIconEngine):
    """BASE (an icon of the theme, drawn as the theme draws it) with a stripe of COLOR along its bottom."""

    def __init__(self, base: QIcon, color: str, pinned: bool = False):
        super().__init__()
        self.base, self.color, self.pinned = base, color, pinned

    def paint(self, painter: QPainter, rect, mode, state):
        self.base.paint(painter, rect, Qt.AlignmentFlag.AlignCenter, mode, state)
        if self.color:
            # (una franja del color de la herramienta abajo, como la de los botones de color de Okular)
            high = max(2, rect.height() // 7)
            painter.fillRect(rect.left() + 1, rect.bottom() - high + 1, rect.width() - 2, high, QColor(self.color))
        if self.pinned:
            # A small pin at the top right: the tool stays chosen after an annotation (its head and its point)
            side = max(4, rect.width() // 3)
            x, y = rect.right() - side + 1, rect.top()
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(200, 40, 40))
            painter.drawEllipse(QRectF(x + side * 0.2, y, side * 0.6, side * 0.6))
            painter.setPen(QPen(QColor(90, 90, 90), max(1.0, side / 8)))
            painter.drawLine(QPointF(x + side * 0.5, y + side * 0.55), QPointF(x + side * 0.5, y + side))
            painter.restore()

    def pixmap(self, size, mode, state):
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        self.paint(painter, pixmap.rect(), mode, state)
        painter.end()
        return pixmap

    def clone(self):
        return _Striped(self.base, self.color, self.pinned)


def striped(base: QIcon, color: str, pinned: bool = False) -> QIcon:
    """BASE with a stripe of COLOR along its bottom (the colour the tool will use), and a pin if PINNED (the
    tool stays chosen)."""
    return QIcon(_Striped(base, color, pinned))
