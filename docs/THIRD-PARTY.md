Open-source software used by py-pdftools
=========================================

*(Español: [TERCEROS_es.md](TERCEROS_es.md))*

py-pdftools is free software, under the GNU General Public License, version 3
or later (GPL-3.0-or-later). It is built on the open-source software listed
here: the libraries it imports, the programs it runs, the data it uses, and
the tools that build, test and package it. The versions are those of
py-pdftools 1.6.1 (as `uv.lock` resolves them); `uv tree` shows those of any
later version. Licences are given as SPDX identifiers, as each project
declares them.

All of these licences allow their use in a program under the GPL 3. PyMuPDF
and Ghostscript are under the GNU Affero GPL 3, and section 13 of the GPL 3
allows a work under it to be combined with them; the Mozilla Public License 2.0 (pikepdf,
certifi) is compatible with the GPL; PySide6 and Qt are used under the GNU
LGPL 3, as libraries loaded at run time.


The libraries py-pdftools needs
-------------------------------

| Software | Version | Licence | What py-pdftools does with it |
|---|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (with MuPDF) | 2.1 | AGPL-3.0 (or a commercial licence from Artifex) | Draws the pages, reads and writes annotations, redacts, OCR layers, forms, links, exports, copies in grey or CMYK (as `mutool recolor`), text made outlines (as `mutool clean -v`), what lies outside a crop removed (as `mutool trim`), e-books made PDFs, the text exported in columns and with what is struck out, the tables found and exported, photographs of pages flattened (MuPDF's `fz_warp_pixmap`) |
| [pikepdf](https://github.com/pikepdf/pikepdf) (with qpdf) | 10.18 | MPL-2.0 (qpdf: Apache-2.0) | Page labels, headers and footers, layers, the order of pages, imposition, passwords, linearized copies, checking and repairing files, another PDF over or under the pages (as `qpdf --overlay`, `--underlay`), the object inspector and `audit` (as `qpdf --show-object` and `mutool audit`), the objects of a page found and changed in its content (the tool Select objects) |
| [PySide6](https://pyside.org) and Shiboken6 (with Qt 6) | 6.12 | LGPL-3.0-only (or GPL-2.0-only or GPL-3.0-only) | The window |
| [reportlab](https://www.reportlab.com/) | 5.1 | BSD-3-Clause | The text of imposition (marks, slugs) |

What these bring with them:

| Software | Version | Licence |
|---|---|---|
| [Pillow](https://python-pillow.org) | 13.0 | MIT-CMU |
| [lxml](https://lxml.de/) | 6.1 | BSD-3-Clause |
| [packaging](https://github.com/pypa/packaging) | 26.3 | Apache-2.0 OR BSD-2-Clause |
| [NumPy](https://numpy.org) | 2.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| [NetworkX](https://networkx.org/) | 3.7 | BSD-3-Clause |
| [ONNX Runtime](https://onnxruntime.ai) | 1.32 | MIT |
| [FlatBuffers](https://google.github.io/flatbuffers/) | 25.12 | Apache-2.0 |
| [Protocol Buffers](https://protobuf.dev) | 7.36 | BSD-3-Clause |
| [psutil](https://github.com/giampaolo/psutil) | 7.2 | BSD-3-Clause |
| [PyYAML](https://pyyaml.org/) | 6.0 | MIT |
| [tabulate](https://github.com/astanin/python-tabulate) | 0.10 | MIT |
| [charset-normalizer](https://github.com/jawah/charset_normalizer) | 3.5 | MIT |
| pymupdf-layout, pymupdf4llm | 2.1 | (empty packages, kept by PyMuPDF 2 for upgrading; their code is now in PyMuPDF, under its licence) |


The engine PDFium (optional)
----------------------------

One of the engines that can draw the pages (Settings > Performance). The Fedora
package uses the Qt PDF of Fedora's PySide6; the AppImage, the installers and
`pip install 'py-pdftools[pdfium]'` bring pypdfium2.

| Software | Licence | What py-pdftools does with it |
|---|---|---|
| [PDFium](https://pdfium.googlesource.com/pdfium/) (the PDF engine of Chrome), by Google and Foxit | BSD-3-Clause | Draws the pages, if chosen |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | Apache-2.0 OR BSD-3-Clause | PDFium for Python, with its own build of PDFium |
| [Qt PDF](https://doc.qt.io/qt-6/qtpdf-index.html) (of Qt 6, in Fedora's PySide6) | LGPL-3.0-only (or GPL-2.0-only or GPL-3.0-only) | PDFium through Qt, where it is there |


Spelling (optional)
-------------------

The spelling of what is written in annotations (Settings > Annotations). The
Fedora package recommends python3-enchant, with the hunspell dictionaries;
the AppImage, the installers and `pip install 'py-pdftools[spelling]'` bring
pyenchant, which on Windows has enchant and a few dictionaries of its own.

| Software | Licence | What py-pdftools does with it |
|---|---|---|
| [Enchant](https://rrthomas.github.io/enchant/), by Dom Lachowicz, Reuben Thomas and contributors | LGPL-2.1-or-later | Checks the words and suggests others, with the dictionaries installed |
| [pyenchant](https://github.com/pyenchant/pyenchant) | LGPL-2.1-or-later | Enchant for Python |
| [Hunspell](https://hunspell.github.io) dictionaries (of each language, from the system) | their own (often LGPL, MPL or GPL) | The words of each language |


Passwords kept (optional)
-------------------------

The passwords of protected documents, kept in the system's keyring when
asked (KWallet, GNOME's keyring, the macOS Keychain, the Windows Credential
Manager). The Fedora package recommends python3-keyring; `pip install
'py-pdftools[keyring]'` brings it. Without it, nothing is kept.

| Software | Licence | What py-pdftools does with it |
|---|---|---|
| [keyring](https://github.com/jaraco/keyring), by Jason R. Coombs and contributors | MIT | Keeps, recalls and forgets the password of each document |


Digital signatures (optional)
-----------------------------

Installed with `pip install 'py-pdftools[signatures]'`, and in the AppImage
and the installers; the Fedora package goes without them.

| Software | Version | Licence |
|---|---|---|
| [pyHanko](https://github.com/MatthiasValvekens/pyHanko) | 0.38 | MIT |
| pyhanko-certvalidator | 0.33 | MIT |
| [cryptography](https://github.com/pyca/cryptography) | 50.0 | Apache-2.0 OR BSD-3-Clause |
| [cffi](https://github.com/python-cffi/cffi) | 2.1 | MIT-0 |
| [pycparser](https://github.com/eliben/pycparser) | 3.12 | BSD-3-Clause |
| [asn1crypto](https://github.com/wbond/asn1crypto) | 1.5 | MIT |
| [oscrypto](https://github.com/wbond/oscrypto) | 1.3 | MIT |
| [aiohttp](https://github.com/aio-libs/aiohttp) | 3.14 | Apache-2.0 AND MIT |
| aiohappyeyeballs | 2.7 | PSF-2.0 |
| aiosignal, frozenlist, multidict, propcache, yarl | 1.4, 1.8, 7.2, 0.5, 1.25 | Apache-2.0 |
| [attrs](https://www.attrs.org/) | 26.1 | MIT |
| [idna](https://github.com/kjd/idna) | 3.20 | BSD-3-Clause |
| [certifi](https://github.com/certifi/python-certifi) | 2026.11 | MPL-2.0 |
| [uritools](https://github.com/tkem/uritools) | 7.0 | MIT |
| [tzlocal](https://github.com/regebro/tzlocal) | 5.4 | MIT |

Signing with a smart card or a USB token (PKCS #11) needs also, with
`pip install 'py-pdftools[cards]'` (not in the installers, nor in the Fedora
package, which has no package of it):

| Software | Version | Licence |
|---|---|---|
| [python-pkcs11](https://github.com/pyauth/python-pkcs11) | 0.9 | MIT |


Programs it runs, and their data
--------------------------------

These are installed apart (the Fedora package recommends them); py-pdftools
runs them as programs of their own, and works without them, without what
they do.

| Software | Licence | For |
|---|---|---|
| [Python](https://www.python.org) | PSF-2.0 | Everything (the AppImage brings its own) |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | Apache-2.0 | OCR |
| [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) | Apache-2.0 | The more accurate models of Tesseract, downloaded from Settings when wished |
| [Ghostscript](https://www.ghostscript.com) | AGPL-3.0 | Copies as PDF/A and PDF/X (through pdf2iso), with its ICC profiles |
| [veraPDF](https://verapdf.org) | GPL-3.0-or-later OR MPL-2.0 | Checking PDF/A copies, if it is installed |
| [Poppler](https://poppler.freedesktop.org) (`pdftoppm`) | GPL-2.0-or-later | One of the engines that can draw the pages, if chosen |
| [DjVuLibre](https://djvu.sourceforge.net) (`ddjvu`) | GPL-2.0-or-later | Optional: a DjVu file made a PDF, to open it |
| [k2pdfopt](https://www.willus.com/k2pdfopt/), by Willus | GPL-3.0-or-later | Optional: a scanned book, without text, set again for a small screen |
| [SyncTeX](https://github.com/jlaurens/synctex), by Jérôme Laurens (the program `synctex` of TeX Live) | MIT | Optional: from a page of a PDF made by LaTeX to the line of its source, and back |
| [Pandoc](https://pandoc.org), by John MacFarlane and contributors | GPL-2.0-or-later | Documents: the text and the annotations exported as Word, ODT, EPUB, HTML or LaTeX, and PDFs made from documents |
| [LuaTeX](https://www.luatex.org) and [XeTeX](https://tug.org/xetex/) (of [TeX Live](https://tug.org/texlive/)), [Typst](https://typst.app) | GPL-2.0-or-later; MIT; Apache-2.0 | Making the PDFs of Pandoc (the first one installed) |
| [fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/) (`fc-list`) | MIT | Finding a font with Greek for those PDFs |
| [Libertinus](https://github.com/alerque/libertinus), [Noto](https://notofonts.github.io), [DejaVu](https://dejavu-fonts.github.io), [GNU FreeFont](https://www.gnu.org/software/freefont/) | OFL-1.1; OFL-1.1; Bitstream Vera licence; GPL-3.0-or-later with the font exception | The font of those PDFs, if one of them is installed (none is included) |


Data
----

| What | Licence | Note |
|---|---|---|
| The widths of the characters of the standard PDF fonts (`pages/fontmetrics.py`) | — | A table measured (in py-foliation, by its `tools/fontmetrics.py`) from the URW base 35 fonts (AGPL-3.0, with the URW font exception); no font is included |
| The X11 libraries that Qt 6.5 and later needs and many systems lack (in the AppImage, `opt/x11-libs/`, and so in the .deb): libxcb-cursor, libxcb-icccm, libxcb-image, libxcb-keysyms, libxcb-render-util and libxcb-util of [xcb-util](https://gitlab.freedesktop.org/xorg/lib) (the X.Org Foundation and others), libxcb-xkb of [libxcb](https://gitlab.freedesktop.org/xorg/lib/libxcb), and libxkbcommon with libxkbcommon-x11 of [libxkbcommon](https://xkbcommon.org/) (Daniel Stone, Ran Benita and others) | MIT; X11 (Debian's packaging files: GPL-2.0-or-later) | Copied unchanged from the packages of [Debian 10](https://archive.debian.org/debian/) (libxcb-util.so.1 from Debian 11), pinned by their SHA-256, with the copyright notice of each package; loaded only when the system lacks them (`packaging/appimage/x11_libs.py`) |
| The glyphless font Occulta (`core/fonts/Occulta.ttf`), of [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF), by James R. Barlow | Apache-2.0 (its text in `core/fonts/Occulta-LICENSE.txt`) | Copied unchanged: the invisible text of OCR is written with it, in any script of Unicode's basic plane (`core/hiddentext.py`) |
| The icons of the actions (`icons/actions`) and of the program | GPL-3.0-or-later | Drawn for py-annotate and py-pdftools; the desktop's icon theme is used first, where it has an icon of that name |


The author's programs it comes from
-----------------------------------

All under GPL-3.0-or-later, by Nicolas Vaughan; their code was copied into
py-pdftools:
[py-annotate](https://github.com/nivaca/py-annotate),
[py-redact](https://github.com/nivaca/py-redact),
[py-foliation](https://github.com/nivaca/py-foliation),
[py-imposition](https://github.com/nivaca/py-imposition),
[py-pdfocr](https://github.com/nivaca/py-pdfocr),
[pdf-word-finder](https://github.com/nivaca/pdf-word-finder) and
[pdf2iso](https://github.com/nivaca/pdf2iso).


Projects it learnt from
-----------------------

Other free programs whose source was read, or whose ideas were taken, while
py-pdftools was made. Where nothing says that code was copied, it was only
read: what was learnt was written anew, in Python, for this program.

| Project | Authors | Licence | What was taken |
|---|---|---|---|
| [Okular](https://okular.kde.org) | KDE (Albert Astals Cid and contributors) | GPL-2.0-or-later | Source read: the links and pictures of the pages outlined (HighlightLinks, HighlightImages); several pages side by side (ViewColumns); the reading order of columns by an XY cut (XYCutForBoundingBoxes); the arrangement of its toolbars, its default keys, the find bar, the magnifier, Trim margins, the choice of the backend that draws a document, the overlap of a screen scrolled (ScrollOverlap), looking the selection up on the web (Web Shortcuts), the selection of an area copied as a picture, the pages trimmed to a box drawn (Trim To Selection), the thumbnails framing the part in view, the lightness inverted keeping the hues (Invert lightness), and a table copied as TSV and HTML; the asterisk on the tab of a document with changes not saved, and the middle click that closes a tab (`Shell::setCaption`, `Shell::eventFilter`); the zoom box naming the fit that holds (`PageView::updateZoomText`); several files dropped or chosen in Open, each opened in a tab (`Shell::handleDroppedUrls`); the box of the page that chooses its text on focus, and the wheel over it (`PagesEdit`); pinch to zoom on a touchpad (`PageView::nativeGestureEvent`); Shift keeping lines at steps of 15° and shapes square or round (`constrainAngle`); a line over the pages saying what a mouse tool does when it is chosen (`PageView::displayMessage`); the colour of a tool painted on its button (`GuiUtils::createColorIcon`); the bars that say, when a document opens, what it holds (`KMessageWidget` in its part); a tab of its own options in the print dialog: annotations, scale (`PDFOptionsPage`); the frame of the part in view dragged on a thumbnail (ThumbnailList, read); one finger scrolling with momentum on a touch screen (QScroller, read); its default keys, for the profile Okular of Settings > Shortcuts (part.cpp, pageview.cpp, shell.cpp, annotationactionhandler.cpp, read); one button with a menu for the ways of selecting, as its button of the mouse's modes (idea only) |
| [Skim](https://skim-app.sourceforge.io) | Michael O. McCracken, Christiaan Hofman and contributors | BSD-3-Clause | Source read: the idea of keeping the annotations in a file apart; Mark page and Go to marked page; a selected area copied as a picture; crops written into the file (to the content, one box for all); the picture of a link's target fitted to its text, also on bookmarks; the reading bar; the format of its notes (`.skim`), read and written; its notes kept in extended attributes; SyncTeX, the place of a line marked a moment; snapshots, small windows that keep an area in view; the colours picked offered again in the colour menus; a markup tool chosen with text selected marking it at once (`addAnnotationWithType:`); the results grouped, with a count for each group (`SKGroupedSearchResult`); a colour swatch on the toolbar that recolours the note chosen or sets the tool's (`SKColorSwatch`, `selectColor:`); a picture or a PDF dropped on the document does what the place suggests (performDragOperation:, read); its menu keys, for the profile Skim of Settings > Shortcuts (MainMenu.xib, read) |
| [PDFCraft](https://github.com/storytold/pdfcraft) | ArtCraft Team and the PdfCraft contributors | MIT OR Apache-2.0 | Source read: the navigation (bookmarks, links, history, tabs, split view, reloading), security, copying an area as a picture, a dictionary of one's own for OCR, an area read again by OCR, the page cleaned before OCR (straightened, specks, black and white), the accessibility check, rule by rule, with quick fixes and a report, the background of scans made even (the paper's light divided out), combining files and PDFs of pictures, the names of menus and tools, the steps of Escape, ideas for large documents; the search of tools by their English name too (`all_tools_ui`); the progress of long work with counts and Cancel (ProgressNotice, read); the tasks offered on the start screen (recommended_grid, read); editing the text and pictures of the pages themselves, its own font kept where it has every letter (crates/edit, read; done here with MuPDF); objects of the page moved with their own scope and clips, and brought to the front or sent to the back with the graphics state rebuilt (crates/edit images.rs, read; written here with pikepdf); editing text in the page's own content: the text read operator by operator, encoded back in its own font where it has the glyph, only the changed lines rewritten, the dropped text leaving its advance, a standard font for what the font lacks (crates/edit/src/text and crates/fonts/src/pdf.rs: code ported to Python, in core/textedit.py and core/pdffont.py); splitting before the pages chosen, and the count of the bookmarks it would split at (its Split dialog, read); the text selected highlighted with a note, replaced, or with text inserted after it, from its toolbar (selection_bar, read); marks cut at the letters, not at the words (crates/render/src/text.rs, read); a column marked with Alt and a markup tool (ROADMAP, read); a drag of Highlight away from the text drawing an area highlight (AreaMarkTool, read); a mark made to cover the text selected instead, its note and replies kept (mark_selection_row, read); the insert-text mark snapped between the letters, on the line (caret_snap, read); the smaller copy: pictures measured at their largest showing, black and white stored as CCITT G4 without loss and drawn at 300 dpi above 450 with halftones refused, tiny pictures and CMYK ones left as they are, thumbnails, alternate pictures and pictures listed but never drawn taken out, LZW and ASCII streams stored with Flate, the PNG predictors for pictures without loss (crates/optimize, read; written here with PyMuPDF and Pillow) |
| [calibre](https://calibre-ebook.com) | Kovid Goyal and contributors | GPL-3.0-only | Source read: its themes and icon themes, the palette of tooltips, the dialog of errors, Qt's Fusion style under colours of its own, the sites to look the selection up in (its Lookup panel), the search for words near one another, e-books opened. Copied and made longer: its list of the kinds of files that run when opened (`core/runnable.py`); asking a language model about the selection (its actions, the conversation, a local server preferred); Close the other tabs and Close the tabs to the right, in the tab menu (its editor's `close_all_but`, `close_to_right`); the keys of every command in one list with a search, and the clash said in the editor (`ShortcutConfig`); the custom colours of the colour dialog kept between sessions (`save_custom_colors`); the palette's colours on the selection bar, and digits for them (`show_quick_highlight_buttons`); a small notice that goes by itself, with an Undo link (`MessagePopup`); the results of a search grouped under the chapters of the book (its viewer's `search.pyj`); the size of each dialog kept by its name (`Dialog` in `widgets2.py`) |
| [Visual Studio Code](https://github.com/microsoft/vscode) | Microsoft and contributors | MIT | An idea only: the find bar that slides down from the top, and Ctrl+Shift+P |
| [KDE Plasma](https://kde.org/plasma-desktop/) (System Settings) | KDE | GPL-2.0-or-later | An idea only: the button Apply of the Settings dialog, off until something changes |
| [Zathura](https://pwmt.org/projects/zathura/) | Moritz Lipp, Sebastian Ramacher and contributors (pwmt.org) | Zlib | Source read: SyncTeX both ways (the option --synctex-forward); the visual mode, a caret moved with vim's keys, v to select and y to copy; Halfway on and Halfway back (its bisect); links followed by their letters; the pictures left in their colours by the reading colours; pinch to zoom (`cb_gesture_zoom_scale_changed`) |
| [Evince](https://gitlab.gnome.org/GNOME/evince) | The GNOME Project (Marco Pesenti Gritti, Carlos Garcia Campos and contributors) | GPL-2.0-or-later | Source read: caret navigation; opening the folder that holds the document; the text of a note's window black or white by the contrast of WCAG (ev-color-contrast.c); the start screen of the recent documents, with their first pages; the layout of the pages kept for each document; spell checking in the editors of notes; copying the picture under the pointer and the address of a link; the picture of where a link goes, on hover; a word of a bookmark's title typed in the box of the page, with the titles offered (`ev_window_start_page_selector_search`); the help opened at a topic (`ev_window_show_help`); the document's title in the window bar (`ev_window_title_update`); landscape pages turned on the sheet, and the printer's settings kept (`ev_window_save_print_settings`); the text selected and the picture of an area dragged out of the window (drag_prepare_cb, read); its keys, for the profile Evince and Papers of Settings > Shortcuts (ev-application.c, evince-window.ui, read) |
| [Xournal++](https://xournalpp.github.io) | Andreas Butti and the Xournal++ team | GPL-2.0 | Source read: a formula of LaTeX put on the page (its LaTeX tool); a selected area copied as a picture; the floating toolbar beside the text selected; the stabilizer of a stroke drawn by hand (its inertia); Shift for a square or a circle, Ctrl to draw from the centre (`RectangleHandler::createShape`); Undo and Redo naming what they undo, in the menu and the tooltips (`undoDescription`); the pointer of a pen as a dot of its colour and width, and the eraser's of its size (`XournalppCursor`); the palette's colours and the widths on a toolbar (`ToolMenuHandler`); view modes that hide the menus and toolbars (`ViewModes`); a tool chosen for the pen's side button (ButtonConfig, read); toolbar buttons moved by dragging on the toolbars themselves (read); touches ignored while the pen is near (TouchInputHandler, HandRecognition, read) |
| [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) | James R. Barlow and contributors | MPL-2.0 (its font Occulta: Apache-2.0) | Copied: its glyphless font Occulta (see above). Source read: reading again the pages whose text is an earlier OCR (its mode redo); how the font is made (`scripts/generate_glyphless_font.py`) and why a ToUnicode CMap is written in blocks of at most 100 entries; pages with text forced to be read again, made pictures first (its `--force-ocr`); a mark of how well each page was read; the watched folder, each file taken once it is done being copied (misc/watcher.py, read) |
| [cpdf](https://github.com/coherentgraphics/cpdf-source) | John Whitington (Coherent Graphics) | AGPL-3.0 | Source read: the bookmarks listed as text, one per line, and read back (`-list-bookmarks`, `-add-bookmarks`); a contents page made of them (`-table-of-contents`); the pictures listed with their resolution as placed (`-image-resolution`); a copy for printing: the page boxes drawn (`-show-boxes`), a draft without pictures (`-draft`), thin lines thickened (`-thinlines`), the text and lines in black (`-blacktext`, `-blacklines`); the names of split parts from a pattern (`name_of_spec`); the panel, the title in the window bar, the window fitted, and the bookmarks open to a level (`-set-page-mode`, `-display-doc-title`, `-fit-window`, `bookmarks_open_to_level`); embedding the fonts a document only names, through Ghostscript (embed_missing_fonts, read) |
| [SumatraPDF](https://www.sumatrapdfreader.org) | Krzysztof Kowalczyk and contributors | GPL-3.0 | Source read: the user's own comments put as notes from the page's right click (its text snippets, `TextSnippet`); the words of the selection, the page and the document counted (`CountWordsInDoc`); the form fields framed on the page (`highlightFormFields`); the next and the previous file of the folder (`NavFilesInFolder`); the file open renamed or moved to the trash (`RenameFileCtx`, `CmdDeleteFileAndOpenNext`); pages side by side read right to left (`displayR2L`); pages of different sizes shown at one width (`uniformPageWidth`); the page boxes drawn on the pages (`CmdTogglePageBoxes`); thin lines drawn at least a pixel wide (`ToggleLineWeights`); the pages drawn without their pictures (`CmdToggleImages`); a picture of the clipboard pasted as a stamp (`CmdCreateAnnotImageFromClipboard`); an area framed printed alone, fitted to the paper (`printSelection`); the mouse's side buttons as Back and Forward (`APPCOMMAND_BROWSER_BACKWARD`); several files dropped opened at once (`OnDropFiles`); Go to page focusing the box of the toolbar, or a dialog without it (`OnMenuGoToPage`); the warning for a file opened from a temporary folder (`MaybeShowTemporaryFileNotification`); the page of how many and the percentage, always at hand (its page info); the documents of its home page pinned to the top; the place on the page kept when turning pages (`rememberViewOffsetOnPageTurn`); a full screen for reading apart from the presentation, and Alt showing the hidden menus (F11 and F5; `ToggleMenuBar`); the settings reached from the command palette (its advanced settings, read); the marks of the places found on the scroll bar (SyncFindScrollMarkers, read); the brightness and contrast of the view (BrightnessContrastDialog, read); reading by columns (ToggleReadColumns, read); its keys, for the profile SumatraPDF of Settings > Shortcuts (Accelerators.cpp, read) |
| [PDFsam Basic](https://pdfsam.org) | Andrea Vacondio and contributors | AGPL-3.0 | Source read: a contents page made when PDFs are combined (its merge option "Table of contents"); the names of the parts of a split from a pattern; the options of its merge: a blank page after a file of odd pages, the file's name as a footer, pages of one width, form fields kept apart; numbers in file names sorted as numbers (`NumericalSortFilenameComparator`); the question when files of those names are already in the folder: replace, rename or skip (`OverwriteDialogController`); the Open button when a task ends, for the file or the folder made (`OpenButton`); Move to the top and to the bottom in its list of files, and how many pages in all (`SelectionTable`); a radio button for each way of splitting, its field with it, and the fields of the names inserted from a menu (`SplitOptionsPane`, `PrefixField`); each tool's options kept and restored, and reset (`saveStateTo`, `restoreStateFrom`, `resetView`) |
| [GNOME Papers](https://gitlab.gnome.org/GNOME/papers) | the GNOME Papers and Evince developers | GPL-2.0-or-later | Source read: the paper's name of the pages in the properties (`pps_document_info_regular_paper_size`); the licence of the document read from its XMP (`pps_xmp_get_license`); the branches of the bookmarks left open, kept for each document (`sidebar_links.rs`); spelling in the fields of several lines of forms; the empty panels that say how to fill them (its `Adw.StatusPage` in the sidebars); the notice with Undo after a deletion (its deletion toast); the manual reached from the Help menu (`show_help`); the password asked in a page of the window, with the error on it (password_view.rs, read); its keys, for the profile Evince and Papers of Settings > Shortcuts (application.rs, pps-document-view.blp, read) |
| [Stirling-PDF](https://github.com/Stirling-Tools/Stirling-PDF) | Stirling PDF Inc. and contributors | MIT (only its MIT parts were read) | Source read: the title, or the largest heading, as the name of a file; form fields made read-only and editable again; the digital signatures removed; the pages chosen by what they hold, blank pages among them; a key for any tool, with the clash checked and the usual one brought back (`HotkeyContext`); notices with a button for what was made; other words for each tool in its search, and the tools used lately first (`toolSynonyms`, `useUserToolActivity`); a list of pages with exceptions (`!50-100`, `parseSelection`); undo and redo step by step in its page editor (`usePageTracksShortcuts`); the crop area dragged over a preview of the page (CropAreaSelector, read); the search of the settings, that dims what does not match (read); a copy in reading colours (ReplaceAndInvertColorController, read; made here with blend modes); more kinds of steps run on many files (PipelineProcessor, read); several photographs scanned together, each found, cropped and straightened (ExtractImageScansController, read); signing with a smart card or a USB token, PKCS #11 (HardwareSigningController, read) |
| [pdfcpu](https://github.com/pdfcpu/pdfcpu) | Horst Rutter and contributors | Apache-2.0 | Source read: form fields locked and unlocked (`LockFormFields`, `UnlockFormFields`); a form filled once for each row of a table; the panel and the viewer's preferences of the initial view (`SetPageMode`, `viewerPreferences.go`); new form fields made on the page, of each kind (read) |
| [KOReader](https://github.com/koreader/koreader) | The KOReader community | AGPL-3.0 | Idea only, no code read: its vocabulary builder, each word looked up kept with its sentence and book, to review; +N, -N and a percentage in Go to (`readergoto.lua`); how far a book was read, shown under its cover (its cover browser); the gamma that darkens faded text (the option contrast of koptoptions); reading by columns, each column as wide as the screen (readerzooming, the zoom mode columns); a copy reflowed for a small screen (koptinterface; here MuPDF's layout, or k2pdfopt for scans) |
| [PDF Arranger](https://github.com/pdfarranger/pdfarranger) | Konstantinos Poulios, Jerome Robert and contributors | GPL-3.0-or-later | Source read: the white margins found and cropped away; pages chosen by number: odd, even, inverted, a range; the status bar saying which are chosen (`on_action_select`, `update_statusbar`); Ctrl and the wheel for the size of the pages' pictures (`sw_scroll_event`); the drag of pages in the thumbnails, with its marker of where they go, and several columns in a wide panel (iv_dnd_motion, read); pages copied between documents, by the clipboard and by a drag (copy_pages, read); the preview of the crop, the part cut away darkened (CropHideDialog, read) |
| [PDF4QT](https://github.com/JakubMelka/PDF4QT) | Jakub Melka and contributors | MIT | Source read: the panel of the layers of the pages; the pages lined up before a visual compare; a table selected and copied; the user's own words for OCR; blank pages skipped by OCR; an area read again by OCR; text scans made black and white (CCITT G4) to make a copy smaller; the object inspector and its statistics; the four corners of a photographed page set by hand; scanned pages straightened, cropped to the text and spreads split at the gutter, without writing their pictures again; the strength bar of each password in its encryption dialog (`updatePasswordScore`); the last settings of a dialog loaded again (`loadSettings`); snapping to the corners and centres of the page and its objects while drawing (pdfsnapper, read) |
| [Sioyek](https://github.com/ahrm/sioyek) | ahrm and contributors | GPL-3.0 | Source read: SyncTeX (the command of the editor, with its file and line); finding in the chapter shown, its marks, and its sites to look the selection up in; the mouse's side buttons going through the history of places (`prev_state`, `next_state`); the commands used last shown first in the palette (`SHOW_MOST_RECENT_COMMANDS_FIRST`); the chapter shown in the status bar (`chapter_name`) |
| [Breeze](https://invent.kde.org/plasma/breeze) | KDE (the Visual Design Group and contributors) | GPL-2.0-or-later | Colours only: those of its schemes BreezeLight and BreezeDark, for the themes Breeze and Breeze dark (the blue of the selection darker, for white text on it) |
| [libadwaita](https://gitlab.gnome.org/GNOME/libadwaita) | The GNOME Project | LGPL-2.1-or-later | Colours only: those of Adwaita, light and dark, for the themes Adwaita and Adwaita dark (the blue of the selection darker) |
| [Gruvbox](https://github.com/morhetz/gruvbox) | Pavel Pertsev | MIT | Colours only: its palette, light and dark, for the themes Gruvbox light and Gruvbox dark |
| [Catppuccin](https://catppuccin.com) | The Catppuccin organisation and contributors | MIT | Colours only: its flavours Latte and Mocha, for the themes of those names |
| [Dracula](https://draculatheme.com) | Zeno Rocha and contributors | MIT | Colours only: its palette, for the theme Dracula |
| [Nord](https://www.nordtheme.com) | Sven Greb (Arctic Ice Studio) | MIT | Colours only: its palette, for the theme Nord |
| [Solarized](https://ethanschoonover.com/solarized/) | Ethan Schoonover | MIT | Colours only: its palette, for the themes Solarized light and dark (the text of the light one a little darker) |


Building, testing and packaging
-------------------------------

Used to make py-pdftools, not by it when it runs.

| Software | Licence | For |
|---|---|---|
| [uv](https://github.com/astral-sh/uv) | MIT OR Apache-2.0 | The environment, the wheel and the source package |
| [pytest](https://docs.pytest.org) (with iniconfig, pluggy, Pygments) | MIT (Pygments: BSD-2-Clause) | The tests |
| [qpdf](https://github.com/qpdf/qpdf), [Poppler](https://poppler.freedesktop.org) utilities | Apache-2.0; GPL-2.0-or-later | Checks in the tests |
| [python-appimage](https://github.com/niess/python-appimage) | GPL-3.0 | The Python inside the AppImage |
| [appimagetool](https://github.com/AppImage/appimagetool), [type2-runtime](https://github.com/AppImage/type2-runtime) | MIT | Making the AppImage |
| [Flatpak](https://flatpak.org), [flatpak-builder](https://github.com/flatpak/flatpak-builder) | LGPL-2.1-or-later | Making the Flatpak |
| [Freedesktop SDK](https://freedesktop-sdk.io) (org.freedesktop.Platform 26.08) | MIT and the licences of its parts | The runtime under the Flatpak, with its Python |
| RPM, rpmdevtools, Fedora Copr | GPL-2.0-or-later | The Fedora package |
| [Xvfb](https://www.x.org) | MIT | A screen for the tests of the window |
