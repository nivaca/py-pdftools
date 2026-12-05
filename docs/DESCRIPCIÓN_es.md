# py-pdftools 1.51.0: descripción

## Análisis

py-pdftools edita documentos PDF: los anota, los censura, cambia sus etiquetas de página, sus encabezados, pies de página y marcas de agua y el orden de sus páginas, los impone para imprenta y lee el texto de sus páginas escaneadas. Fue desarrollado en noviembre de 2026 por Nicolas Vaughan, que reunió en él seis programas suyos, cada uno de los cuales hacía una de esas cosas: py-annotate (las anotaciones), py-redact (la censura), py-foliation (las etiquetas de página, los encabezados y pies, las marcas de agua y el orden de las páginas), py-imposition (la imposición), py-pdfocr (el OCR, en la línea de comandos) y pdf-word-finder (las páginas en que aparece cada palabra de una lista, para un índice).

El requisito central era no perder nada de lo que cada programa ya hacía bien. Todos tenían sus pruebas, sus casos raros resueltos y sus decisiones tomadas; el programa nuevo debía conservarlos, no reescribirlos. Además, tenía que haber una sola ventana y una sola línea de comandos, y el documento abierto tenía que ser uno, con sus anotaciones, su censura y sus cambios a la vista al mismo tiempo, y con un solo historial para deshacer.

Lo demás vino de las diferencias entre ellos. py-annotate guarda en el mismo documento; py-redact escribe siempre una copia nueva, porque censurar no tiene vuelta atrás; py-foliation guardaba sus cambios en memoria hasta guardar el archivo. Se decidió guardar en el documento todo menos la censura, que sigue escribiendo una copia, comprobada, como en py-redact. La ventana y la línea de comandos tenían que estar en español y en inglés, y el programa debía instalarse en Linux, Windows y macOS.

El uso diario trajo más requisitos, tomados de otros visores de PDF: una barra para ir a la primera, la anterior, la siguiente y la última página, con la casilla de la página; una ventana con las propiedades del PDF (sus metadatos, su contenido, su seguridad y sus fuentes); y menos ayudas a la vista: los consejos de los modos y las ayudas emergentes quedaron desactivados al principio, y se activan en Configuración > Aspecto. Después, la barra de las pestañas quedó oculta con un solo documento (salvo que una opción la pida), los botones de página anterior y siguiente quedaron solo en la barra de páginas, y la configuración dejó de pedir otro pdf2iso, que ya forma parte del programa; sus pestañas se desplazan cuando la ventana es pequeña. El panel de los marcadores dejó de abrirse solo: aunque el documento lo pida (`/PageMode /UseOutlines`) o la disposición guardada de un modo lo traiga, está oculto hasta que se abre con F12. Las ayudas emergentes de las barras de herramientas, en cambio, se ven siempre, aunque el ajuste de las demás esté apagado. Y para buscar una palabra sin abrir un diálogo se añadió Buscar mientras se escribe (Ctrl+F). Las barras se agruparon por clases de trabajo, y pueden restablecerse. Las miniaturas quedaron en el centro de su panel, por ancho que sea, y muestran la etiqueta de cada página o, si no la tiene, su número, nunca los dos. Configuración > General tiene además una revisión de la configuración (`core/health.py`, `gui/health_dialog.py`): lo que el programa necesita y si lo tiene, los ajustes del archivo que no valen y los atajos repetidos, cada cosa con lo que hay que hacer. Salir con varios documentos abiertos pregunta antes (una opción lo apaga), y el texto y el informe de anotaciones se exportan también en texto simple.

Por último se incorporó pdf-word-finder, otro programa del autor: dada una lista de palabras, frases o expresiones regulares, dice en qué páginas aparece cada una, según el número impreso en ellas (sus etiquetas), en renglones listos para el índice de un libro. Su búsqueda y su informe se copiaron sin cambiar sus reglas en `pages/wordfinder.py`; el texto lo lee ahora PyMuPDF, y las etiquetas, el mismo lector que el resto del programa. Su ventana pasó a ser Editar > Índice de palabras, y su línea de comandos, `py-pdftools find-words`.

## Diseño

El código de los cuatro programas se copió en un paquete nuevo, que no depende de ellos. Sus motores están en cuatro subpaquetes, `annotate`, `redact`, `pages` e `impose`, y lo que compartían está en `core`: la traducción de la interfaz (`interface.py`, `locale/es.xml`), la configuración, el paso a PDF/A y PDF/X con pdf2iso, el dibujo de páginas en procesos propios y la lectura de listas de páginas. `cli/` reúne las dos líneas de comandos, y `gui/` la ventana.

Se conservaron las dos bibliotecas. PyMuPDF dibuja las páginas, lee y escribe las anotaciones y censura; pikepdf cambia las etiquetas, los encabezados y pies (como capas que pueden quitarse), el orden de las páginas y la imposición.

La ventana es la de py-annotate, con las páginas una debajo de otra y una barra de modos: Leer, OCR, Censurar, Anotar, Foliar, Imponer y Editar PDF, que cambia el texto y las imágenes mismos de las páginas. Un documento se abre en Leer. Cada modo guarda su disposición de la ventana, aun para otra sesión, y trae sus barras, sus paneles y sus menús, y dice qué anotaciones son suyas: las de los otros modos se ven, pero el ratón las atraviesa. En el modo Imponer, el espacio de trabajo de py-imposition ocupa el lugar de las páginas.

Los recuadros de censura son anotaciones de redacción del propio PDF (`/Redact`), que marcan lo que debe quitarse sin quitarlo: se dibujan, se mueven y se deshacen como cualquier anotación, se guardan en el documento sin aplicar, y solo Aplicar censuras elimina lo que hay debajo, en el propio documento y como un paso del historial. Los cambios del documento mismo (etiquetas, orden de las páginas, capas, el resultado de una imposición) se hacen en el acto sobre una copia de trabajo, y Guardar la escribe como el documento.

### La ventana al trabajar

Las miniaturas admiten varias páginas a la vez, en cualquier modo, con el menú de páginas de Foliar, que está también en Editar > Páginas; la casilla de la página muestra su etiqueta y acepta una etiqueta o un número. El OCR tiene un gestor de idiomas que descarga o quita los modelos mejores de tesseract. Una sola flecha elige anotaciones, objetos o texto (este, como un editor), un panel (F8) da todos los lugares de un texto y otro (F9) los adjuntos. Archivo, Editar y Ver van en submenús, una paleta (Ctrl+Mayús+P) busca cualquier orden, también por sinónimos, y las barras se configuran como en KDE. Avisos sobre las páginas dicen lo borrado, adónde fue una copia y qué trae un documento al abrirse.

### Moverse por el documento

Los marcadores son un panel común a todos los modos, y allí se editan, varios a la vez; Ctrl+B añade uno, que se nombra allí, y Ver > Ir a lleva al siguiente o al anterior. Se siguen los enlaces y las direcciones escritas en el texto; cada salto queda en un historial (Alt+Izquierda, Alt+Derecha). La vista admite dos páginas lado a lado, más zooms, una lupa, el giro sin tocar el archivo, colores de lectura, márgenes recortados y pantalla completa. Una pestaña con cambios sin guardar lleva un asterisco, y cualquier orden puede recibir otra tecla en Configuración > Atajos, que ofrece también las de Okular, Skim, Evince y SumatraPDF.

### Seguridad, formularios y archivos nuevos

Censurar busca texto solo cubierto (bajo un recuadro, una imagen o una anotación) y quita también las capas apagadas. Archivo > Seguridad > Proteger con contraseñas cifra con AES-256; Firmar digitalmente usa un ID digital (pyHanko), lo crea, puede mostrar una firma a mano, del alto elegido, y valida. El panel Campos de formulario rellena los campos, con las funciones estándar de formato y cálculo hechas en Python, sin JavaScript, y lleva sus datos dentro y fuera. Archivo combina PDF, hace uno de imágenes, lo compara con otro PDF, guarda copias más pequeñas, con otra versión de PDF o con páginas hechas imágenes sin texto, y exporta páginas, imágenes y texto; Archivo > Nuevo divide el documento; la herramienta Enlace dibuja enlaces. Abrir un PDF en línea lo baja (solo por http y https) y puede pasarlo por ClamAV.

## Implementación

Está escrito en Python 3.14 o superior, con PyMuPDF, pikepdf, reportlab y PySide6 (Qt 6). Son 281 archivos de Python, unas 76 600 líneas, y 4792 textos de la interfaz traducidos al español.

### Del código antiguo al paquete nuevo

Un script copió los módulos y sus importaciones; las cuatro traducciones se unieron en un archivo. Las claves que los programas antiguos escriben en un PDF conservan su nombre.

### La línea de comandos

Los dos analizadores de argumentos se injertaron, sin reescribirlos, en un árbol que da la ayuda, el manual y el completado de bash, fish y zsh.

### Las copias de trabajo

Cada cambio del documento lo escribe primero con sus anotaciones, lo cambia con pikepdf y abre el resultado; las anotaciones van con sus páginas. El historial guarda, antes de cada cambio, el archivo, las anotaciones y la página: Deshacer recorre por igual los cambios de las anotaciones y los del documento.

Las copias van en `~/.cache/py-pdftools/work`, no en /tmp; el historial guarda diez cambios.

### pdf2iso, incluido

pdf2iso, que hace las copias PDF/A y PDF/X, es ahora un módulo del paquete (`core/pdf2iso.py`) y una orden, `py-pdftools pdf2iso`; solo Ghostscript sigue fuera.

### Documentos grandes

Ideas de PDFCraft y Calibre. Cada carril tiene varios procesos de dibujo, que arrancan con el programa y abren el documento mientras la ventana lo abre; una página que tarda más de 20 s o hace caer su proceso se muestra en gris con la causa. Con mucho zoom, la página se dibuja entera a 2048 píxeles a lo sumo, y la parte que se ve, en teselas de 1024. Cada página tiene una huella (`core/pageprint.py`). Tras un cambio, al deshacer o al guardar, las páginas con la misma huella no se dibujan otra vez, y las miniaturas pueden guardarse en el disco. Los nombres que faltan en el tema de iconos se recuerdan entre sesiones.

### Anotaciones en un archivo aparte

Idea de Skim: las anotaciones pueden guardarse fuera del PDF, en `.libro.pdf.pdfnotes`, oculto (`annotate/sidecar.py`), un XML propio. Las que vinieron del PDF guardan su xref y una huella, y se cambian allí al volver; las quitadas vuelven exactas: el archivo guarda sus objetos. Se importan y exportan los `.skim` de Skim. Lo cambia Archivo > Este archivo > Anotaciones en un archivo aparte. Un archivo para imprenta (PDF/X) guarda así las suyas, y lo que cambia sus páginas pregunta antes (`gui/pressing.py`).

### Pandoc

Pandoc, opcional como tesseract (`core/pandoc.py`), convierte el informe de anotaciones, el aparato crítico y el texto en Word, ODT, EPUB, HTML o LaTeX, y hace PDF de documentos con LuaLaTeX, XeLaTeX o Typst.

### Motores de dibujo

Como en Okular, las páginas puede dibujarlas MuPDF, PDFium (Qt PDF en Fedora; pypdfium2 en los demás) o Poppler (pdftoppm) (`core/backends.py`). MuPDF quita antes las anotaciones que la ventana dibuja y pasa al otro motor un PDF de esa sola página.

### Los programas de fuera

Abierto desde el menú del escritorio, no recibe el PATH de la configuración de Fish, Zsh o Bash (TeX Live en `/opt/texlive`): añade las carpetas habituales y, en otro hilo, pregunta su PATH a cada intérprete (`core/searchpath.py`).

### Editar el contenido

Como en PDFCraft, cuyo código se portó: un objeto se mueve con su propio ámbito (el q … Q que no dibuja otra cosa) y sus recortes. El texto se reescribe en el flujo de contenido con su propia fuente, codificada de nuevo por su ToUnicode y sus glifos (`core/pdffont.py`, `core/textedit.py`), solo en las líneas que cambian y sin pasar de los márgenes; lo que la fuente no tiene va en una de las 14 estándar.

### OCR

El OCR, el de py-pdfocr, tiene su modo; usa tesseract en varios procesos y lee el lugar y la confianza de cada palabra. El texto va invisible, como un cambio que se deshace, tras revisar las dudosas junto a su imagen, con Occulta, la fuente sin dibujos de OCRmyPDF: cualquier escritura del plano básico de Unicode, no solo Latin-1. Las páginas de lado se giran antes (modelo osd).

## Validación

Hay 1414 pruebas automáticas (`tools/test.py`, en paralelo, unos 20 s): las de los cuatro programas, trasladadas al paquete nuevo (96 de anotaciones, 71 de censura, 115 de páginas, etiquetas y capas, 87 de imposición), y las de lo nuevo: la línea de comandos y su completado en bash y fish, los modos de la ventana, los recuadros como marcas de redacción, las copias de trabajo con deshacer y rehacer, la navegación (marcadores, enlaces, historial, vistas, pestañas), la seguridad (texto solo cubierto, capas ocultas, contraseñas), las barras de herramientas, la combinación de archivos, los PDF de imágenes, las copias más pequeñas, los enlaces, los formularios, las firmas, los menús y las barras, las exportaciones (también a Skim, de ida y vuelta, y con Pandoc), los motores de dibujo frente a MuPDF, la partición, la versión de PDF y las copias linealizadas, la interfaz en español (todo traducido, nada de sobra) y el empaquetado.

Las pruebas de pdf-word-finder vinieron con él, sobre un documento hecho con PyMuPDF. La ventana se prueba manejándola como lo haría un usuario, con eventos del ratón sobre las páginas, en cada modo. Las censuras se aplican también en un proceso propio, como lo hace la ventana, y se comprueba que nada de lo que había debajo de los recuadros pueda leerse; la imposición ejecuta sus órdenes en otro proceso.

Otras pruebas abren un documento de 600 páginas y comprueban que lo que se hace a cada paso (ajustar el zoom al cambiar el tamaño de la ventana, hallar la página a la vista al desplazarse) no recorra todas las páginas, y que el atajo dé lo mismo que el cálculo largo; también que el zoom animado deje bajo el puntero lo que estaba bajo él. Otra cuenta lo que se dibuja al recorrer documentos de 50 y 500 páginas: el largo no puede pedir más. Los tiempos se midieron antes y después en un documento de 2000 páginas: ajustar el zoom bajó de 300 ms a 7.

El arranque se midió por partes, sin documento, y pasó de unos 330 a 240 ms, porque lo que no hace falta al principio (Imponer, Tesseract, Ghostscript) espera a que se pida o se busca en otro hilo. La nueva lectura de los enlaces dio lo mismo que la anterior en los 21 PDF del equipo (más de doce mil enlaces), salvo unos pocos que PyMuPDF no reconoce.

Los nombres de menús y herramientas se cotejaron con los de PDFCraft; unos noventa cambiaron. Las ventanas se revisaron a ojo, con capturas de cada modo en los dos idiomas, y el manual de usuario se cotejó frase por frase con los menús, las teclas y los diálogos del programa. Con la tarjeta gráfica, el texto salía borroso en Xvfb (OpenGL suavizaba la página, entre dos píxeles); ahora coincide píxel a píxel con el de MuPDF. El RPM vuelve a correr todas las pruebas con los paquetes de Fedora; así apareció el fallo de las etiquetas de PyMuPDF 1.28. El instalador de Linux se probó en una carpeta personal hecha para la prueba.

Para la imprenta, `tools/printcheck.py` compara un PDF antes y después de cada cambio que no debe tocar sus páginas (estructura, dibujo en CMYK, planchas de Ghostscript, qpdf). En 59 PDF del autor halló cinco fallos, corregidos: el XMP reescrito, los flujos vacíos de un cifrado, un Info que MuPDF no lee, campos duplicados fuera del formulario y un árbol de páginas plano que Ghostscript no dibuja.

Las pruebas corren también en GitHub, en Ubuntu y en Windows, contra el programa instalado; en la versión 1.8.3 volvieron a pasar en ambos, tras corregir dos fallos del programa que solo Windows mostraba (los CSV de formularios con renglones vacíos, y proteger con contraseñas un documento abierto). Allí fallaban desde el principio, por herramientas que faltaban y porque Windows no borra un archivo abierto ni tiene `SIGALRM`; se corrigió. En la 1.8.13 Python se rompió al terminar, en GitHub y en Copr, y esa versión no llegó a Fedora: una ventana mostrada sola y metida luego en una pestaña rompía la pantalla offscreen al destruirse, solo con el programa instalado por los instaladores.

## Plataforma

Funciona en Linux, en Windows 10 y en macOS 15 con Apple Silicon (para Intel no hay PyMuPDF ni pikepdf). Allí lo instalan los guiones de `install/` o un instalador con su propio Python que cada cual hace en su sistema (`tools/bundle-installer.py`): desde diciembre de 2026 no se publican. Cada sistema tiene su manera de seguir en segundo plano y de arrancar con la sesión: en Linux, un archivo `.desktop` en la carpeta de arranque automático; en Windows, un valor de la clave Run del registro del usuario; en macOS, un agente de arranque. Necesita Python 3.14 o superior, con PyMuPDF, pikepdf, reportlab y PySide6. La AppImage lleva su propio Python con todo eso; el `.deb` (Debian 12, Ubuntu 22.04 y posteriores) sale de ella y deja ese Python en `/opt/py-pdftools`. El Flatpak usa el Python 3.14 del runtime de Freedesktop 26.08, y no alcanza los programas de fuera de su caja. El RPM es para Fedora. Para PDF/A y PDF/X hace falta Ghostscript (pdf2iso, otro programa del autor, viene incluido); para el OCR, el programa tesseract y los idiomas de los documentos; para examinar los PDF de la web, ClamAV; para exportar documentos y hacer PDF de ellos, Pandoc (con LuaLaTeX o Typst). Las firmas digitales necesitan pyHanko, aparte (`pip install 'py-pdftools[signatures]'`); la AppImage, el Flatpak y los instaladores ya lo traen; el RPM no, porque Fedora no lo empaqueta, pero lo halla instalado con `pip --user`. Puede dibujar las páginas con OpenGL (Configuración > Rendimiento).

Es una aplicación de escritorio y no necesita internet, salvo para descargar, si se quiere, los modelos más precisos de Tesseract (de una lista), para pedir a un servidor un sello de tiempo al firmar, si se le indica uno, para bajar un PDF desde su dirección (Archivo > Abrir un PDF en línea) y para preguntar a GitHub por la última versión, cuando el usuario lo pide en Ayuda > Buscar actualizaciones; las firmas se comprueban sin conexión. Nada del usuario sale del equipo.

### Accesibilidad

Cada casilla, lista y vista de la ventana tiene un nombre que los lectores de pantalla dicen (`gui/access.py`); las que no recibieron uno propio lo toman de su texto de ejemplo, de su ayuda emergente o de la etiqueta que tienen al lado, y una prueba recorre todos los modos en busca de alguna sin nombre. Ver > Panel siguiente (Ctrl+F6) lleva el teclado de las miniaturas a las páginas y a cada panel visible. Configuración > Apariencia tiene un tema de alto contraste, blanco sobre negro, con lo elegido en amarillo, un borde blanco en cada casilla y uno amarillo en la que tiene el foco.

### Trabajar con muchas páginas

Buscar reúne las búsquedas; Herramientas, lo que trabaja sobre todo el documento; Anotar, en submenús, sus herramientas; Configuración tiene Aplicar. Un comentario oculto lleva un globito; en páginas mayores que el papel, las anotaciones nuevas crecen. El clasificador de páginas muestra todas en una cuadrícula de miniaturas grandes, dibujadas solo cuando se ven; ahí se ordenan arrastrándolas y se giran, duplican o borran, y Aceptar lo hace en un solo paso del historial (`arrange.Sort`).

Aplicar pasos a varios archivos hace, en el orden elegido, algunos de estos pasos en cada archivo de una lista: OCR, encabezado o pie, marca de agua, tamaño reducido, PDF/A. Cada paso es una orden de la línea de comandos sobre un archivo temporal (`pages/steps.py`); el resultado va a una carpeta, sin escribir sobre otro archivo, y los pasos se guardan como recetas.

El panel Historial describe cada paso de deshacer: un cambio del documento, con el mensaje que su estado guarda; uno de las anotaciones, comparando por identidad la lista anterior con la siguiente. Un clic en un paso deshace o rehace hasta él.

Buscar mientras se escribe (Ctrl+F) baja sobre las páginas y busca con cada letra; se detiene en el primer lugar y cuenta los demás después. Todas las búsquedas comparten un índice (`annotate/textindex.py`): cada página se lee una vez, y también sin acentos.

## Ambiente

Fue desarrollado en Fedora Linux 45 con KDE Plasma, con Python 3.14 y uv, y con git. El código está en un repositorio público de GitHub (https://github.com/nivaca/py-pdftools). Un script (`tools/release.py`) corre las pruebas, hace la rueda, el paquete fuente, el ZIP, la AppImage, el paquete de Debian (`tools/bundle-deb.py`), el Flatpak (`tools/bundle-flatpak.py`) y el RPM firmado; manda primero el RPM fuente a Copr (https://copr.fedorainfracloud.org/coprs/nivaca/py-pdftools/), que lo construye para Fedora 45 y Rawhide, y luego pone la etiqueta y publica en GitHub.

El manual de usuario, en inglés y en español (`docs/MANUAL_en.pdf`, `docs/MANUAL_es.pdf`, hechos con LaTeX a partir de `docs/MANUAL_en.tex` y `docs/MANUAL_es.tex`), explica la instalación, cada modo, el trabajo con archivos enteros, la configuración, la línea de comandos y las teclas, con 39 imágenes en cada idioma. Las hace `tools/manual_images.py`, que abre documentos de muestra en la ventana, sin pantalla y con una configuración propia, y guarda la ventana y los diálogos; pueden rehacerse cuando la ventana cambie. Cada versión se firma con la clave del autor: el RPM, cada archivo publicado (con su firma `.asc`), las sumas `SHA256SUMS` y la etiqueta; antes de publicar se comprueba cada firma con la clave pública que va con la versión.

En Fedora lo instala `dnf` desde Copr (nivaca/py-pdftools); en Debian y Ubuntu, `apt` desde el repositorio github.com/nivaca/apt. Desde el código fuente, `uv sync` lo prepara; `uv run py-pdftools-gui` abre la ventana y `uv run py-pdftools` es la línea de comandos: `labels`, `pages`, `impose`, `ocr`, `combine` y otras. La extensión de Firefox (`firefox/`, empaquetada por `tools/bundle-firefox.py`) se instala abriendo su `.xpi`, y sus opciones eligen qué PDF abre y tras cuántos segundos; su puente lo traen el RPM y el .deb, y si no, `py-pdftools firefox-bridge install`. En Windows y macOS lo instalan `install/install.sh` (Linux, macOS) o `install\install.bat` (Windows), o un instalador hecho allí con `uv run python tools/bundle-installer.py --system windows` (con Inno Setup) o `macos`. Configuración tiene páginas para lo general, la apariencia (colores, tamaño, idioma, barras), los documentos, las anotaciones, los colores, los atajos, las categorías y el rendimiento; con «Empezar con la sesión», arranca en la bandeja al iniciar la sesión. Las barras de herramientas empiezan en una fila, con iconos pequeños (16 puntos), también la de los modos, y Navegación de páginas entre Navegación y Zoom; la que el usuario mueva o cambie conserva su lugar y sus botones, y la que saque de la ventana se oculta con su pestaña. Queda en la carpeta de configuración del usuario (`~/.config/py-pdftools/config.toml` en Linux, o `$PY_PDFTOOLS_CONFIG`); en macOS, en `~/Library/Application Support/py-pdftools/`, y en Windows, en `%APPDATA%\py-pdftools\`. Es un solo archivo: lo que la ventana guarda de sí misma (su tamaño, la disposición de cada modo, las barras, los documentos recientes) va también allí, en las tablas `[window]` e `[impose]`. Fuera de él quedan las recetas de pasos (`recipes.json`), las firmas hechas de una imagen (`signatures/`, sin el papel) y los sellos propios: PNG en la carpeta `stamps`, de una imagen o de una página de un PDF, con su tamaño en `stamps.json` (`annotate/mystamps.py`).

### Las barras de herramientas

Cada modo guarda la disposición de sus barras, con la configuración de Qt. Una barra se arrastra por su asa, más ancha que la que dibuja Fusion; al soltarla, las barras de cada fila vuelven a quedar juntas desde su comienzo, en su orden y sin cambiar de fila, porque Qt conserva el lugar donde se soltó y estira la barra anterior hasta allí. Un espacio vacío, donde se quiera, se pone con «Añadir un espacio» en Personalizar las barras, como en las barras de KDE; el código de estas (KToolBar, KEditToolBar) no tiene enlace para PySide6, así que se tomó de ellas el comportamiento y no la biblioteca.
