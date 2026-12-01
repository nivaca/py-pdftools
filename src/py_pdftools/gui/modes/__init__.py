"""The modes of the window: what the toolbars, the panel and the menus offer.

The window shows one document, with its pages, thumbnails, undo and saving,
whatever the mode. A mode brings its own arrangement of the window (kept for
each mode: see MainWindow.arrange) and its own toolbars, panels (docks) and menus,
which the window shows while the mode is on and hides otherwise; and it says
which annotations are its own (``owns``): those the mouse, the list and the
Edit menu work on. The others are shown on the pages, but can't be touched.

* Read: only the pages and their thumbnails, to read them (no tools, no panels)
* OCR: the text of scanned pages, read by tesseract and written into the document
* Annotate: highlights, notes, text boxes, shapes, drawings... (py-annotate)
* Redact: boxes over what is to be removed (py-redact), kept as the PDF's
  redaction marks (annotations of kind ``redact``) until a redacted copy is made
* Foliate (its key: 'pages'): labels, the view on opening, headers, footers, watermarks and the
  order of the pages (py-foliation)
* Impose: booklets, n-up and the rest of py-imposition
* Edit PDF (its key: 'editpdf'): the content itself, its text and pictures (gui/editing.py)
"""

from __future__ import annotations

import dataclasses
from typing import Callable

from ...annotate.annots import Annotation
from ...core.interface import N_

# Títulos y descripciones se marcan con N_ y se traducen al construir la barra de los modos (tr).
# ('pages' is the mode Foliate: its key, kept from before it took that name, is in the settings of users)
TITLES = {"read": N_("Read"), "ocr": N_("OCR"), "annotate": N_("Annotate"), "redact": N_("Redact"), "pages": N_("Foliate"),
          "impose": N_("Impose"), "editpdf": N_("Edit PDF")}
TIPS = {"read": N_("Only the pages, to read them: no tools, no panels"),
        "ocr": N_("Read the text of scanned pages, so that it can be found, copied and marked"),
        "annotate": N_("Highlights, notes, text boxes, shapes and drawings"),
        "redact": N_("Mark what is to be removed, and write a redacted copy"),
        "pages": N_("Page labels, headers and footers, watermarks, and the order of the pages"),
        "impose": N_("Booklets, n-up, step and repeat and the rest of imposition, for printing"),
        "editpdf": N_("Change the document itself: its text, its pictures, its links and properties")}


# The window builds one Mode per key (see MainWindow._build_modes); the dictionaries above use the same
# keys.
@dataclasses.dataclass
class Mode:
    key: str
    owns: Callable[[Annotation], bool]  # its annotations
    bars: list = dataclasses.field(default_factory=list)  # QToolBar
    docks: list = dataclasses.field(default_factory=list)  # QDockWidget
    menus: list = dataclasses.field(default_factory=list)  # QAction of a menu of the menu bar
    actions: list = dataclasses.field(default_factory=list)  # QAction: enabled only in the mode
    without: tuple = ()  # the object names of toolbars of every mode it has no use for (hidden while it is on)
    # Por defecto no hacen nada; Imponer las usa para cambiar el área central de la ventana.
    entered: Callable[[], None] = lambda: None  # (called when the mode is turned on)
    left: Callable[[], None] = lambda: None  # (and off)
