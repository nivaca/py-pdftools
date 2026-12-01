"""Reading colours (View > Reading colours): the pages in view drawn in other colours, to rest the eyes or
read better: white, yellow or green text on black, light text on dark grey, or colours of one's own. Only
the view changes: not the file, the thumbnails or the annotations. Black becomes the colour of the text,
white that of the page, and the colours between them change with them (PyMuPDF's tint_with); or, in Dark,
keeping the colours, the lightness of each colour is turned over and its hue kept (as Okular's Invert
lightness), so that highlights and coloured ink stay as they were. Pictures can be left in their own colours
(as Zathura and Sioyek do)."""

from __future__ import annotations

from ..core.interface import N_
from ..core.rendering import HUES

# (name, title, colour of the text, colour of the page), as 0xRRGGBB
SCHEMES = [
    ("", N_("Normal"), None, None),
    ("white", N_("White on black"), 0xFFFFFF, 0x000000),
    ("yellow", N_("Yellow on black"), 0xFFFF00, 0x000000),
    ("green", N_("Green on black"), 0x33FF66, 0x000000),
    ("dim", N_("Light on dark grey"), 0xDDDDDD, 0x2B2B2B),
    ("hues", N_("Dark, keeping the colours"), HUES, 0x000000),  # (the page, black: white turned over)
]
SPARE = False  # (the pictures left in their own colours: View > Reading colours)
TINT: tuple[int, int] | None = None  # (colour of the text, colour of the page) of the pages in view; None: as they are
# The sharpness of the text of the pages in view (Settings > Appearance): (gamma, radius, percent). The gamma
# darkens the soft grey edges MuPDF draws letters and lines with (it doesn't snap them to the pixels, as the
# desktop's fonts are), and an unsharp mask makes them steeper (see core/rendering.sharpen); "drawn" leaves
# them as MuPDF draws them. Pictures get a little darker and sharper too.
SHARPNESS = {"drawn": (1.0, 0.0, 0), "sharper": (1.4, 0.5, 70), "sharpest": (1.4, 0.6, 120)}
SHARPEN = SHARPNESS["drawn"]
# Brillo, contraste y gamma de las páginas a la vista (Ver > Colores de lectura > Brillo y contraste), para escaneos
# pálidos, como en SumatraPDF y KOReader: brillo y contraste de -100 a 100, gamma de 0,4 a 2,5 (más de 1 oscurece
# el gris de las letras desvaídas). Van tras el afilado, en la misma tupla (ver view_sharpness)
NORMAL_LEVELS = (0, 0, 1.0)
LEVELS = NORMAL_LEVELS


def view_sharpness() -> tuple:
    """What the pages in view are drawn with after MuPDF: the sharpness of the text, and the levels if they
    aren't the normal ones (see core/rendering.colour). It is in the key of the cache: other levels, other
    pictures."""
    return SHARPEN if tuple(LEVELS) == NORMAL_LEVELS else (*SHARPEN, *LEVELS)


def tint_of(name: str, custom: tuple[int, int] | None = None, spare: bool | None = None) -> tuple | None:
    """The (text, page, whether pictures keep their colours) of the scheme NAME ('custom': CUSTOM); None for
    the normal colours. SPARE: the last, as SPARE says if None."""
    spare = SPARE if spare is None else spare
    if name == "custom":
        return (custom[0], custom[1], int(bool(spare))) if custom else None
    for key, _, text, page in SCHEMES:
        if key == name and text is not None:
            return (text, page, int(bool(spare)))
    return None


def page_colour() -> int:
    """The colour of a page not yet drawn (white, or that of the scheme)."""
    return TINT[1] if TINT is not None else 0xFFFFFF
