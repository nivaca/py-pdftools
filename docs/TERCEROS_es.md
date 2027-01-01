Software libre que usa py-pdftools
==================================

*(English: [THIRD-PARTY.md](THIRD-PARTY.md))*

py-pdftools es software libre, con la Licencia Pública General de GNU,
versión 3 o posterior (GPL-3.0-or-later). Está construido sobre el software
libre de esta lista: las bibliotecas que importa, los programas que ejecuta,
los datos que usa y las herramientas que lo hacen, lo prueban y lo
empaquetan. Las versiones son las de py-pdftools 1.6.1 (tal como las
resuelve `uv.lock`); `uv tree` muestra las de una versión posterior. Las
licencias van con sus identificadores SPDX, tal como las declara cada
proyecto.

Todas estas licencias permiten usarlos en un programa bajo la GPL 3.
PyMuPDF y Ghostscript están bajo la GPL Affero de GNU 3, que la sección 13
de la GPL 3 permite combinar con ella; la Mozilla Public License 2.0
(pikepdf, certifi) es compatible con la GPL; PySide6 y Qt se usan bajo la
LGPL 3 de GNU, como bibliotecas que se cargan al ejecutarse.


Las bibliotecas que py-pdftools necesita
----------------------------------------

| Software | Versión | Licencia | Qué hace py-pdftools con él |
|---|---|---|---|
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (con MuPDF) | 2.1 | AGPL-3.0 (o una licencia comercial de Artifex) | Dibuja las páginas, lee y escribe anotaciones, censura, capas de OCR, formularios, enlaces, exportaciones, copias en gris o CMYK (como “mutool recolor”), el texto hecho contornos (como “mutool clean -v”), lo que queda fuera de un recorte quitado (como “mutool trim”), los libros electrónicos hechos PDF, el texto exportado por columnas y con lo tachado, las tablas halladas y exportadas, las fotos de páginas enderezadas (“fz_warp_pixmap” de MuPDF) |
| [pikepdf](https://github.com/pikepdf/pikepdf) (con qpdf) | 10.18 | MPL-2.0 (qpdf: Apache-2.0) | Etiquetas de página, encabezados y pies, capas, orden de las páginas, imposición, contraseñas, copias linealizadas, revisar y reparar archivos, otro PDF encima o debajo de las páginas (como “qpdf --overlay”, “--underlay”), el inspector de objetos y “audit” (como “qpdf --show-object” y “mutool audit”), los objetos de una página hallados y cambiados en su contenido (la herramienta Seleccionar objetos) |
| [PySide6](https://pyside.org) y Shiboken6 (con Qt 6) | 6.12 | LGPL-3.0-only (o GPL-2.0-only o GPL-3.0-only) | La ventana |
| [reportlab](https://www.reportlab.com/) | 5.1 | BSD-3-Clause | El texto de la imposición (marcas, rótulos) |

Lo que estas traen consigo:

| Software | Versión | Licencia |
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
| pymupdf-layout, pymupdf4llm | 2.1 | (paquetes vacíos, que PyMuPDF 2 conserva para actualizarse; su código está ahora en PyMuPDF, bajo su licencia) |


El motor PDFium (opcional)
--------------------------

Uno de los motores que pueden dibujar las páginas (Configuración >
Rendimiento). El paquete de Fedora usa el Qt PDF del PySide6 de Fedora; la
AppImage, los instaladores y `pip install 'py-pdftools[pdfium]'` traen
pypdfium2.

| Software | Licencia | Qué hace py-pdftools con él |
|---|---|---|
| [PDFium](https://pdfium.googlesource.com/pdfium/) (el motor de PDF de Chrome), de Google y Foxit | BSD-3-Clause | Dibuja las páginas, si se elige |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | Apache-2.0 OR BSD-3-Clause | PDFium para Python, con su propia compilación de PDFium |
| [Qt PDF](https://doc.qt.io/qt-6/qtpdf-index.html) (de Qt 6, en el PySide6 de Fedora) | LGPL-3.0-only (o GPL-2.0-only o GPL-3.0-only) | PDFium por medio de Qt, donde lo hay |


Ortografía (opcional)
---------------------

La ortografía de lo escrito en las anotaciones (Configuración >
Anotaciones). El paquete de Fedora recomienda python3-enchant, con los
diccionarios de hunspell; la AppImage, los instaladores y
`pip install 'py-pdftools[spelling]'` traen pyenchant, que en Windows trae
enchant y algunos diccionarios propios.

| Software | Licencia | Qué hace py-pdftools con él |
|---|---|---|
| [Enchant](https://rrthomas.github.io/enchant/), de Dom Lachowicz, Reuben Thomas y colaboradores | LGPL-2.1-or-later | Revisa las palabras y sugiere otras, con los diccionarios instalados |
| [pyenchant](https://github.com/pyenchant/pyenchant) | LGPL-2.1-or-later | Enchant para Python |
| Diccionarios de [Hunspell](https://hunspell.github.io) (de cada idioma, del sistema) | los suyos (a menudo LGPL, MPL o GPL) | Las palabras de cada idioma |


Contraseñas guardadas (opcional)
--------------------------------

Las contraseñas de los documentos protegidos, guardadas en el depósito de
claves del sistema cuando se pide (KWallet, el anillo de GNOME, el Llavero de
macOS, el Administrador de credenciales de Windows). El paquete de Fedora
recomienda python3-keyring; `pip install 'py-pdftools[keyring]'` lo trae.
Sin él, no se guarda nada.

| Software | Licencia | Qué hace py-pdftools con él |
|---|---|---|
| [keyring](https://github.com/jaraco/keyring), de Jason R. Coombs y colaboradores | MIT | Guarda, recupera y olvida la contraseña de cada documento |


Firmas digitales (opcional)
---------------------------

Se instalan con `pip install 'py-pdftools[signatures]'`, y en la AppImage y
los instaladores; el paquete de Fedora va sin ellas.

| Software | Versión | Licencia |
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

Firmar con una tarjeta inteligente o una llave USB (PKCS #11) necesita
además, con `pip install 'py-pdftools[cards]'` (no en los instaladores, ni en
el paquete de Fedora, que no tiene paquete de ella):

| Software | Versión | Licencia |
|---|---|---|
| [python-pkcs11](https://github.com/pyauth/python-pkcs11) | 0.9 | MIT |


Programas que ejecuta, y sus datos
----------------------------------

Se instalan aparte (el paquete de Fedora los recomienda); py-pdftools los
ejecuta como programas propios, y funciona sin ellos, sin lo que hacen.

| Software | Licencia | Para |
|---|---|---|
| [Python](https://www.python.org) | PSF-2.0 | Todo (la AppImage lleva el suyo) |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) | Apache-2.0 | El OCR |
| [tessdata_best](https://github.com/tesseract-ocr/tessdata_best) | Apache-2.0 | Los modelos más precisos de Tesseract, descargados desde la configuración si se quiere |
| [Ghostscript](https://www.ghostscript.com) | AGPL-3.0 | Las copias PDF/A y PDF/X (por medio de pdf2iso), con sus perfiles ICC |
| [veraPDF](https://verapdf.org) | GPL-3.0-or-later OR MPL-2.0 | La comprobación de las copias PDF/A, si está instalado |
| [Poppler](https://poppler.freedesktop.org) (`pdftoppm`) | GPL-2.0-or-later | Uno de los motores que pueden dibujar las páginas, si se elige |
| [DjVuLibre](https://djvu.sourceforge.net) (`ddjvu`) | GPL-2.0-or-later | Opcional: un archivo DjVu hecho PDF, para abrirlo |
| [k2pdfopt](https://www.willus.com/k2pdfopt/), de Willus | GPL-3.0-or-later | Opcional: un libro escaneado, sin texto, compuesto de nuevo para una pantalla pequeña |
| [SyncTeX](https://github.com/jlaurens/synctex), de Jérôme Laurens (el programa `synctex` de TeX Live) | MIT | Opcional: de una página de un PDF hecho por LaTeX a la línea de su fuente, y de vuelta |
| [Pandoc](https://pandoc.org), de John MacFarlane y colaboradores | GPL-2.0-or-later | Los documentos: el texto y las anotaciones exportados como Word, ODT, EPUB, HTML o LaTeX, y los PDF hechos de documentos |
| [LuaTeX](https://www.luatex.org) y [XeTeX](https://tug.org/xetex/) (de [TeX Live](https://tug.org/texlive/)), [Typst](https://typst.app) | GPL-2.0-or-later; MIT; Apache-2.0 | Hacer los PDF de Pandoc (el primero que esté instalado) |
| [fontconfig](https://www.freedesktop.org/wiki/Software/fontconfig/) (`fc-list`) | MIT | Hallar una fuente con griego para esos PDF |
| [Libertinus](https://github.com/alerque/libertinus), [Noto](https://notofonts.github.io), [DejaVu](https://dejavu-fonts.github.io), [GNU FreeFont](https://www.gnu.org/software/freefont/) | OFL-1.1; OFL-1.1; licencia de Bitstream Vera; GPL-3.0-or-later con la excepción de las fuentes | La fuente de esos PDF, si una de ellas está instalada (no se incluye ninguna) |


Datos
-----

| Qué | Licencia | Nota |
|---|---|---|
| El ancho de los caracteres de las fuentes estándar de PDF (`pages/fontmetrics.py`) | — | Una tabla medida (en py-foliation, con su `tools/fontmetrics.py`) en las fuentes URW base 35 (AGPL-3.0, con la excepción de fuentes de URW); no incluye ninguna fuente |
| Las bibliotecas de X11 que Qt 6.5 y posteriores necesitan y que muchos sistemas no traen (en la AppImage, `opt/x11-libs/`, y así en el .deb): libxcb-cursor, libxcb-icccm, libxcb-image, libxcb-keysyms, libxcb-render-util y libxcb-util de [xcb-util](https://gitlab.freedesktop.org/xorg/lib) (la X.Org Foundation y otros), libxcb-xkb de [libxcb](https://gitlab.freedesktop.org/xorg/lib/libxcb), y libxkbcommon con libxkbcommon-x11 de [libxkbcommon](https://xkbcommon.org/) (Daniel Stone, Ran Benita y otros) | MIT; X11 (los archivos de empaquetado de Debian: GPL-2.0-or-later) | Copiadas sin cambios de los paquetes de [Debian 10](https://archive.debian.org/debian/) (libxcb-util.so.1, de Debian 11), fijados por su SHA-256, con el aviso de copyright de cada paquete; se cargan solo si el sistema no las tiene (`packaging/appimage/x11_libs.py`) |
| La fuente sin dibujos Occulta (`core/fonts/Occulta.ttf`), de [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF), de James R. Barlow | Apache-2.0 (su texto, en `core/fonts/Occulta-LICENSE.txt`) | Copiada sin cambios: con ella va el texto invisible del OCR, en cualquier escritura del plano básico de Unicode (`core/hiddentext.py`) |
| Los iconos de las acciones (`icons/actions`) y del programa | GPL-3.0-or-later | Dibujados para py-annotate y py-pdftools; antes se usa el tema de iconos del escritorio, si tiene uno con ese nombre |


Los programas del autor de los que viene
----------------------------------------

Todos con GPL-3.0-or-later, de Nicolas Vaughan; su código se copió en
py-pdftools:
[py-annotate](https://github.com/nivaca/py-annotate),
[py-redact](https://github.com/nivaca/py-redact),
[py-foliation](https://github.com/nivaca/py-foliation),
[py-imposition](https://github.com/nivaca/py-imposition),
[py-pdfocr](https://github.com/nivaca/py-pdfocr),
[pdf-word-finder](https://github.com/nivaca/pdf-word-finder) y
[pdf2iso](https://github.com/nivaca/pdf2iso).


Proyectos de los que aprendió
-----------------------------

Otros programas libres cuyo código se leyó, o de los que se tomaron ideas,
mientras se hacía py-pdftools. Donde no se dice que se copió código, solo se
leyó: lo aprendido se escribió de nuevo, en Python, para este programa.

| Proyecto | Autores | Licencia | Qué se tomó |
|---|---|---|---|
| [Okular](https://okular.kde.org) | KDE (Albert Astals Cid y colaboradores) | GPL-2.0-or-later | Código leído: los enlaces y las imágenes de las páginas enmarcados (HighlightLinks, HighlightImages); varias páginas lado a lado (ViewColumns); el orden de lectura de las columnas por un corte XY (XYCutForBoundingBoxes); la disposición de sus barras, sus teclas por omisión, la barra de búsqueda, la lupa, Recortar márgenes, la elección del motor que dibuja un documento, el solapamiento al pasar una pantalla (ScrollOverlap), buscar la selección en la web (sus atajos web) la selección de una zona copiada como imagen las páginas recortadas a una caja dibujada (Trim To Selection) las miniaturas que enmarcan la parte a la vista la claridad invertida conservando los tonos (Invert lightness) y una tabla copiada como TSV y HTML; el asterisco en la pestaña de un documento con cambios sin guardar, y el clic del medio que cierra una pestaña (`Shell::setCaption`, `Shell::eventFilter`); el cuadro del zoom que nombra el ajuste que vale (`PageView::updateZoomText`); varios archivos soltados o elegidos en Abrir, cada uno abierto en una pestaña (`Shell::handleDroppedUrls`); la casilla de la página que elige su texto al recibir el foco, y la rueda sobre ella (`PagesEdit`); pellizcar para el zoom en un panel táctil (`PageView::nativeGestureEvent`); Mayús que mantiene las líneas en pasos de 15° y las formas cuadradas o redondas (`constrainAngle`); una línea sobre las páginas que dice qué hace una herramienta del ratón al elegirla (`PageView::displayMessage`); el color de una herramienta pintado en su botón (`GuiUtils::createColorIcon`); las barras que dicen, al abrir un documento, lo que tiene (`KMessageWidget` en su parte); una pestaña de opciones propias en el diálogo de impresión: anotaciones, escala (`PDFOptionsPage`); el marco de la parte a la vista arrastrado sobre una miniatura (ThumbnailList, leído); un dedo que desplaza con inercia en una pantalla táctil (QScroller, leído); sus teclas de siempre, para el juego Okular de Configuración > Atajos (part.cpp, pageview.cpp, shell.cpp, annotationactionhandler.cpp, leído); un botón con menú para las maneras de elegir, como su botón de los modos del ratón (solo la idea) |
| [Skim](https://skim-app.sourceforge.io) | Michael O. McCracken, Christiaan Hofman y colaboradores | BSD-3-Clause | Código leído: SyncTeX, el lugar de una línea señalado un momento; las instantáneas, ventanas pequeñas que tienen una zona a la vista; la idea de guardar las anotaciones en un archivo aparte; Marcar página e Ir a la página marcada; una zona elegida copiada como imagen; los recortes escritos en el archivo (al contenido, una caja para todas); la imagen del destino de un enlace ajustada a su texto, también en los marcadores; la barra de lectura; el formato de sus notas (`.skim`), leído y escrito; sus notas en atributos extendidos; los colores elegidos ofrecidos de nuevo en los menús de color; una herramienta de marcar elegida con texto seleccionado que lo marca enseguida (`addAnnotationWithType:`); los resultados agrupados, con una cuenta por grupo (`SKGroupedSearchResult`); una muestra de colores en la barra que cambia el color de la nota elegida o fija el de la herramienta (`SKColorSwatch`, `selectColor:`); una imagen o un PDF soltados sobre el documento hacen lo que el lugar sugiere (performDragOperation:, leído); las teclas de su menú, para el juego Skim de Configuración > Atajos (MainMenu.xib, leído) |
| [PDFCraft](https://github.com/storytold/pdfcraft) | ArtCraft Team y los colaboradores de PdfCraft | MIT OR Apache-2.0 | Código leído: la navegación (marcadores, enlaces, historial, pestañas, vista dividida, recarga), la seguridad, copiar una zona como imagen, un diccionario propio para el OCR, una zona leída de nuevo por el OCR, la página limpiada antes del OCR (enderezada, motas, blanco y negro), la revisión de la accesibilidad, regla por regla, con arreglos rápidos y un informe, el fondo de los escaneos igualado (la luz del papel, quitada), combinar archivos y los PDF de imágenes, los nombres de menús y herramientas, los pasos de Escape, ideas para los documentos grandes; la búsqueda de herramientas también por su nombre en inglés (`all_tools_ui`); el avance de los trabajos largos, con cuentas y Cancelar (ProgressNotice, leído); las tareas que ofrece la pantalla de inicio (recommended_grid, leído); editar el texto y las imágenes de las páginas mismas, con su propia fuente donde tiene todas las letras (crates/edit, leído; hecho aquí con MuPDF); los objetos de la página movidos con su propio ámbito y sus recortes, y traídos al frente o enviados al fondo con el estado gráfico rehecho (crates/edit images.rs, leído; escrito aquí con pikepdf); editar el texto en el contenido mismo de la página: el texto leído operador por operador, codificado de nuevo en su propia fuente donde tiene el glifo, solo las líneas cambiadas escritas otra vez, el texto quitado dejando su avance, una fuente estándar para lo que la fuente no tiene (crates/edit/src/text y crates/fonts/src/pdf.rs: código portado a Python, en core/textedit.py y core/pdffont.py); dividir antes de las páginas elegidas, y la cuenta de los marcadores en que dividiría (su diálogo Dividir, leído); el texto seleccionado resaltado con una nota, reemplazado o con texto insertado tras él, desde su barra (selection_bar, leído); marcas cortadas en las letras, no en las palabras (crates/render/src/text.rs, leído); una columna marcada con Alt y una herramienta de marcar (ROADMAP, leído); un arrastre de Resaltado lejos del texto que dibuja un resaltado de zona (AreaMarkTool, leído); una marca que pasa a cubrir el texto seleccionado, con su nota y sus respuestas (mark_selection_row, leído); la marca de inserción ajustada entre las letras, sobre la línea (caret_snap, leído); la copia más pequeña: las imágenes medidas donde se ven más grandes, el blanco y negro guardado en CCITT G4 sin pérdida y dibujado a 300 ppp por encima de 450, sin tocar las tramas de semitono, las imágenes diminutas y las CMYK dejadas como están, quitadas las miniaturas, las imágenes alternativas y las nombradas pero nunca dibujadas, los flujos en LZW y en ASCII guardados con Flate, los predictores de PNG para las imágenes sin pérdida (crates/optimize, leído; escrito aquí con PyMuPDF y Pillow) |
| [calibre](https://calibre-ebook.com) | Kovid Goyal y colaboradores | GPL-3.0-only | Código leído: sus temas y temas de iconos, la paleta de las ayudas emergentes, el diálogo de errores, el estilo Fusion de Qt bajo colores propios, los sitios donde buscar la selección (su panel Lookup), la búsqueda de palabras cercanas, abrir libros electrónicos. Copiada y alargada: su lista de los tipos de archivo que se ejecutan al abrirlos (`core/runnable.py`); preguntar a un modelo de lenguaje por la selección (sus acciones, la conversación, un servidor local de preferencia); Cerrar las otras pestañas y Cerrar las pestañas de la derecha, en el menú de la pestaña (`close_all_but`, `close_to_right` de su editor); las teclas de todas las órdenes en una lista con buscador, y el choque dicho en el editor (`ShortcutConfig`); los colores personalizados del diálogo de color guardados entre sesiones (`save_custom_colors`); los colores de la paleta en la barra de la selección, y números para ellos (`show_quick_highlight_buttons`); un aviso pequeño que se va solo, con un enlace Deshacer (`MessagePopup`); los resultados de una búsqueda agrupados bajo los capítulos del libro (`search.pyj` de su visor); el tamaño de cada diálogo guardado por su nombre (`Dialog` de `widgets2.py`) |
| [Visual Studio Code](https://github.com/microsoft/vscode) | Microsoft y colaboradores | MIT | Solo una idea: la barra de búsqueda que baja desde arriba, y Ctrl+Shift+P |
| [KDE Plasma](https://kde.org/plasma-desktop/) (Preferencias del sistema) | KDE | GPL-2.0-or-later | Solo una idea: el botón Aplicar del diálogo de Configuración, desactivado hasta que algo cambia |
| [Zathura](https://pwmt.org/projects/zathura/) | Moritz Lipp, Sebastian Ramacher y colaboradores (pwmt.org) | Zlib | Código leído: SyncTeX en los dos sentidos (la opción --synctex-forward); el modo visual, un cursor movido con las teclas de vim, v para seleccionar e y para copiar; A medio camino, adelante y atrás (su *bisect*); los enlaces seguidos por sus letras; las imágenes en sus colores con los colores de lectura; pellizcar para el zoom (`cb_gesture_zoom_scale_changed`) |
| [Evince](https://gitlab.gnome.org/GNOME/evince) | El Proyecto GNOME (Marco Pesenti Gritti, Carlos Garcia Campos y colaboradores) | GPL-2.0-or-later | Código leído: la navegación con cursor; abrir la carpeta que contiene el documento; el texto de la ventana de una nota negro o blanco según el contraste de las WCAG (ev-color-contrast.c); la pantalla de inicio de los documentos recientes, con su primera página; la disposición de las páginas guardada para cada documento; la ortografía en los editores de las notas; copiar la imagen bajo el puntero y la dirección de un enlace; la imagen de adonde va un enlace, al pasar sobre él; una palabra del título de un marcador escrita en la casilla de la página, con los títulos ofrecidos (`ev_window_start_page_selector_search`); la ayuda abierta en un tema (`ev_window_show_help`); el título del documento en la barra de la ventana (`ev_window_title_update`); las páginas apaisadas giradas en la hoja, y los ajustes de la impresora guardados (`ev_window_save_print_settings`); el texto elegido y la imagen de una zona arrastrados fuera de la ventana (drag_prepare_cb, leído); sus teclas, para el juego Evince y Papers de Configuración > Atajos (ev-application.c, evince-window.ui, leído) |
| [Xournal++](https://xournalpp.github.io) | Andreas Butti y el equipo de Xournal++ | GPL-2.0 | Código leído: una fórmula de LaTeX puesta en la página (su herramienta de LaTeX); una zona elegida copiada como imagen; la barra flotante junto al texto seleccionado; el estabilizador del trazo a mano (su inercia); Mayús para un cuadrado o un círculo, Ctrl para dibujar desde el centro (`RectangleHandler::createShape`); Deshacer y Rehacer que nombran lo que deshacen, en el menú y en las ayudas emergentes (`undoDescription`); el puntero de un lápiz como un punto de su color y su grosor, y el de la goma de su tamaño (`XournalppCursor`); los colores de la paleta y los grosores en una barra (`ToolMenuHandler`); modos de vista que ocultan los menús y las barras (`ViewModes`); una herramienta elegida para el botón lateral del lápiz (ButtonConfig, leído); los botones de las barras movidos arrastrándolos sobre las barras mismas (leído); los toques ignorados mientras el lápiz está cerca (TouchInputHandler, HandRecognition, leído) |
| [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF) | James R. Barlow y colaboradores | MPL-2.0 (su fuente Occulta: Apache-2.0) | Copiada: su fuente sin dibujos Occulta (véase arriba). Código leído: leer otra vez las páginas cuyo texto es de un OCR anterior (su modo redo); cómo se hace la fuente (`scripts/generate_glyphless_font.py`) y por qué una CMap ToUnicode se escribe en bloques de 100 entradas como mucho; las páginas con texto forzadas a leerse de nuevo, vueltas antes imágenes (su `--force-ocr`); una nota de lo bien que se leyó cada página; la carpeta vigilada, cada archivo tomado cuando terminó de copiarse (misc/watcher.py, leído) |
| [cpdf](https://github.com/coherentgraphics/cpdf-source) | John Whitington (Coherent Graphics) | AGPL-3.0 | Código leído: los marcadores listados como texto, uno por línea, y leídos de vuelta (`-list-bookmarks`, `-add-bookmarks`); una página de índice hecha con ellos (`-table-of-contents`); las imágenes listadas con su resolución tal como están puestas (`-image-resolution`); una copia para imprimir: las cajas de la página dibujadas (`-show-boxes`), un borrador sin imágenes (`-draft`), las líneas finas engrosadas (`-thinlines`), el texto y las líneas en negro (`-blacktext`, `-blacklines`); los nombres de las partes de una división con un patrón (`name_of_spec`); el panel, el título en la barra de la ventana, la ventana ajustada, y los marcadores abiertos hasta un nivel (`-set-page-mode`, `-display-doc-title`, `-fit-window`, `bookmarks_open_to_level`); incrustar las fuentes que un documento solo nombra, mediante Ghostscript (embed_missing_fonts, leído) |
| [SumatraPDF](https://www.sumatrapdfreader.org) | Krzysztof Kowalczyk y colaboradores | GPL-3.0 | Código leído: los comentarios propios puestos como notas desde el clic derecho de la página (sus fragmentos de texto, `TextSnippet`); las palabras de la selección, la página y el documento contadas (`CountWordsInDoc`); los campos de formulario enmarcados en la página (`highlightFormFields`); el archivo siguiente y el anterior de la carpeta (`NavFilesInFolder`); el archivo abierto renombrado o mandado a la papelera (`RenameFileCtx`, `CmdDeleteFileAndOpenNext`); las páginas lado a lado leídas de derecha a izquierda (`displayR2L`); las páginas de tamaños distintos mostradas a un mismo ancho (`uniformPageWidth`); las cajas de la página dibujadas sobre ellas (`CmdTogglePageBoxes`); las líneas finas dibujadas de al menos un píxel (`ToggleLineWeights`); las páginas dibujadas sin sus imágenes (`CmdToggleImages`); una imagen del portapapeles pegada como sello (`CmdCreateAnnotImageFromClipboard`); una zona enmarcada impresa sola, ajustada al papel (`printSelection`); los botones laterales del ratón como Atrás y Adelante (`APPCOMMAND_BROWSER_BACKWARD`); varios archivos soltados abiertos a la vez (`OnDropFiles`); Ir a la página que pone el foco en la casilla de la barra, o un diálogo sin ella (`OnMenuGoToPage`); el aviso para un archivo abierto desde una carpeta temporal (`MaybeShowTemporaryFileNotification`); la página de cuántas y el porcentaje, siempre a mano (su información de página); los documentos de su página de inicio fijados arriba; el lugar en la página conservado al pasar de página (`rememberViewOffsetOnPageTurn`); una pantalla completa para leer, aparte de la presentación, y Alt que muestra los menús ocultos (F11 y F5; `ToggleMenuBar`); los ajustes que se alcanzan desde la paleta de órdenes (sus ajustes avanzados, leído); las marcas de los lugares hallados en la barra de desplazamiento (SyncFindScrollMarkers, leído); el brillo y el contraste de la vista (BrightnessContrastDialog, leído); leer por columnas (ToggleReadColumns, leído); sus teclas, para el juego SumatraPDF de Configuración > Atajos (Accelerators.cpp, leído) |
| [PDFsam Basic](https://pdfsam.org) | Andrea Vacondio y colaboradores | AGPL-3.0 | Código leído: una página de índice hecha al unir PDF (su opción de unión "Índice"); los nombres de las partes de una división con un patrón; las opciones de su unión: una página en blanco tras un archivo impar, el nombre del archivo al pie, páginas de un mismo ancho, campos de formulario aparte; los números de los nombres de archivo ordenados como números (`NumericalSortFilenameComparator`); la pregunta cuando ya hay en la carpeta archivos de esos nombres: reemplazar, renombrar u omitir (`OverwriteDialogController`); el botón Abrir al terminar una tarea, para el archivo o la carpeta hechos (`OpenButton`); Mover al principio y al final en su lista de archivos, y cuántas páginas en total (`SelectionTable`); un botón de opción para cada manera de dividir, con su campo, y los campos de los nombres insertados desde un menú (`SplitOptionsPane`, `PrefixField`); las opciones de cada herramienta guardadas y repuestas, y reiniciadas (`saveStateTo`, `restoreStateFrom`, `resetView`) |
| [GNOME Papers](https://gitlab.gnome.org/GNOME/papers) | los desarrolladores de GNOME Papers y de Evince | GPL-2.0-or-later | Código leído: el nombre del papel de las páginas en las propiedades (`pps_document_info_regular_paper_size`); la licencia del documento leída de su XMP (`pps_xmp_get_license`); las ramas de los marcadores que quedaron abiertas, guardadas para cada documento (`sidebar_links.rs`); la ortografía en los campos de varias líneas de los formularios; los paneles vacíos que dicen cómo llenarlos (su `Adw.StatusPage` en las barras laterales); el aviso con Deshacer tras un borrado (su aviso de borrado); el manual al que se llega desde el menú Ayuda (`show_help`); la contraseña pedida en una página de la ventana, con el error en ella (password_view.rs, leído); sus teclas, para el juego Evince y Papers de Configuración > Atajos (application.rs, pps-document-view.blp, leído) |
| [Stirling-PDF](https://github.com/Stirling-Tools/Stirling-PDF) | Stirling PDF Inc. y colaboradores | MIT (solo se leyeron sus partes MIT) | Código leído: el título, o el título más grande, como nombre de un archivo; los campos de formulario vueltos de solo lectura y editables otra vez; las firmas digitales quitadas; las páginas elegidas por lo que tienen, entre ellas las que están en blanco; una tecla para cualquier herramienta, con el choque comprobado y la habitual recuperada (`HotkeyContext`); avisos con un botón para lo que se hizo; otras palabras para cada herramienta en su búsqueda, y las usadas últimamente primero (`toolSynonyms`, `useUserToolActivity`); una lista de páginas con excepciones (`!50-100`, `parseSelection`); deshacer y rehacer paso a paso en su editor de páginas (`usePageTracksShortcuts`); la zona de recorte arrastrada sobre una vista previa de la página (CropAreaSelector, leído); la búsqueda en la configuración, que atenúa lo que no coincide (leído); una copia en colores de lectura (ReplaceAndInvertColorController, leído; hecha aquí con modos de fusión); más clases de pasos aplicados a muchos archivos (PipelineProcessor, leído); varias fotografías escaneadas juntas, cada una hallada, recortada y enderezada (ExtractImageScansController, leído); firmar con una tarjeta inteligente o una llave USB, PKCS #11 (HardwareSigningController, leído) |
| [pdfcpu](https://github.com/pdfcpu/pdfcpu) | Horst Rutter y colaboradores | Apache-2.0 | Código leído: los campos de formulario bloqueados y desbloqueados (`LockFormFields`, `UnlockFormFields`); un formulario lleno una vez por cada fila de una tabla; el panel y las preferencias del visor de la vista inicial (`SetPageMode`, `viewerPreferences.go`); campos de formulario nuevos hechos sobre la página, de cada tipo (leído) |
| [KOReader](https://github.com/koreader/koreader) | La comunidad de KOReader | AGPL-3.0 | Solo la idea, sin leer código: su vocabulario, cada palabra buscada guardada con su oración y su libro, para repasarla; +N, -N y un porcentaje en Ir a (`readergoto.lua`); cuánto se leyó un libro, mostrado bajo su portada (su explorador de portadas); la gamma que oscurece el texto desvaído (la opción contrast de koptoptions); leer por columnas, cada columna tan ancha como la pantalla (readerzooming, el modo de zoom columns); una copia recompuesta para una pantalla pequeña (koptinterface; aquí la composición de MuPDF, o k2pdfopt para los escaneos) |
| [PDF Arranger](https://github.com/pdfarranger/pdfarranger) | Konstantinos Poulios, Jerome Robert y colaboradores | GPL-3.0-or-later | Código leído: los márgenes blancos hallados y recortados; páginas elegidas por número: impares, pares, invertidas, un intervalo; la barra de estado que dice cuáles están elegidas (`on_action_select`, `update_statusbar`); Ctrl y la rueda para el tamaño de las imágenes de las páginas (`sw_scroll_event`); el arrastre de páginas en las miniaturas, con su marca de adónde van, y varias columnas en un panel ancho (iv_dnd_motion, leído); las páginas copiadas entre documentos, por el portapapeles y arrastrándolas (copy_pages, leído); la vista previa del recorte, con lo que se quita oscurecido (CropHideDialog, leído) |
| [PDF4QT](https://github.com/JakubMelka/PDF4QT) | Jakub Melka y colaboradores | MIT | Código leído: el panel de las capas de las páginas; las páginas alineadas antes de una comparación visual; una tabla elegida y copiada; las palabras propias del OCR; las páginas en blanco que el OCR salta; una zona leída de nuevo por el OCR; los escaneos de texto en blanco y negro (CCITT G4) para una copia más pequeña; el inspector de objetos y sus estadísticas; las cuatro esquinas de una página fotografiada puestas a mano; las páginas escaneadas enderezadas, recortadas al texto y los pliegos partidos por el lomo, sin escribir de nuevo sus imágenes; la barra de solidez de cada contraseña en su diálogo de cifrado (`updatePasswordScore`); los últimos ajustes de un diálogo cargados de nuevo (`loadSettings`); el ajuste a las esquinas y centros de la página y sus objetos al dibujar (pdfsnapper, leído) |
| [Sioyek](https://github.com/ahrm/sioyek) | ahrm y colaboradores | GPL-3.0 | Código leído: SyncTeX (la orden del editor, con su archivo y su línea); buscar en el capítulo visible, sus marcas y sus sitios donde buscar la selección; los botones laterales del ratón recorriendo el historial de lugares (`prev_state`, `next_state`); las órdenes usadas por última vez mostradas primero en la paleta (`SHOW_MOST_RECENT_COMMANDS_FIRST`); el capítulo mostrado en la barra de estado (`chapter_name`) |
| [Breeze](https://invent.kde.org/plasma/breeze) | KDE (el Visual Design Group y colaboradores) | GPL-2.0-or-later | Solo colores: los de sus esquemas BreezeLight y BreezeDark, para los temas Breeze y Breeze oscuro (el azul de la selección, más oscuro, para el texto blanco encima) |
| [libadwaita](https://gitlab.gnome.org/GNOME/libadwaita) | El proyecto GNOME | LGPL-2.1-or-later | Solo colores: los de Adwaita, claro y oscuro, para los temas Adwaita y Adwaita oscuro (el azul de la selección, más oscuro) |
| [Gruvbox](https://github.com/morhetz/gruvbox) | Pavel Pertsev | MIT | Solo colores: su paleta, clara y oscura, para los temas Gruvbox claro y Gruvbox oscuro |
| [Catppuccin](https://catppuccin.com) | La organización Catppuccin y colaboradores | MIT | Solo colores: sus variantes Latte y Mocha, para los temas de esos nombres |
| [Dracula](https://draculatheme.com) | Zeno Rocha y colaboradores | MIT | Solo colores: su paleta, para el tema Drácula |
| [Nord](https://www.nordtheme.com) | Sven Greb (Arctic Ice Studio) | MIT | Solo colores: su paleta, para el tema Nord |
| [Solarized](https://ethanschoonover.com/solarized/) | Ethan Schoonover | MIT | Solo colores: su paleta, para los temas Solarized claro y oscuro (el texto del claro, un poco más oscuro) |


Para hacerlo, probarlo y empaquetarlo
-------------------------------------

Sirven para hacer py-pdftools, no los usa al ejecutarse.

| Software | Licencia | Para |
|---|---|---|
| [uv](https://github.com/astral-sh/uv) | MIT OR Apache-2.0 | El entorno, la rueda y el paquete fuente |
| [pytest](https://docs.pytest.org) (con iniconfig, pluggy, Pygments) | MIT (Pygments: BSD-2-Clause) | Las pruebas |
| [qpdf](https://github.com/qpdf/qpdf), las utilidades de [Poppler](https://poppler.freedesktop.org) | Apache-2.0; GPL-2.0-or-later | Comprobaciones en las pruebas |
| [python-appimage](https://github.com/niess/python-appimage) | GPL-3.0 | El Python de la AppImage |
| [appimagetool](https://github.com/AppImage/appimagetool), [type2-runtime](https://github.com/AppImage/type2-runtime) | MIT | Hacer la AppImage |
| [Flatpak](https://flatpak.org), [flatpak-builder](https://github.com/flatpak/flatpak-builder) | LGPL-2.1-or-later | Hacer el Flatpak |
| [Freedesktop SDK](https://freedesktop-sdk.io) (org.freedesktop.Platform 26.08) | MIT y las licencias de sus partes | El runtime bajo el Flatpak, con su Python |
| RPM, rpmdevtools, Fedora Copr | GPL-2.0-or-later | El paquete de Fedora |
| [Xvfb](https://www.x.org) | MIT | Una pantalla para las pruebas de la ventana |
