# Registro de cambios

Los cambios notables de py-pdftools. Las versiones publicadas, con la
AppImage, el RPM, la rueda y el código fuente, están en
[GitHub](https://github.com/nivaca/py-pdftools/releases).

## 1.65.4 — 2027-01-01

- La documentación, revisada en español y en inglés: redacción más sucinta.
- El complemento de Firefox no cambió: su última versión, la 1.56.0, está
  entre los archivos de la 1.56.0.

## 1.65.3 — 2026-12-31

- **Las versiones ya no traen Flatpak** (el último está en la 1.65.2):
  `tools/release.py` lo hace solo con `--flatpak` (en lugar de
  `--no-flatpak`). Quien lo quiera lo hace desde el código con
  `tools/bundle-flatpak.py`, como explican los README, los manuales y
  `packaging/RELEASING.md`; Ayuda > Buscar actualizaciones se lo dice así
  a una copia en Flatpak.

## 1.65.2 — 2026-12-31

- Un PDF que otro programa aún escribe (LaTeX, una descarga) ya no hace
  fallar la ventana al volver a abrirlo: MuPDF abre ese archivo reparado y
  sin páginas, y la disposición de ninguna página daba `ValueError: max()
  iterable argument is empty`. Ahora el documento mostrado queda como
  estaba, la barra de estado dice que el archivo aún no tiene páginas, y
  se vuelve a leer cuando cambia otra vez, ya entero.

## 1.65.1 — 2026-12-30

- Con PyMuPDF 2.3, un rectángulo, una elipse, un cuadro de texto o un
  globo se encogían un poco en cada guardado (2 puntos por lado con un
  borde de 4), y las anotaciones cambiadas se escribían de nuevo al final
  de la página, en otro orden y fuera de sus capas: PyMuPDF 2.3 da el
  rectángulo de una anotación sin los márgenes de su `/RD`, y el borde se
  quitaba otra vez. Ahora el rectángulo se lee del `/Rect` del archivo
  (`pdfdoc.annot_rect`), igual con cualquier PyMuPDF; la censura lo usa
  también.
- Una ventana cerrada justo después de abrirse (la de imposición, la de
  ordenar páginas, una barra de herramientas que se arrastra, los ajustes)
  ya no muestra “Algo salió mal” por un objeto ya borrado: los 14
  temporizadores del programa que llamaban a una función en la siguiente
  vuelta del bucle de eventos quedan atados a la ventana sobre la que
  actúan, y Qt los descarta con ella.

## 1.65.0 — 2026-12-30

- Un documento abierto desde el gestor de archivos o el menú mientras el
  programa corre en segundo plano pasa al frente en Wayland: el nuevo
  arranque entrega su `XDG_ACTIVATION_TOKEN` al programa que corre junto
  con los archivos, y KWin trae su ventana (podía quedarse detrás de las
  otras) y el icono que salta al arrancar se detiene enseguida.
- Un documento abre antes (con el manual, aquí, el trabajo previo a su
  primera página pasó de 165 a 88 ms): su archivo se abre una vez y no dos
  (la prueba de la contraseña es el documento que se muestra); las
  anotaciones de las páginas lejanas se leen después de la primera página,
  no hasta 80 ms de ellas antes, y la copia de la que se leen se abre
  entonces.
- `config.toml` ya no se vuelve a analizar después de que el programa lo
  escribe (lo hace en cada apertura, por los documentos recientes y los
  lugares donde se dejaron): lo escrito queda como leído; con los lugares
  de 300 documentos el archivo tiene 59 KB, y leerlo costaba unos 13 ms de
  cada apertura.
- PyMuPDF lee los marcadores de un documento solo cuando se piden
  (`core/lazyoutline.py`), no cada vez que lo abre: los procesos que dibujan
  las páginas, que nunca los usan, abren el manual en 0,7 ms en lugar de
  8,4.
- Un documento sin etiquetas de página ni vista propia al abrirse (la
  mayoría de los que no se hicieron con LaTeX) ya no se abre una segunda
  vez, con pikepdf, para saberlo en cada apertura (unos 12 ms): lo dice su
  catálogo, en el documento ya abierto.
- Ya no hay filtros de eventos de todo el programa: los botones laterales
  del ratón se recogen en cada ventana del programa, y el lápiz que se
  acerca a la pantalla, en la aplicación propia del programa
  (`gui/application.py`); los dos filtros veían cada evento de cada objeto
  (unos 10.000 mientras se construye una ventana), cada uno pasando por
  Python. Hacer una ventana pasó de unos 900 a 550 ms con un procesador
  lento, y la primera página de un documento abierto desde el gestor de
  archivos llegó en la mitad del tiempo.
- La ventana preparada en segundo plano se hace de nuevo solo cuando el
  ratón y el teclado llevan un segundo quietos, no 1,5 s después de cada
  apertura, se estuviera haciendo lo que fuera: hacerla detenía por un
  momento las páginas que se desplazaban.

## 1.64.0 — 2026-12-17

- **Aplanar conserva el aspecto de las anotaciones**: una que no cambió
  desde que se abrió el documento se aplana con el dibujo que tiene el
  archivo, en vez de que MuPDF la dibuje de nuevo, lo que destiñía un sello
  con imagen, suavizaba un trazo a mano y perdía lo que había dibujado otro
  programa; una anotación oculta en el PDF (Hidden o NoView) ya no aparece
  en la página al aplanarla.
- Buscar una orden muestra la última orden elegida en la primera fila
  mientras la casilla está vacía, marcada “elegida la última vez”, así que
  Intro la repite; antes iba primero solo si podía usarse y ninguna otra la
  adelantaba.
- Buscar una orden se abre antes: la primera vez tras una versión nueva se
  muestra enseguida, y la lista de ajustes que también encuentra se hace
  justo después (tardaba medio segundo o más antes de aparecer la casilla);
  las palabras por las que se encuentra cada orden se hacen una vez para
  todas las ventanas y pestañas, no de nuevo en cada una; los nombres sin
  tildes se comparan sin descomponerlos.
- **Los documentos de Word 97-2003 (`.doc`) también se hacen PDF**,
  abiertos o con Archivo > Nuevo > PDF nuevo a partir de un documento:
  LibreOffice (del sistema o de Flathub) hace antes de cada uno un `.docx`,
  en una carpeta de la caché que el Flatpak puede ver, con un perfil
  propio, y Pandoc sigue como con cualquier `.docx`. El gestor de archivos
  ofrece py-pdftools para ellos, y Ayuda > Comprobación del sistema dice si
  LibreOffice está.
- **Los documentos se hacen PDF en la mitad del tiempo** (Archivo > Nuevo
  > PDF nuevo a partir de un documento, o un archivo de Word o Markdown
  abierto): LaTeX corre una vez y no dos cuando el documento no tiene
  referencias cruzadas, índice ni citas, que solo una segunda pasada llena
  (un `.docx` de nueve páginas: 4,8 s en lugar de 10,7). Los marcadores del
  PDF y sus enlaces a los títulos quedan iguales.
- Varios documentos elegidos a la vez en el gestor de archivos (Word,
  Markdown, OpenDocument...) se abren todos, cada uno hecho PDF a su turno;
  antes solo se abría uno. La entrada del menú da todos los archivos a un
  solo arranque (`%F`), y el programa en segundo plano abre lo que recibe
  uno tras otro, así que un archivo que llega mientras otro se convierte lo
  espera.
- La AppImage abre su ventana en sistemas sin las bibliotecas de X11 que Qt
  6.5 y posteriores necesitan: en un Ubuntu 22.04 recién instalado, que no
  trae `libxcb-cursor`, `libxcb-icccm`, `libxkbcommon-x11` ni otras cinco,
  terminaba enseguida con “no Qt platform plugin could be initialized”.
  Ahora las lleva, de Debian 10 (fijadas por su SHA-256, con sus avisos de
  copyright), en `opt/x11-libs/`, y `packaging/appimage/x11_libs.py`, al
  final del `sitecustomize.py` de su Python, carga cada una solo si el
  sistema no la tiene (`libxkbcommon` y su biblioteca x11, juntas); el
  `.deb`, hecho de la AppImage, las usa igual.
- El depósito de Zenodo lleva el código de la etiqueta en un `.zip`
  (`py-pdftools-VERSIÓN-source.zip`, hecho con `git archive`, con los
  manuales), con su firma, un `SHA256SUMS` firmado y la clave pública; antes
  era un `.tar.gz`. `tools/zenodo.py` sigue aceptando un depósito con
  `.tar.gz`, como los borradores de antes.

## 1.63.0 — 2026-12-17

- Archivo > Abrir reciente comprueba si sus documentos siguen ahí solo al
  abrirse; antes lo hacía tras abrir cada PDF, y un reciente en una carpeta
  de red ausente podía demorar la apertura varios segundos.

## 1.62.0 — 2026-12-17

- Herramientas > Índice de palabras y `py-pdftools find-words`: “En orden
  alfabético” (`--sort`) ordena también el informe detallado; antes solo
  ordenaba la lista.
- **Herramientas > Índice de palabras trabaja como en pdf-word-finder
  1.7.** Las opciones del informe (la página en el archivo, el orden
  alfabético, detallado, el contexto) redibujan el resultado al momento,
  sin buscar de nuevo; las de la búsqueda buscan otra vez solas, sobre el
  texto ya leído. Los términos van en negrita, y cada aparición se resalta
  en los fragmentos de contexto. La numeración del documento se muestra al
  abrir (“245 páginas, numeradas i–xii, 1–233”); una barra cuenta las
  páginas leídas, y Cancelar (o Esc) detiene la lectura; el resumen va
  bajo el resultado. Ctrl+Intro o F5 busca, Ctrl+L lee una lista, Ctrl+S y
  Ctrl+Mayús+S guardan el texto y el CSV, F1 explica cómo escribir los
  términos; las opciones se recuerdan para la vez siguiente.

## 1.61.0 — 2026-12-17

### Nuevo

- **Ver > Disposición de página > Página a página**: lo contrario de
  Desplazamiento continuo, con nombre, en un grupo con él; una de las dos
  está siempre tildada, de modo que el menú muestra cómo se desplazan las
  páginas.
- La disposición de página en uso aparece a la derecha de la barra de
  estado (“2 páginas lado a lado · portada aparte · página a página”); un
  clic allí abre las entradas de Ver > Disposición de página que la
  cambian.
- **Un menú de la bandeja más completo**: además de Ventana nueva y Salir,
  el menú del icono de la bandeja tiene Abrir…, un submenú Documentos
  recientes con los últimos documentos abiertos (cinco al principio;
  Configuración > General > Documentos recientes en el menú de la bandeja
  dice cuántos, o ninguno), Configuración…, Manual de usuario, Novedades…
  y Acerca de py-pdftools.
- El lugar marcado (Marcar este lugar, Ctrl+M) es una raya azul en la
  barra de desplazamiento, y con el menú abierto Ir a la marca, Vista
  anterior y Vista siguiente dicen la página a la que van (“Ir a la marca
  (página 140)”).
- El menú del botón de una herramienta (con un clic derecho) tiene
  Mantenerla elegida, la casilla de Propiedades de la herramienta a mano,
  y una herramienta que sigue elegida después de una anotación lleva un
  pequeño alfiler en su botón.
- Al empezar por primera vez una versión nueva, un aviso sobre las páginas
  señala Ayuda > Novedades, una sola vez; Configuración > General >
  Después de una actualización, decir qué hay de nuevo lo desactiva.
- Teclas nuevas para los miembros de familias que no tenían: Mayús+F12
  para Ver > Paneles > Capas (junto a F12 de Marcadores), Alt+Mayús+Abajo
  y Alt+Mayús+Arriba para Marcador siguiente y anterior (como Alt+Abajo y
  Alt+Arriba para las anotaciones), F2 para Archivo > Este archivo >
  Renombrar; en el panel Marcadores, F2 sigue cambiando el nombre del
  marcador.
- Archivo > Pestañas tiene Pestaña siguiente y Pestaña anterior (Ctrl+Tab,
  Ctrl+Mayús+Tab), Cerrar las otras pestañas, Mover a la otra vista
  dividida y la lista de los documentos abiertos (el visible marcado, los
  que tienen cambios sin guardar con *).
- Configuración pone en negrita la etiqueta de cada ajuste que no está
  como al principio, y Mostrar solo lo que cambié, junto a la casilla que
  busca un ajuste, atenúa los demás.
- La barra de estado dice, junto a la disposición, cada ajuste de la vista
  activo que oculta parte del documento y se guarda de una sesión a otra:
  “Sin imágenes”, “Anotaciones ocultas”, “Solo las de la lista” (con el
  panel cerrado), “Colores de lectura”, “Brillo cambiado”, “Girada 90°”;
  un clic en la palabra lo desactiva.
- Ver > Disposición de página tiene Disposición de siempre, que dispone el
  documento como se abren los nuevos (sin girar), y Usar esta disposición
  para los documentos nuevos, que hace suya la que se ve: cada documento
  se abre como se dejó, y eso no se decía en ninguna parte.
- Ayuda > Mensajes recientes (o un clic en la barra de estado) muestra los
  últimos 30 mensajes de la barra de estado, el más nuevo primero, cada
  uno con su hora: se iban a los pocos segundos.
- Imprimir: la pestaña Opciones de py-pdftools tiene Páginas, que admite
  páginas y rangos (“1-3, 7”) en lugar del rango único de la primera
  pestaña, Las páginas elegidas cuando hay varias elegidas en las
  miniaturas, y Vista previa, las hojas como saldrán.
- Ver > Disposición de página > Motor de dibujo cambia el motor solo del
  documento a la vista, hasta que se cierra (los demás conservan el de
  Configuración), y Archivo > Propiedades del documento dice cuál lo dibuja.
- Un documento que se abre más allá de su primera página lo dice en un
  aviso (“Abierto donde se dejó (página 40)”) con Ir al principio, y el
  principio entra en el historial, así que Vista anterior (Alt+Izquierda)
  lleva allí también.
- **Desplazar los dos lados juntos** (Archivo > Pestañas, y el clic derecho en
  una pestaña): en la vista dividida, el otro lado sigue al que se
  desplaza página a página, con la distancia de páginas que había entre
  ellos al activarlo; para una traducción junto a su original.
- **Abrir una segunda vista** (Archivo > Pestañas, y el clic derecho en una
  pestaña): el mismo documento al otro lado de la vista dividida, en la
  misma página, para leer las notas del final junto al texto; lo que se
  anota, deshace o guarda en cualquiera de las dos es lo mismo, y lo
  guarda la primera; las páginas se cambian solo en la primera, y la
  segunda la sigue.

### Cambios

- Ver > Disposición de página > De derecha a izquierda queda en gris con
  una página por fila, donde no cambia nada, como ya lo estaba Mostrar la
  portada aparte; su marca se conserva para cuando vuelvan a estar lado a
  lado.
- Ver > Disposición de página tiene Sin girar, Girada a la derecha, Cabeza
  abajo y Girada a la izquierda, con el giro de la vista en uso marcado
  (siempre uno): Girar la vista solo sumaba 90°, y una vista girada, que
  se guarda con cada documento, no se decía en ninguna parte.
- Ver > Colores de lectura > Brillo y contraste está marcado mientras los
  niveles no son los normales (se guardan de una sesión a otra), y Brillo
  y contraste normales, debajo, los devuelve sin abrir el diálogo.
- Los cuatro ajustes y Tamaño real son un grupo en el menú Ver, con marcas
  de opción, pues solo uno vale a la vez, y Tamaño real queda marcado
  mientras el zoom es el suyo; en Ver > Disposición de página una línea
  separa las vistas de Mostrar la portada aparte, De derecha a izquierda y
  las casillas de debajo.
- Ver > Pantalla completa (F11) se llama Presentar desde esta página,
  pareja de Presentar desde la primera página (Mayús+F11), de modo que
  Pantalla completa para leer (Ctrl+F11) es la única pantalla completa por
  su nombre; las teclas no cambian.
- Editar > Seleccionar todo en esta página (Ctrl+A) dice, mientras el menú
  está abierto, qué seleccionará: Seleccionar todo el texto de esta página
  con Seleccionar texto, Seleccionar todas las anotaciones de esta página
  con las demás herramientas.
- La barra de búsqueda y Buscar y resaltar hablan igual: Sin distinguir
  acentos del diálogo es Distinguir acentos, como en la barra, y
  Distinguir mayúsculas, Palabras completas y Distinguir acentos son las
  mismas opciones en los dos, marcadas como se dejaron en uno u otro; la
  barra tiene Palabras completas en su menú ⋯.
- Una búsqueda que da la vuelta lo dice: pasado el último lugar hallado,
  Siguiente en la barra de búsqueda va al primero con una flecha en
  círculo delante del recuento y “Desde el principio otra vez” en la barra
  de estado (“Desde el final otra vez” hacia atrás); Anotación siguiente y
  anterior (Alt+Abajo, Alt+Arriba) lo dicen también en la barra de estado.
- Acercar y Alejar (Ctrl++, Ctrl+-) van al siguiente valor de la lista de
  la casilla del zoom, de modo que 87 % pasa a 100 % y luego a 125 %, no a
  109 % y 136 %; Ctrl con la rueda sigue acercando en cualquier medida.
- Las anotaciones nuevas siempre tienen autor: con Configuración > General
  > Autor vacío, se escribe el nombre completo de la cuenta (o el de
  usuario), y la casilla lo muestra en gris.
- Configuración > Barras de herramientas hace la lista de las barras del
  modo, marcadas las que se ven, y Ver > Paneles termina con los paneles
  del modo en uso, bajo su nombre (Etiquetas de página en Foliar, Marcas
  de censura, OCR): una barra oculta o un panel cerrado solo volvían con
  un clic derecho en una barra.
- Archivo > Abrir reciente distingue sus documentos: un nombre que
  comparten dos va con su carpeta (“notas.pdf [~/Tesis]”), un archivo que
  ya no está queda en gris y Quitar los que faltan lo saca, y los
  documentos fijados en la pantalla de inicio van primero; el clic derecho
  en la pantalla de inicio abre además un documento en una pestaña nueva,
  o su carpeta.
- Aplanar anotaciones (si se escriben los comentarios), Limpiar las
  páginas escaneadas (sus opciones) y En gris o CMYK (los colores)
  recuerdan las elecciones de la última vez; qué anotaciones y qué páginas
  se preguntan de nuevo.

### Correcciones

- Ctrl+A (Seleccionar todo en esta página), Ctrl+G (Agrupar) y las demás
  entradas de Editar que dependen de la página o de la selección ya no se
  quedan en gris después de abrir el menú: quedaban como estaban entonces,
  y sus teclas no hacían nada hasta abrirlo otra vez; con Seleccionar
  texto, Seleccionar todo ya no está en gris en una página sin
  anotaciones.
- Los textos que nombran una tecla dan la que está en uso: el menú ⋯ de la
  barra de búsqueda decía que Buscar y resaltar era Ctrl+F (es
  Ctrl+Mayús+F; Ctrl+F es la barra), y la pantalla de inicio y tres
  consejos de Configuración nombraban teclas fijas (Ctrl+Mayús+P, Ctrl+O,
  F1, F4, Ctrl+Q) que un perfil de teclas o Configuración > Atajos pueden
  haber cambiado; una orden sin tecla se nombra sin ella.
- Un documento dejado en Ajustar al alto o Ajustar al contenido visible se
  abre otra vez así, como con Ajustar a la página y al ancho (volvía como
  un porcentaje); Configuración > Documentos > Zoom inicial ofrece también
  esos dos ajustes.
- Sin documento, las órdenes que actúan sobre uno quedan en gris (unas
  setenta: Ajustar al alto, Tamaño real, Girar la vista, Ir a la página, las
  copias de Guardar una copia, Exportar, Proteger, Firmar, las revisiones de
  Herramientas, Pantalla completa...): no hacían nada, o decían algo falso;
  los ajustes de la vista quedan como estaban.
- Guardar una copia > Como otra versión de PDF, En gris o CMYK, En colores
  de lectura, Con todas las fuentes incrustadas, Con el texto como
  contornos y Linealizada, y Exportar > Páginas como imágenes, preguntan
  “¿Guardar antes los cambios?” cuando hay cambios sin guardar, como ya lo
  hacían Con tamaño reducido y Con las páginas como imágenes: se hacen del
  archivo tal como está guardado, y los cambios faltaban en ellas sin
  aviso.
- Las casillas que contienen texto se miden por el texto, no en píxeles,
  de modo que crecen con Configuración > Aspecto > Tamaño de la interfaz:
  la casilla de la página de la barra (una etiqueta como “xxxviii” se
  cortaba), el recuento de la barra de búsqueda, los campos de formulario
  de varias líneas y las listas, la casilla del comentario y las
  respuestas, los valores de Brillo y contraste y la lista de idiomas del
  OCR.
- Las miniaturas de las páginas y las portadas de la pantalla de inicio se
  dibujan con todos los píxeles de la pantalla: con una escala de 2 se
  dibujaban a la mitad del tamaño y se estiraban, borrosas.

## 1.60.0 — 2026-12-16

- **Ver > Disposición de página > Vista de una página** (Ctrl+Shift+1):
  una página por fila, sin otra a su lado; queda tildada siempre que no
  lo esté ninguna de las vistas de páginas lado a lado, de modo que el
  menú muestra siempre la disposición en uso.

## 1.59.0 — 2026-12-14

- Un documento abierto desde el gestor de archivos, con el programa en
  segundo plano y las pestañas activadas, aparece unos 100 ms antes: su
  pestaña es la ventana que se tiene preparada, ya no una nueva hecha en
  ese momento.
- Un documento abierto desde el gestor de archivos, con el programa en
  segundo plano, le llega unos 100 ms antes: el arranque que se lo pasa ya
  no carga Qt ni PyMuPDF para hacerlo. Con el cambio anterior, la primera
  página del manual se dibuja unos 115 ms después del clic, donde antes
  tardaba 330.
- El mensaje de un documento abierto con miles de anotaciones ya no
  cuenta, por un momento, solo las leídas hasta entonces.

## 1.58.0 — 2026-12-14

- Un documento con miles de anotaciones abre antes: se leen primero las
  de las páginas donde se abre, y las demás poco a poco mientras se dibuja
  su primera página (en uno con 5158, la primera página en 0,6 s en lugar
  de 1,2). Lo que las necesite todas antes de eso (un cambio, guardar, el
  panel Anotaciones) hace leer el resto de una vez.
- Los documentos con miles de anotaciones se desplazan con fluidez: el
  globito de una anotación con comentario ya no hace que cada repintado
  recorra todas las anotaciones del documento (un paso del desplazamiento
  en 3 ms en lugar de 26; del zoom, en 4 en lugar de 35).
- El programa arranca antes (unos 80 ms, con un archivo de configuración
  de cierto tamaño): el archivo de los ajustes se lee una vez, y de nuevo
  solo cuando cambia, ya no unas cincuenta veces mientras se arma la
  ventana.

## 1.57.1 — 2026-12-14

- Una ventana cerrada justo después de abrir un documento ya no da un
  error: lo que espera a su primera página desde la 1.57.0 (los marcadores
  y las miniaturas), y otro trabajo dejado para un momento después
  (juntar las barras de herramientas tras arrastrarlas, entre otros), se
  descarta con la ventana. En las pruebas corridas una tras otra, el diálogo
  del error esperaba para siempre.

## 1.57.0 — 2026-12-13

- La extensión de Firefox tiene una versión propia, que sube solo cuando
  cambia su código, y viene solo con las versiones publicadas en que
  cambió; las notas de las demás dicen cuál tiene la última.
- Un documento se abre antes: primero se piden sus páginas a la vista, y
  después se llenan los marcadores y las miniaturas (los marcadores antes,
  si algo los necesita); un documento cuyas únicas anotaciones son enlaces
  se dibuja desde su archivo, sin una copia a la que se le quitan.
- La ventana se construye antes: lo que nota un lápiz cerca de una pantalla
  táctil se instala un momento después del arranque, y no mira los miles de
  eventos de construir la ventana.

## 1.56.0 — 2026-12-13

- Herramientas > Aplicar pasos a varios archivos: la barra avanza dentro de
  cada paso de cada archivo, en los pasos que pueden decir cuánto llevan
  (los colores, los contornos, los colores de lectura, las fuentes), y
  nombra la parte del paso en que va. Lo que dice un trabajo largo se guarda
  ahora aparte en cada hilo: un trabajo hecho en la ventana a la vez no toma
  los avisos de los pasos, ni ellos los suyos.

- Leer páginas escaneadas con OCR, una copia con búsqueda, medir las páginas
  escaneadas antes de limpiarlas y descargar lenguas de OCR muestran el
  mismo recuadro que los demás trabajos largos: los pasos (una copia con
  búsqueda tiene tres: leer, escribir el texto leído, escribir el archivo,
  cada uno con lo que debería tardar), la cuenta, el tiempo y lo que queda.
  Una descarga cuenta sus kilobytes, y con varias lenguas cada una es un
  paso.

- Aplicar las censuras, y comprobarlas, cuenta las páginas, y escribir el
  archivo es un paso propio; quitar la información oculta nombra sus dos
  pasos; cambiar los colores y buscar texto solo cubierto cuentan las
  páginas. Cada paso pesa lo que debería tardar con ese documento (los
  recuadros y las imágenes bajo ellos, los objetos del archivo), medido con
  el manual y un libro escaneado: la barra va a pocos puntos del tiempo.

## 1.55.0 — 2026-12-13

- Una copia más pequeña, como la hace PDFCraft: una imagen que se ve más de
  una vez se mide donde se ve más grande (se medía donde se veía más
  pequeña, y salía borrosa donde se veía mayor); las imágenes en blanco y
  negro, y las de solo píxeles blancos y negros, se guardan en CCITT G4, sin
  pérdida, y se dibujan a 300 ppp por encima de 450 (no las tramas de
  semitono); las imágenes diminutas no se pasan a JPEG, las CMYK conservan
  sus colores, y los JPEG se escriben con sus propias tablas de Huffman; se
  quitan las miniaturas, las imágenes alternativas, las imágenes nombradas
  pero nunca dibujadas, y los flujos en LZW y en ASCII; las imágenes sin
  pérdida llevan los predictores de PNG cuando las hacen más pequeñas.
- Los trabajos largos (una copia más pequeña, las páginas como imágenes, el
  texto como contornos, combinar, la copia de lectura, las fuentes
  incrustadas, la copia para pantallas pequeñas) dicen en qué paso van, y su
  barra cuenta el trabajo entero, cada paso con su peso, en lugar de
  llenarse con el primer paso y quedarse quieta mientras se escribe el
  archivo. Una copia más pequeña pesa cada paso por lo que debería tardar
  con ese documento (por el tamaño de sus imágenes y flujos), y sus imágenes
  cuentan por sus píxeles; ya no decodifica todas las imágenes solo para
  medir su resolución, lo que dejaba la barra quieta medio minuto con un
  libro escaneado. El recuadro muestra el tiempo transcurrido y una
  estimación de lo que le falta al paso; un paso que no se puede medir lo
  dice.

## 1.54.0 — 2026-12-11

- La copia para pantallas pequeñas de un escaneo con OCR: el escaneo que hay
  bajo el texto ya no se pone como imagen, y los espacios altísimos que
  escriben algunos programas de OCR ya no hacen de cada línea un título. Las
  páginas cuyas líneas cruzan ambas columnas se leen una columna tras otra, y
  los encabezados también se reconocen en las páginas giradas.
- Un ajuste elige la herramienta de siempre (Configuración > Documentos >
  Herramienta de siempre): con la que se abre un documento, en el modo Leer,
  y la de entrar en otro modo, y a la que vuelve Esc desde una herramienta
  que dibuja. Al principio es Seleccionar texto; las otras son Seleccionar y
  Mano. Leer daba la Mano, y Esc, Seleccionar.
- El texto ahora se elige en su orden en las páginas guardadas de lado y
  mostradas derechas (/Rotate), como suelen estar los escaneos con OCR: las
  columnas se buscaban con las coordenadas del archivo, en las que las
  líneas van hacia abajo, y una selección tomaba una línea sí y otra no.
  Leer por columnas y la copia para pantallas pequeñas tenían el mismo error.
- El runtime de la AppImage (el pequeño programa de su comienzo) también es
  ahora una versión fija, comprobada por su SHA-256 cada vez; appimagetool
  lo tomaba de la versión cambiante "continuous", sin comprobarlo.

## 1.53.0 — 2026-12-10

- Un documento convertido en PDF (Markdown, LaTeX, HTML, reStructuredText,
  Org, un cuaderno…) ya no puede leer otros archivos del computador ni
  traer nada de la red: Pandoc lo lee en su caja de arena, se deja fuera el
  LaTeX y el HTML en bruto que traiga, una fórmula con una orden que lee
  archivos se muestra como código, y solo se usan las imágenes de la
  carpeta del documento. Hasta ahora, una línea de LaTeX en un archivo así
  podía poner en el PDF cualquier archivo que el usuario pudiera leer.
- La extensión de Firefox y su puente solo aceptan PDF: un archivo tiene
  que llamarse `.pdf` además de empezar como uno, y un PDF pedido desde
  fuera (el puente, la línea de comandos, otra ventana) solo se baja si lo
  es, aunque el sitio responda otra cosa la segunda vez. Hasta ahora una
  página web podía mandar un documento de otra clase que empezara con la
  línea de un PDF. Con *Abrir todos los PDF en py-pdftools*, si una
  pestaña manda más de tres PDF en un minuto, los demás quedan para
  Firefox. La página que cuenta hacia atrás antes de abrir un PDF solo
  obedece a una clave propia, de un solo uso, así que ninguna otra
  página puede manejarla; un enlace `file:` a otro computador se rechaza.
- Descargas: se rechaza una redirección de `https` a `http`, un nombre
  demasiado largo para el disco se acorta, y un nombre que no se puede
  escribir detiene la descarga con un mensaje en lugar de un error. El
  lanzador del puente arranca Python con `-P`, en la carpeta personal,
  para que ningún módulo de la carpeta de Firefox pase por uno de Python.
- Las exportaciones a CSV (anotaciones, datos de formularios) ponen un `'`
  delante de una celda que empieza por `=`, `+`, `-` o `@`, para que una
  hoja de cálculo no tome el texto de un documento por una fórmula; al
  leer datos de formularios de un CSV se quita de nuevo.
- Un formato de fecha de un formulario con demasiados campos, o un valor
  muy largo, podía tener ocupado el programa durante horas; las notas de
  Skim podían congelar la ventana con un texto enriquecido largo, o
  detenerla con notas que se contienen a sí mismas. Ahora se leen en un
  momento, o se rechazan.
- La contraseña de un PDF protegido ya no va en la línea de comandos de
  pdf2iso, Ghostscript, k2pdfopt ni qpdf (copias PDF/A y PDF/X, fuentes
  incrustadas, copias para una pantalla pequeña, las comprobaciones para
  la imprenta), donde cualquier usuario del computador podía leerla:
  reciben una copia descifrada, hecha en una carpeta en la que solo entra
  el usuario y borrada enseguida.
- Un archivo guardado entero tomaba por error los permisos de uno nuevo:
  uno que solo su dueño podía leer (0600) quedaba legible para todos
  (0644), y uno compartido con un grupo dejaba de estarlo. Cada archivo
  que el programa reemplaza conserva ahora sus permisos.
- Sin `XDG_RUNTIME_DIR` (tras `su`, en algunas sesiones de ssh, y siempre
  en Windows), el socket por el que un segundo arranque da sus archivos al
  programa que ya corre tenía un nombre que otro usuario del computador
  podía tomar antes, y saber así qué documentos se abrían. Ahora está en
  una carpeta del propio usuario, comprobada antes de usarla, y el
  programa se asegura de que al otro lado esté el mismo usuario; en
  Windows el nombre de la tubería lleva un secreto propio.
- Los adjuntos abiertos, las páginas copiadas y las imágenes arrastradas
  van a una carpeta privada en la caché del usuario, comprobada antes de
  usarla, en lugar de carpetas de nombre fijo en `/tmp`; las copias se
  escriben sin seguir enlaces. La entrada que arranca el programa con la
  sesión cita su orden como piden las entradas de escritorio.
- El texto de un documento se muestra como texto plano en todas partes:
  títulos, autores, asuntos y palabras clave en las propiedades,
  etiquetas de página, marcadores, campos de formularios, autores y
  respuestas de las notas, valores de los objetos, nombres de adjuntos.
  Hasta ahora Qt podía leer algunos como HTML, y mostrar otra cosa de lo
  que dice el documento. El texto enriquecido de una nota no carga nada:
  una imagen que nombrara podía leerse del disco, o en Windows de otro
  computador, lo que delata el inicio de sesión.
- Enlaces: una dirección que no es web ni de correo (otro esquema, o un
  archivo) se pregunta siempre antes de abrirla, con un aviso, aunque
  Configuración no pida preguntar; un enlace a un archivo de otro
  computador no se sigue, ni uno a un archivo sin extensión que sea un
  programa. Más clases de archivos que ejecutan algo (`.chm`, `.iso`,
  `.vhd`, documentos con macros…) no se abren desde un enlace ni desde un
  adjunto. Un archivo de SyncTeX solo lleva a una fuente que sea un
  archivo de este computador.
- Construcción y publicación: el Python y el appimagetool con que se hace
  la AppImage son versiones fijas, comprobadas por su SHA-256 cada vez
  (hasta ahora se bajaban sin comprobar); la AppImage, el Flatpak y los
  instaladores de Windows y macOS instalan las versiones exactas de
  `uv.lock`, comprobadas por sus sumas; las claves de AMO y Zenodo solo
  van a sus propios sitios, también tras una redirección; la comprobación
  de la firma del RPM falla con un RPM sin firma, y la clave con que
  comprueba es la publicada; las acciones de la integración continua
  están fijadas a sus commits.
- El instalador de Linux y macOS escribe la orden de la entrada del menú
  como la quieren las entradas de escritorio, sea cual sea el nombre de la
  carpeta, y en macOS solo quita la aplicación que hizo él.

## 1.52.0 — 2026-12-09

- Configuración > Desplazamiento, una página nueva: la velocidad de la rueda
  del ratón, su deslizamiento y cuánto dura, y la velocidad del panel táctil
  (hasta ahora en Rendimiento), con el solapamiento de Bajar una pantalla
  (hasta ahora en Documentos). Nuevo allí: la rueda puede acelerar cuando
  gira deprisa (hasta el doble o el cuádruple), y el panel táctil puede
  seguir al levantar los dedos, frenando solo (inercia). Con una página a la
  vez, la rueda avanza ahora también a la velocidad elegida. Rendimiento
  conserva Animar el zoom.
- En Wayland la rueda del ratón era lenta, y su velocidad no cambiaba nada:
  Qt da también a cada muesca los píxeles del escritorio (unos 15), y se
  tomaban por los de un panel táctil. Una muesca avanza ahora el paso de la
  rueda (tres líneas de la barra, unos 120 píxeles), a la velocidad
  elegida.
- El guion de publicación (`tools/release.py`) pone la etiqueta con
  nicolasvaughan@proton.me, la dirección de la clave de firma, como la de
  quien etiqueta, para que GitHub la muestre como verificada; los commits
  conservan la suya.
- El instalador para Linux y macOS está ahora en Python: `install/install.sh`
  solo busca un Python 3.14 o posterior (o toma el de `--python`) y ejecuta
  con él `install/install.py`, que hace el entorno, los enlaces, la entrada
  del menú o la aplicación de macOS, y los quita con `--uninstall`, como lo
  hacía el guion de shell.

## 1.51.0 — 2026-12-05

- Se quitó el escaneo: Archivo > Nuevo > PDF nuevo desde un escáner
  (scanimage de SANE), el botón Escanear de la pantalla de inicio y
  scanimage en Configuración > Programas. Archivo > Nuevo > PDF nuevo a
  partir de imágenes sigue haciendo un PDF de imágenes escaneadas.

## 1.50.0 — 2026-12-05

- Censurar > Aplicar censuras (Ctrl+Mayús+R, también en el menú del clic
  derecho de una marca) quita del documento abierto lo que hay bajo las
  marcas, en el acto, tras una sola pregunta: ninguna copia que nombrar,
  guardar ni abrir. Las marcas quedan como recuadros lisos; el resultado se
  comprueba (texto que aún se lee, marcadores que lo delatan), y Deshacer lo
  devuelve todo mientras no se guarde el documento. *Quitar también la
  información oculta* es ahora una casilla de esa pregunta. Metadatos,
  Quitar información oculta y Sanear documento también cambian el documento
  en el acto. Guardar copia censurada como PDF/A o PDF/X desaparece:
  Archivo > Guardar una copia lo hace, después de aplicar.
- Documentación: cómo hacer el instalador para Windows, paso a paso (uv e
  Inno Setup en un Windows nuevo, el código de una versión, la orden, dónde
  queda el `.exe`), en el README y los manuales; y cómo conseguirlo sin
  Windows, desde una bifurcación en GitHub (el flujo *installers*, corrido a
  mano, lo deja en el artefacto `installer-windows`).

## 1.49.0 — 2026-12-04

- Archivos para imprenta: uno que dice ser PDF/X, o tiene un perfil de salida
  de PDF/X, guarda sus anotaciones en un archivo aparte, para que el PDF no
  cambie, y lo que cambia el contenido de sus páginas (texto, imágenes,
  objetos, sellos, otro PDF debajo o encima, limpiar escaneos, recortar,
  OCR, aplanar) pregunta antes, una vez por documento. Un aviso lo dice al
  abrirlo, con un botón para tratarlo como un archivo cualquiera;
  Configuración > Anotaciones > Archivos para imprenta puede contar también
  los que tienen tintas planas o sangrado, o ninguno.
- Un PDF cuyo diccionario Info MuPDF no puede leer ya no detiene el aviso que
  se muestra al abrirlo.
- Un aviso largo sobre las páginas, con botones, ya no se corta: su texto
  tiene todo el ancho y la altura que necesita, y los botones pasan a una
  fila debajo cuando el texto no cabe en una línea a su lado.
- Mover, girar, borrar, duplicar o insertar páginas ya no vuelve a escribir los
  metadatos XMP del documento: se reescribían con otra disposición, sin su
  relleno, en cada cambio así, aunque nada en ellos hubiera cambiado.
- Un PDF cifrado con un flujo vacío (una página en blanco insertada, por
  ejemplo), guardado entero, ya no queda con ese flujo dañado (su longitud
  decía 32 bytes, y no tenía ninguno); otros programas tenían que repararlo.
- tools/printcheck.py, en el código fuente, comprueba que un archivo para
  imprenta sale entero del programa: lo que difiere entre dos PDF
  (contenido, fuentes, imágenes, espacios de color, sobreimpresión, cajas,
  perfiles de salida, metadatos, etiquetas; cada página dibujada, y con
  Ghostscript cada plancha); con --corpus, hace en copias de los PDF de una
  carpeta cada cambio que debería dejar las páginas como están, y las compara
  con los originales.
- Un PDF cuyo diccionario Info MuPDF no puede leer (un nombre con un espacio,
  como lo escriben las herramientas de algunas editoriales) ya no lo pierde al
  guardarse entero (al añadir un marcador, por ejemplo): se perdían su título,
  sus fechas, su versión de PDF/X y su clave de reventado; ahora se repara, con
  todos sus valores.
- Una página con campos de formulario, duplicada: las copias forman parte del
  formulario (un widget de un campo, otro widget del mismo; un campo que es su
  propio widget, un campo propio, con un nombre propio); antes quedaban fuera.
- Mover, borrar o insertar páginas en un documento largo ya no deja una sola
  lista plana de páginas: Ghostscript, que usan muchos flujos de imprenta, no
  podía dibujar ninguna página después de la 1021 de una lista así. El árbol
  de páginas vuelve a quedar equilibrado.
- Archivo > Este archivo > Anotaciones en un archivo aparte, un interruptor,
  también en una barra propia del modo Anotar (Guardado de las anotaciones):
  muestra si el documento abierto guarda sus anotaciones a su lado o en el
  PDF, y lo cambia enseguida. Reemplaza la casilla de este documento en
  Configuración > Anotaciones, que solo se aplicaba al aceptar la
  configuración; la de los documentos nuevos sigue allí.
- Extensión de Firefox: Segundos antes de abrir un PDF en py-pdftools, en su
  página de opciones (0 al principio). Con Abrir todos los PDF en
  py-pdftools, la pestaña cuenta antes ese tiempo hacia atrás, con Abrirlo
  ya, Verlo en Firefox y Volver ya; luego el PDF va a py-pdftools. La
  entrada del menú y el botón siguen abriéndolo enseguida.

## 1.48.0 — 2026-12-04

- Un tema de iconos cuyas carpetas de iconos de acciones están vacías, sin un
  tema heredado que las tenga, ya no se ofrece en Configuración > Apariencia ni
  en Ver > Iconos, ni se usa, ni se toma como variante oscura de un tema claro:
  un tema así le daba a una interfaz oscura los iconos claros a los que enlaza.
  ePapirus-Dark es uno, tal como lo deja un Papirus posterior (Papirus quitó
  ePapirus en 2025): elija Papirus-Dark.
- El texto seleccionado puede resaltarse con una nota en un solo paso (el
  resaltado hecho y su comentario esperando en el panel), reemplazarse, o
  recibir texto insertado tras él, desde su clic derecho y desde la barra
  pequeña junto a él, que ahora tiene también Subrayado ondulado.
- El texto se selecciona y se marca letra por letra, no palabra por palabra:
  un arrastre con Seleccionar texto, una herramienta de marcar o Censurar
  empieza y termina en los bordes entre letras más cercanos al puntero, así
  que puede marcarse una parte de una palabra; el texto de una marca así (en
  el panel, copiado, exportado) es solo el de las letras marcadas.
- Alt+arrastrar con una herramienta que marca texto marca una columna: las
  palabras dentro del rectángulo, línea por línea, como Seleccionar texto
  selecciona una.
- Con Resaltado, un arrastre que empieza lejos del texto dibuja un resaltado
  de zona, con el color del resaltado; allí el puntero es una cruz.
- Una marca sobre texto puede pasar a cubrir otro texto, con su color, su
  comentario, sus respuestas y su estado: Marcar otro texto en su lugar… en
  su clic derecho (y luego se selecciona el texto; Escape la deja como
  estaba), o, con la marca seleccionada, Marcarlo con la anotación
  seleccionada en el menú del texto seleccionado. La marca de inserción de
  un reemplazo va al nuevo final.
- Un clic de Insertar texto sobre el texto pone su marca en el borde entre
  letras más cercano al clic, al pie de la línea.
- La marca de inserción (de Insertar texto, Reemplazar texto y el menú del
  texto seleccionado) tiene la punta justo sobre la línea de base, en el
  borde entre letras, y no se arrastra ni se mueve con las flechas, como
  las marcas sobre texto.
- Nuevos valores de entrada, los que uso: el programa sigue funcionando en
  segundo plano, y Archivo > Salir también lo termina; los documentos de la
  última sesión se abren de nuevo; los documentos se abren en pestañas, con
  la barra de pestañas visible incluso con uno; memoria Alta; líneas finas
  de al menos un píxel; miniaturas guardadas en el disco; iconos de las
  barras de 22 puntos; las etiquetas de las páginas conservan su lugar al
  moverlas; recuadros de censura nuevos blancos, y la copia censurada sin
  información oculta. La configuración ya guardada no cambia.
- Con Insertar texto, el puntero sobre el texto es el cursor de texto, que
  muestra dónde irá la marca; lejos del texto sigue siendo una cruz.

## 1.47.0 — 2026-12-03

- Cada versión publicada trae también un Flatpak,
  `py-pdftools-VERSIÓN-x86_64.flatpak`: un solo archivo, que se instala con
  `flatpak install --user`, sobre el runtime de Freedesktop 26.08 (Flatpak lo
  baja de Flathub si no está), y se abre con `flatpak run
  io.github.nivaca.py-pdftools`, la ventana o, con una orden, la línea de
  comandos. Desde su caja no llega a los programas instalados fuera de ella
  (LaTeX, Pandoc, Tesseract, Ghostscript...).
- En el Flatpak, Buscar actualizaciones dice cómo instalar el nuevo; el
  arranque con la sesión y el puente de la extensión de Firefox pasan por
  `flatpak run`; y sus ventanas comparten una sola instancia, como en lo demás.
- El icono del programa en SVG empieza por el dibujo, no por un comentario,
  que hacía que las herramientas de AppStream lo tomaran por otra cosa.

## 1.46.0 — 2026-12-02

- La página de opciones de la extensión de Firefox tiene una lista de sitios
  que siempre quedan para Firefox: con *Abrir todos los PDF en py-pdftools*
  activada, un PDF de uno de ellos, o abierto desde una de sus páginas, se
  ve en Firefox. Uno por línea; un nombre vale también para sus subdominios,
  y `*` vale por cualquier parte de un nombre (`*microsoft*`). El elemento
  del menú y el botón los siguen mandando a py-pdftools.

## 1.45.1 — 2026-12-02

- La extensión de Firefox dice que en Android su mínimo es Firefox 142, el
  primero que entiende su declaración de recogida de datos
  (addons.mozilla.org advertía con 140). En Android no hace nada, de todos
  modos: Firefox allí no tiene mensajería nativa.

## 1.45.0 — 2026-12-02

- Renombrar… (Archivo > Este archivo > Renombrar) está también en el menú
  contextual de la pestaña de un documento.
- Un documento que dice seguir PDF/A, PDF/X, PDF/UA o PDF/E (en sus
  metadatos XMP o, en los PDF/X antiguos, en su información de documento) lo
  dice al abrirse, en el aviso sobre las páginas, con un botón a Propiedades
  del documento: los cambios que se guarden en él, también las anotaciones,
  pueden hacer que deje de cumplir lo que declara. Propiedades del documento
  muestra las normas que declara (PDF/A-2b, PDF/X-4…), que no mostraba.
- Configuración se abre en la pestaña que se vio la última vez desde que
  arrancó el programa (en cualquiera de sus ventanas), no siempre en
  General; una sesión nueva empieza otra vez en General.

## 1.44.1 — 2026-12-02

- El espacio detrás de las páginas era azul claro (#98acd4) en una ventana
  con el Qt de pip (una copia del código fuente, `pip install`, o el puente
  de Firefox instalado desde una) junto a un tema oscuro de KDE: ese Qt no
  tiene el estilo de KDE e inventa su propio color oscuro. Ahora un color
  oscuro que no es más oscuro que el de la ventana deja el sitio al de la
  ventana, oscurecido.
- La extensión de Firefox pide Firefox 140, el primero que entiende su
  declaración de recogida de datos (addons.mozilla.org advertía con 128).
- El diálogo de una descarga mostraba la cuenta dos veces (“120 de 800” y
  “120 de 800 KB”): ahora una, en KB. Una descarga cuyo tamaño el sitio no
  dice muestra cuántos KB han llegado, que no mostraba en absoluto.
- Un PDF mandado desde Firefox podía hacer abortar la ventana en el acto,
  con un PySide6 instalado con `pip install --user`: el RPM corre Python con
  `-sP`, que deja fuera `~/.local`, pero el puente arrancaba la ventana sin
  ellas, y las piezas de Qt venían de dos versiones. Todo Python que el
  programa arranca (la ventana desde el puente, PDF/A, la imposición, el
  arranque al iniciar sesión) conserva ahora las opciones del que corre.

## 1.44.0 — 2026-12-02

- La extensión de Firefox da la dirección del PDF a py-pdftools, cuya
  ventana lo baja, con su avance y Cancelar, las comprobaciones de Archivo >
  Abrir un PDF en línea y la opción de ClamAV. Solo cuando el sitio no da el
  PDF sin el navegador (una página de inicio de sesión; se piden sus
  primeros bytes, sin cookies) lo baja Firefox, con las cookies del sitio,
  como antes; y siempre en una ventana privada. Un aviso dice entonces por
  qué lo baja Firefox: el sitio pide iniciar sesión (una página de inicio, o
  401/403, como los PDF de los socios de TUGboat), o py-pdftools no pudo
  llegar a él.
- Una opción de la extensión de Firefox, *Abrir todos los PDF en
  py-pdftools* (en su página de opciones, desactivada al principio): cuando
  una pestaña va a mostrar un PDF, lo abre py-pdftools, antes de que Firefox
  baje nada, y la pestaña vuelve a la página de la que venía (o se cierra,
  si se abrió para el PDF). Firefox pide el permiso que hace falta solo al
  activar la opción. Las ventanas privadas y los PDF dentro de las páginas
  quedan para Firefox. La extensión pide ahora Firefox 128.

## 1.43.0 — 2026-12-02

- Archivo > Abrir un PDF en línea baja un PDF desde su dirección web a la
  carpeta de descargas y lo abre; lo mismo hacen una dirección en la línea
  de comandos (`py-pdftools-gui https://…/articulo.pdf`) y un enlace
  arrastrado desde el navegador. Solo http y https, con los certificados
  comprobados, hasta 2 GB, y una página web mandada en lugar del PDF (una de
  inicio de sesión) se rechaza. Una opción nueva (Configuración >
  Documentos, desactivada al principio) examina el archivo con ClamAV antes
  de abrirlo: una amenaza se borra, y un archivo que no se pudo examinar se
  guarda pero no se abre. Una dirección ya bajada antes ofrece su copia de
  la carpeta de descargas: abrirla, o bajarla otra vez.
- Ayuda > Buscar una orden halla las órdenes de todos los modos, no solo las
  del modo en uso; una de otro modo dice cuál, y elegirla pasa a ese modo y
  la ejecuta allí. La paleta también se abre y busca antes: lo que encuentra
  cada orden se prepara una vez, no a cada tecla, y la lista de los ajustes
  se guarda entre una vez y otra (su primera apertura tardaba unos 200 ms;
  ahora, unos 30). Además se guarda de una vez a otra y no se vuelven a
  llenar los menús ya llenos: entonces se abre en unos 5 ms. Escape la
  cierra (el Escape de la ventana, Deseleccionar todo, se llevaba la tecla).
- Una extensión de Firefox, “Abrir en py-pdftools” (`firefox/`, empaquetada
  por `tools/bundle-firefox.py`): *Abrir el enlace en py-pdftools* en el
  menú de los enlaces, y un botón para el PDF que muestra la pestaña.
  Firefox baja el archivo, con las cookies del sitio, y lo da por su
  mensajería nativa al puente, que solo acepta la ruta de un PDF de verdad,
  lo examina con ClamAV si Configuración > Documentos lo pide, y lo abre en
  la ventana. El RPM y el .deb instalan el puente para todos;
  `py-pdftools firefox-bridge install` lo instala para un usuario (AppImage,
  pip, código fuente). Cada versión trae la extensión firmada por Mozilla
  (`tools/amo.py`, sin listar en addons.mozilla.org).
- Archivo > Revertir pasó a Archivo > Este archivo, junto a las demás
  órdenes del archivo.
- Cerrar una ventana de pestañas con su ✕ guarda todos sus documentos para
  abrirlos la vez siguiente (Configuración > General): solo quedaba el de la
  última pestaña. Salir ya los guardaba todos.

## 1.42.3 — 2026-12-02

- Un documento con muchos enlaces se abre antes: los enlaces se leen con las
  funciones de MuPDF, y solo se buscan los destinos con nombre que usan (el
  manual, con 771 enlaces, leía sus anotaciones en 45 ms; ahora, en 20).

## 1.42.2 — 2026-12-01

- Las versiones se publican solo en GitHub; el repositorio de Codeberg ya no
  se mantiene al día.
- tools/bundle-appimage.py prueba la AppImage nueva por su ruta completa: la
  prueba corre desde otra carpeta, donde la ruta relativa de `--output` no
  se hallaba.

## 1.42.1 — 2026-12-01

- En español, “línea de comandos” en lugar de “línea de órdenes”, en la
  interfaz y en la documentación.

## 1.42.0 — 2026-12-01

- Un documento abierto en lugar de otro ya no oculta y muestra un instante
  las miniaturas: la vista cambiaba dos veces de ancho, y en Windows un
  ajuste podía rehacerse después de un zoom elegido a mano.
- Ayuda > Novedades… lleva sus puntos suspensivos, como las órdenes que abren
  una ventana.
- Nueve temas más, en Ver > Tema y Configuración > Aspecto: Breeze y Breeze
  oscuro (los colores de KDE), Adwaita y Adwaita oscuro (los de GNOME),
  Gruvbox claro y oscuro, Catppuccin Latte y Mocha, y Drácula; sea cual sea el
  tema del escritorio, y con la variante oscura de los iconos en los oscuros.
- La primera página de un documento abierto con el programa llega antes,
  unos 70 a 80 ms: los nombres que el tema de iconos no tiene se recuerdan
  entre sesiones (preguntar de nuevo por cada uno costaba hasta 13 ms), y los
  procesos que dibujan se preparan mientras esperan (lo que dibujar usa, y el
  documento mismo, abierto mientras la ventana lo abre).
- tools/bundle-installer.py escribe los instaladores de Windows y macOS en
  build/installers/, ya no en dist/ (que guarda solo los paquetes que se
  publican).
- Los documentos recientes de la pantalla de inicio están desactivados al
  principio (Configuración > Documentos > Mostrar los archivos recientes en
  una ventana sin documento): dibujar sus primeras páginas ocupaba al
  programa unos 40 ms cada una al arrancar. Sin ellos, una ventana vacía
  muestra los botones de las tareas y cómo abrir un documento.
- Con ese ajuste desactivado, una ventana sin documento ya no deja de
  arrancar (desde 1.40.0); y los botones de las tareas se ven también en la
  primera ventana.

## 1.41.0 — 2026-12-01

- Pueden elegirse varios marcadores a la vez (Mayús+clic, Ctrl+clic,
  Ctrl+A o Elegir todos los marcadores en el panel), y borrarse, moverse,
  sangrarse o cambiar de estilo juntos; siguen elegidos tras un cambio.
- Las miniaturas quedan a la misma distancia unas de otras: cada una toma
  la altura de su página, y una página apaisada o estrecha ya no deja un
  hueco mayor encima.
- Un panel táctil desplaza exactamente lo que se mueven los dedos, de
  manera uniforme: iba tres veces más lejos, a saltos desiguales.
- Configuración > Atajos > Teclas como las de: las teclas de Okular, Skim,
  Evince y Papers, o SumatraPDF, para las órdenes que aquí hacen lo mismo,
  tomadas de sus propias fuentes; las habituales vuelven con py-pdftools.
- Los documentos se abren en el modo Leer, sea cual sea el modo en uso
  (Configuración > General > Abrir los documentos en: El modo en uso, como
  antes); el mismo documento abierto de nuevo conserva su modo.
- Una sola flecha en Herramientas del ratón para las tres maneras de
  elegir: su menú tiene Seleccionar (anotaciones), Seleccionar objetos (el
  contenido de la página misma) y Seleccionar texto; muestra la que está en
  uso. Los botones aparte de Seleccionar y Seleccionar objetos dejan las
  barras de Anotar y Editar PDF; las teclas V, Mayús+V y X siguen.
- Configuración > Rendimiento: la velocidad de la rueda y del panel táctil
  (en por ciento), y cuánto dura el deslizamiento de la rueda (más suave o
  más rápido).

## 1.40.0 — 2026-12-01

- El instalador para Windows y la imagen de disco para macOS vienen ahora
  solo con algunas versiones; para una publicación sin ellos, el README
  dice qué usar.
- En Windows, Archivo > Guardar una copia > Para una pantalla pequeña vuelve
  a guardar: el archivo recién escrito seguía abierto y no se podía poner en
  su sitio.
- En macOS, pellizcar el panel táctil acerca la página en torno a los dedos:
  lo hacía en torno a un punto a la altura de una barra de herramientas.
- La pantalla de inicio oculta el panel de miniaturas: sin documento no
  tenía nada que mostrar. Vuelve con un documento, y F7 conserva su ajuste.
- Vaciar la lista, en la pantalla de inicio, pregunta antes de olvidar los
  documentos recientes.
- Los objetos de la página movidos con Seleccionar objetos ya no
  desaparecen. Una imagen o una línea cortada a su propio marco, como las
  escriben Google Docs, Chrome y macOS, dejaba atrás su marco y se
  ocultaba; ahora lo lleva consigo. Un objeto sacado de una zona que la
  página corta (una columna, los márgenes) se dibuja de nuevo al frente,
  libre de ella. El texto también puede cambiar de tamaño y girarse, y lo
  que se trae al frente o se envía al fondo conserva su transparencia y su
  recorte.
- Editar texto conserva la fuente, el tamaño y el color del texto. Las
  palabras nuevas se escriben en el texto mismo de la página, en las mismas
  líneas: solo se escriben de nuevo las que cambian, las letras que quedan
  como estaban conservan su aspecto (una palabra en cursiva sigue así) y lo
  que sigue no se mueve. Una letra que la fuente del archivo no tiene va en
  la fuente estándar de su familia, solo en esa palabra. Antes, todo el
  bloque se componía de nuevo, a menudo en otra fuente y más pequeño.
- El texto editado nunca pasa de los márgenes: un párrafo conserva su
  ancho, una línea crece solo hasta la columna siguiente o el borde del
  texto de la página, una palabra muy larga se parte, y un texto que
  bajaría más allá del texto más bajo de la página no se escribe. Una letra
  que el subconjunto de una fuente dejó fuera (pdfTeX le da anchura) ya no
  se dibuja como nada.
- Un marcador nuevo (Ctrl+B) se nombra en el panel Marcadores, no en un
  diálogo: el panel se abre con él, su título listo para escribirse; Intro
  lo conserva, Escape conserva el de la página.
- Archivo > Nuevo > Dividir el documento… abre el diálogo de dividir desde
  cualquier modo, y el clic derecho de las miniaturas tiene Dividir el
  documento antes de estas páginas. Con páginas elegidas, el diálogo queda
  listo para dividir antes de ellas; la manera por marcadores dice cuántos
  hay del nivel elegido, y queda apagada en un documento sin ninguno.
- En el diálogo de Dividir, el primer valor de cada campo se muestra (nivel
  1 de marcadores, 1 página, 0,1 MB), no “no”.
- Editar > Páginas, en cualquier modo: todo lo que hace el clic derecho de
  las miniaturas (girar, duplicar, borrar, mover, insertar, copiar o mover
  a un PDF nuevo, dividir antes de ellas, elegir páginas, OCR...), en el
  mismo orden, para las páginas elegidas o la que se ve.

## 1.39.1 — 2026-12-01

- La ayuda de la configuración está al día: Salir, en la bandeja, termina el
  programa en segundo plano, y Archivo > Salir también solo con su propio
  ajuste; el botón lateral del lápiz puede dar una herramienta mientras se
  aprieta; se explican Mis comentarios y las líneas finas de al menos un
  píxel. Los centros de software muestran el modo Editar PDF.

## 1.39.0 — 2026-12-01

- Con zoom, el marco de la parte a la vista sobre una miniatura se puede
  arrastrar, y la vista va con él.
- El texto elegido, y la imagen de una zona enmarcada con Imagen de una
  zona, se pueden arrastrar a otro programa (la imagen, también como
  archivo PNG); el marco de la zona se queda en la página tras su menú.
- Ajuste al dibujar: los puntos van a las esquinas, los puntos medios de
  los bordes y los centros de la página, de las anotaciones y de las
  imágenes cercanas; con Alt se dibuja libremente, y Editar > Organizar >
  Ajustar al dibujar lo apaga.
- El botón lateral del lápiz puede ser una herramienta mientras se mantiene
  apretado: la goma, Seleccionar, Seleccionar texto o Resaltar
  (Configuración > Anotaciones > Botón lateral del lápiz).
- Los botones de las barras se mueven sobre las barras mismas: Mayús y un
  arrastre mueven un botón, en su barra o a otra; soltado fuera de toda
  barra, deja la suya.
- Ver > Colores de lectura > Brillo y contraste: brillo, contraste y gamma de
  las páginas a la vista, para escaneos pálidos (la gamma oscurece los
  grises de las letras desvaídas, y el papel sigue blanco).
- Archivo > Guardar una copia > En colores de lectura: una copia cuyo texto y
  papel van en los colores elegidos (blanco sobre negro, amarillo sobre
  negro...), en el archivo mismo; el texto sigue siendo texto, y las
  imágenes pueden conservar sus colores.
- Archivo > Guardar una copia > Con todas las fuentes incrustadas: las
  fuentes que el documento solo nombra, incrustadas por Ghostscript; la
  copia se compara con el original (páginas, texto, anotaciones) y conserva
  sus marcadores, etiquetas y datos.
- Aplicar pasos a varios archivos: más pasos (recortar a lo impreso, gris o
  CMYK, colores de lectura, incrustar las fuentes, texto como contornos,
  sanear, linealizar, título y autor), y Vigilar una carpeta: cada PDF que
  llega allí pasa por los pasos.
- Ver > Zoom > Leer por columnas (Ctrl+Alt+C): cada columna de una página, y
  cada parte a lo ancho, tan ancha como la ventana por turno; Av Pág baja
  por ella, luego a la parte siguiente, y después a la página siguiente.
- Páginas > Separar las fotografías de esta página: fotografías, tarjetas o
  recortes escaneados juntos, cada uno hallado, enderezado y puesto en una
  página propia, en un PDF nuevo.
- Firmar digitalmente con una tarjeta inteligente, una llave USB o un
  documento de identidad (PKCS #11): la clave se queda en la tarjeta, y su
  PIN se pide al firmar (hace falta python-pkcs11: pip install
  'py-pdftools[cards]').
- Pantallas táctiles: un dedo desplaza las páginas con inercia, un golpe
  rápido de lado pasa la página (una página a la vez), y los toques no
  cuentan mientras el lápiz está cerca de la pantalla.
- Archivo > Guardar una copia > Para una pantalla pequeña: el texto compuesto
  de nuevo para un teléfono, un lector de libros o una tableta pequeña, una
  columna, letra mayor, sin márgenes, encabezados ni números de página; los
  libros escaneados, con k2pdfopt, si está instalado.
- Campos de formulario nuevos, dibujados sobre la página (Campos del
  formulario > Añadir un campo): de texto, casillas, botones de opción,
  listas, listas desplegables, fechas y campos de firma vacíos.
- Un modo nuevo, Editar PDF (Ctrl+E), cambia el documento mismo: un clic en
  un bloque de texto lo abre para cambiar sus palabras, su tamaño, su color,
  su fuente y su alineación (con su propia fuente donde se puede); texto e
  imágenes nuevos se escriben en las páginas; las imágenes se mueven,
  cambian de tamaño, giran, se voltean, se sustituyen o se borran con
  Seleccionar objetos; también los enlaces y las propiedades. Cada cambio es
  un paso de Deshacer.

## 1.38.1 — 2026-11-30

- Corregido: con el PySide6 de Fedora, el programa se rompía al terminar
  si se habían copiado páginas (Ctrl+C en las miniaturas); ahora el
  portapapeles las suelta antes. Esto dejó la 1.38.0 fuera de Copr, y por
  eso del repositorio APT y de Zenodo; esta versión los tiene todos.

## 1.38.0 — 2026-11-30

- Las miniaturas admiten arrastres: las páginas elegidas se mueven adonde
  se sueltan (con Ctrl, se copian), y una raya entre dos miniaturas muestra
  dónde; los PDF soltados entre dos insertan allí sus páginas. Un panel
  ancho muestra las miniaturas en varias columnas.
- Páginas copiadas entre documentos: Ctrl+C en las miniaturas copia las
  páginas elegidas (con sus anotaciones), Ctrl+V en las miniaturas de otro
  documento las inserta; las páginas arrastradas de las miniaturas de un
  documento a las de otro se copian allí, y una pestaña pasa al frente
  cuando se arrastran sobre ella.
- Los trabajos largos (combinar, un PDF de imágenes, copias más pequeñas,
  rasterizar, contornos, colores, exportar imágenes, libros como PDF)
  muestran cuánto llevan, “3 de 40” con el archivo o la página en curso, y
  se pueden cancelar; un archivo nuevo escrito a medias se quita, y uno que
  se estaba reemplazando queda como estaba.
- Recortar las páginas y Otro PDF encima o debajo muestran la página que se
  ve como quedará: la caja del recorte con lo que se quita oscurecido, y sus
  bordes se arrastran para fijar los márgenes; el otro PDF ya encima o
  debajo de la página.
- Lo soltado, donde se suelta: una imagen soltada sobre una página se
  vuelve un sello allí; un PDF soltado sobre un documento abierto pregunta
  si abrirlo en una pestaña, insertar sus páginas tras la página bajo el
  puntero, o combinarlo con este documento (antes se abría en su lugar).
- Configuración tiene una casilla para buscar un ajuste: los que no
  coinciden se atenúan, las pestañas sin ninguno quedan en gris, y se
  muestra la pestaña del primero hallado; la paleta de órdenes también
  lista los ajustes, y cada uno abre Configuración con él hallado.
- Los lugares hallados por Buscar se marcan en la barra de desplazamiento,
  donde están en el documento, y el que se muestra con más fuerza.
- La pantalla de inicio ofrece lo que se puede hacer sin documento: Abrir,
  Combinar archivos, PDF de imágenes, Escanear, Desde un documento y
  Ejecutar pasos.
- La contraseña de un documento protegido se pide en una página sobre el
  área del documento, que dice allí mismo si no era, y puede guardarse en
  el depósito de claves del sistema (KWallet, el anillo de GNOME, el Llavero
  de macOS, el Administrador de credenciales de Windows): el documento se
  abre luego sin preguntar. Hace falta la biblioteca keyring
  (python3-keyring, que recomienda el paquete de Fedora; pip install
  'py-pdftools[keyring]').

## 1.37.1 — 2026-11-30

- Zoom más suave: cada paso de la rueda (o de Ctrl++ y Ctrl+-) se reparte
  por igual entre sus cuadros, en vez de empezar con un salto.

## 1.37.0 — 2026-11-30

- Archivo > Salir (Ctrl+Q) cierra solo las ventanas cuando el programa
  sigue en segundo plano: sigue esperando en la bandeja, cuyo Salir lo
  termina. Una opción nueva en Configuración > General hace que Archivo >
  Salir lo termine todo, como antes.
- Corregido: en una ventana de pestañas sin documento abierto, Ctrl+Q (y
  las demás teclas de la ventana) no hacía nada: el foco se quedaba en la
  ventana de pestañas, fuera de la pestaña.

## 1.36.0 — 2026-11-30

- La pantalla completa (F11) hace zoom: Ctrl con la rueda, Ctrl++, Ctrl+-,
  Ctrl+0; con zoom, la rueda y un arrastre mueven la página, y un clic
  sigue pasándola.
- Corregido: acercar más con el zoom más alto (10 000 %) daba un error.

## 1.35.0 — 2026-11-30

- Los diálogos de copias y exportaciones (más pequeña, páginas como
  imágenes, exportar, recortar, combinar, superponer, para imprimir, PDF de
  imágenes) recuerdan sus elecciones y su tamaño; Por omisión devuelve las
  del principio.
- Anotar tiene una barra Color y grosor: los colores de la paleta y tres
  grosores, que cambian las anotaciones elegidas, o la herramienta en uso.
- Ver > Pantalla completa para leer (Ctrl+F11): ocultos los menús, las
  barras y la barra de estado, las páginas y todas las herramientas como
  están; Alt muestra los menús, Escape o Ctrl+F11 devuelve todo. F11 sigue
  siendo la presentación.
- Corregido: pellizcar para el zoom en el panel táctil de un Mac no dejaba
  bajo los dedos lo que estaba bajo ellos.
- La 1.34.0 salió sin sus instaladores de Windows y macOS (GitHub nunca dio
  una máquina al de macOS); esta versión tiene los dos.

## 1.34.0 — 2026-11-30

- Corregido: en Windows, Archivo > Este archivo > Renombrar fallaba, porque
  allí no se renombra un archivo abierto: ahora el documento se suelta
  antes, y se abre de nuevo con su nombre nuevo.
- El cuadro del zoom dice qué ajuste vale (Ajustar al ancho, Ajustar a la
  página...) en lugar de un porcentaje, que da su ayuda emergente, y Ver >
  Zoom lo marca.
- Los paneles vacíos dicen cómo llenarlos: Marcadores, en un documento sin
  ellos (Ctrl+B, a partir de los títulos, de un archivo de texto), y
  Anotaciones, con las teclas de tres herramientas.
- Los colores elegidos con Otro color… se guardan: los cuatro últimos en
  los menús de color, y todos entre los colores personalizados del
  diálogo, también al volver a abrir el programa.
- Proteger con contraseñas: una barra bajo cada contraseña dice qué tan
  sólida es mientras se escribe, y un ojo en su campo muestra lo escrito.
- Los botones laterales del ratón (Atrás y Adelante) recorren los lugares
  a los que se saltó, como Alt+Izquierda y Alt+Derecha, en cualquier parte
  de la ventana.
- Varios archivos soltados sobre la ventana, o elegidos en Archivo > Abrir,
  se abren juntos: el primero en la ventana, cada uno de los demás en una
  pestaña propia junto a él (antes solo se abría el primero). Abrir en una
  pestaña nueva también toma varios, y toda clase de documento que el
  programa abre.
- Ir a una página con el teclado: Ver > Ir a > Ir a la página
  (Ctrl+Alt+P) pone el teclado en la casilla de la página, con su texto
  elegido (un pequeño diálogo si su barra está oculta). La casilla acepta
  +5 y -5, 40 %, y una palabra del título de un marcador, cuyos títulos
  ofrece al escribir; la rueda sobre ella pasa las páginas.
- Pellizcar para acercar o alejar en un panel o una pantalla táctil,
  alrededor de los dedos.
- Configuración > Programas: dónde está cada programa de fuera (LaTeX,
  Typst, Pandoc, Tesseract, Ghostscript, veraPDF, pdftoppm, ddjvu,
  scanimage, synctex); vacío, el del PATH, que se muestra en gris. Ayuda >
  Comprobación del sistema dice dónde se halló LaTeX y los demás, y avisa
  de una ruta puesta allí donde no hay programa.
- Mayús al dibujar: un cuadrado o un círculo, y una línea o una flecha en
  pasos de 15°; Ctrl dibuja un recuadro desde su centro.
- Con texto seleccionado, la tecla de una herramienta de marcar (H, U, S,
  Q) lo marca enseguida, y la herramienta sigue siendo la de antes; 1 a 9
  lo resaltan con ese color de la paleta, y la barra pequeña de la
  selección tiene también esos colores.
- Deshacer y Rehacer dicen qué desharían o reharían (“Deshacer: Rectángulo
  añadido, página 5”), en el menú y en su ayuda emergente; hecho, lo dice
  la barra de estado, y las anotaciones devueltas se muestran un momento,
  en su página.
- Un aviso sobre las páginas dice qué se acaba de borrar, con un botón
  Deshacer: anotaciones borradas con Supr (que no decía nada), las de una
  página o todas, y páginas.
- Una copia hecha (más pequeña, para imprimir, las partes de una
  división, páginas exportadas, la copia de un formulario...) dice adónde
  fue en un aviso con Abrir en una pestaña y Mostrar en la carpeta, en
  lugar de una sola línea de la barra de estado.
- Con Configuración > Aspecto > Mostrar un consejo, las tres primeras
  veces que se elige una herramienta una línea sobre las páginas dice qué
  hacen con ella el ratón y las teclas (Mayús, Ctrl, Alt, Espacio...).
- Los botones de las herramientas muestran el color que cada una usará, en
  una franja; el puntero de los lápices es un punto de su color y su grosor
  al zoom, el de la goma un anillo de su tamaño.
- Ayuda > Manual de usuario abre el manual, que ahora va con el programa
  (una copia más pequeña, de 1,5 MB), en una pestaña; Mayús+F1 lo abre en
  la sección del modo en uso. Una ventana sin documentos recientes indica
  dónde está.
- Un documento abierto dice lo que tiene que mostraría un panel oculto
  (archivos adjuntos, marcadores, capas, firmas digitales), en un aviso
  con un botón para cada cosa; una vez por sesión.
- De un archivo abierto desde una carpeta temporal (un adjunto de correo,
  /tmp, un adjunto abierto de un PDF) se avisa, con Guardar como…: la
  carpeta puede vaciarse.
- La paleta de órdenes halla una orden por otras palabras para ella (unir,
  comprimir, desbloquear...) y por su nombre en inglés; las usadas por
  última vez van primero, y las que no pueden usarse ahora aparecen en
  gris, diciendo por qué.
- Elegir las páginas, en las miniaturas, elige también por número:
  impares, pares, las demás (la elección invertida), o una lista como
  1-20, !5-7; con varias elegidas, la barra de estado dice cuáles.
- Clasificador de páginas: Ctrl+Z y Ctrl+Mayús+Z deshacen y rehacen cada
  cambio; Alt+Arriba y Alt+Abajo mueven las páginas elegidas; Ctrl y la
  rueda cambian el tamaño, que se guarda. Ctrl y la rueda cambian también
  el de las miniaturas.
- Combinar archivos: Al principio, Al final, Por nombre (los números como
  números), Añadir los documentos abiertos, el total de páginas que tendrá
  el PDF, y en rojo lo que impide hacerlo. Nuevo PDF a partir de imágenes
  tiene también Al principio y Al final.
- Resultados de la búsqueda, en un documento con marcadores, agrupa los
  lugares hallados bajo el capítulo en que están, con cuántos.
- La barra de estado dice siempre dónde se está: el capítulo, la página de
  cuántas, y qué parte del documento. La barra de la ventana muestra el
  título del documento en lugar del nombre del archivo cuando el documento
  lo pide.
- Los documentos recientes, en una ventana sin documento, muestran cuánto
  se leyó cada uno (la página de cuántas, una barra fina), y pueden fijarse
  arriba.
- Configuración > Documentos > Mantener el lugar en la página al pasar de
  página: Página siguiente y Página anterior muestran la nueva página a la
  misma altura y del mismo lado que la que se deja, para leer con zoom.
- Imprimir: una pestaña propia en el diálogo de impresión imprime sin las
  anotaciones, al tamaño real de las páginas, y gira las apaisadas para
  llenar una hoja vertical; la impresora y las elecciones se guardan.
- Dividir: un botón para cada manera de dividir, solo con su campo activo
  (antes ganaba el primer campo lleno); Elegir… para la carpeta; Insertar
  para los campos de los nombres; y los nombres que tendrán las partes,
  dichos mientras se eligen.

## 1.33.0 — 2026-11-30

- Corregido: sin portapapeles (un sistema sin escritorio, como el que
  construye el RPM), abrir una ventana fallaba, porque la comprobación de
  una imagen para pegar no encontraba nada a qué preguntar. Por eso la
  1.32.0 no llegó a Copr, al repositorio APT ni a los instaladores de
  Windows y macOS: esta versión lleva allí sus cambios.
- Pestañas: una pestaña cuyo documento tiene cambios sin guardar muestra
  un asterisco tras su nombre (y el título de la ventana, mientras está
  delante); nunca lo hacía. Un clic con el botón del medio cierra una
  pestaña; su menú puede cerrar las otras, o las de su derecha.
- Configuración > Atajos fija la tecla de cada orden de los menús, no solo
  de las herramientas como en la 1.32.0 (cuyas notas decían cada orden):
  cada una con su lugar en los menús, un campo para buscar una orden o una
  tecla, y una tecla que ya tiene otra orden marcada en rojo al escribirla.
- Corregido: abierto desde el menú del escritorio, el programa no
  encontraba LaTeX, Pandoc u otros programas instalados en carpetas que
  solo la configuración del intérprete de órdenes añade al PATH (un TeX
  Live en /opt/texlive puesto en config.fish, por ejemplo). Ahora pregunta
  su PATH a los intérpretes instalados (Fish, Zsh, Bash), en segundo plano,
  guarda lo hallado para la siguiente vez, y busca también en las carpetas
  habituales de TeX Live.
- Los manuales decían que las páginas podían arrastrarse en las
  miniaturas, y no se puede: ahora dicen dónde sí (la lista de páginas de
  Foliar, y Herramientas > Clasificador de páginas).
- Corregido: Por nombre, en Nuevo PDF a partir de imágenes, ordenaba los
  nombres como texto (scan_10 antes que scan_2); ahora los números se
  ordenan como números.
- Dividir, y Archivo > Exportar (las páginas como imágenes, las imágenes),
  ya no escriben sobre archivos del mismo nombre sin decir nada: el
  programa pregunta si reemplazarlos, dar otro nombre a los nuevos, u
  omitir los que ya están.
- Un documento que Pandoc convierte en PDF (Markdown, Word, Org...), desde
  Archivo > Nuevo o al abrirlo, tiene su PDF ofrecido junto a él, en su
  carpeta y con su nombre, en lugar de en la última carpeta usada.

## 1.32.0 — 2026-11-29

- Herramientas > Contar las palabras: las palabras y los caracteres de la
  selección, de la página a la vista y del documento entero.
- Arreglado: en Windows, Hacer con ellos una página de índice (y
  `py-pdftools bookmarks contents`) fallaba, porque su archivo temporal
  seguía abierto.
- Propiedades del documento: el nombre del papel (A4, US Letter,
  apaisado) y, si las páginas difieren, cada tamaño con cuántas páginas lo
  tienen; y la licencia que el documento declara en sus metadatos
  (Creative Commons…).
- Ver > Disposición de página > Enmarcar los campos del formulario: un marco
  naranja alrededor de cada campo, para ver dónde escribir.
- OCR forzado: Incluso las páginas con texto visible (en el panel OCR,
  junto a Leer otra vez; `py-pdftools ocr --force`) vuelve cada una de esas
  páginas una imagen de sí misma y la lee, conservando sus anotaciones y
  campos de formulario.
- Herramientas > Imágenes y su resolución: cada imagen con su página, sus
  píxeles y su resolución tal como está puesta, en rojo las que se
  imprimirían borrosas (`py-pdftools audit --pictures --below 300`).
- Archivo > Este archivo: el PDF siguiente o el anterior de la carpeta, por
  nombre; Renombrar (sigue abierto, y sus anotaciones aparte van
  con él); y Mandar a la papelera, que abre el siguiente. Abrir la carpeta
  que lo contiene está ahí también.
- Un nombre que diga algo: si el archivo se llama `download (3).pdf` o algo
  así, Guardar como, las copias y Renombrar proponen el título del
  documento (o su título más grande).
- El panel Marcadores abre de nuevo las ramas que quedaron abiertas, para
  cada documento, y las conserva tras un cambio de él.
- Configuración > Atajos de teclado… abre la configuración en Atajos, donde
  se cambian las teclas de cada orden.
- Supr, con el foco en las miniaturas de las páginas, borra las páginas
  elegidas (una, un intervalo o sueltas), después de preguntar; el Borrar
  de su menú también pregunta.
- Ver > Disposición de página > De derecha a izquierda: las páginas lado a
  lado desde la derecha, como un libro en hebreo o en árabe, las flechas
  al revés.
- Ver > Disposición de página > Páginas a un mismo ancho: una página más
  ancha o más estrecha que la mayoría se muestra a su ancho, y se dibuja
  nítida a él.
- Ver > Disposición de página > Enmarcar las cajas de la página: las cajas
  de papel, sangrado, corte y arte que declara cada página, de puntos, cada
  una de un color.
- Archivo > Guardar una copia: Con los campos del formulario bloqueados
  (de solo lectura, con sus valores) o desbloqueados, y Sin sus firmas
  digitales (los campos de firma vaciados, para firmar de nuevo);
  `py-pdftools form lock`, `unlock`, `unsign`.
- Llenar desde una tabla (el panel Campos del formulario;
  `py-pdftools form fill-many`): el formulario lleno una vez por cada fila
  de una tabla CSV o JSON, un PDF cada una, con el nombre de una columna, o
  todas en uno.
- Archivo > Guardar una copia > Para imprimir (`py-pdftools for-print`): las
  cajas de la página dibujadas, un borrador sin imágenes, las líneas finas
  engrosadas, el texto (y las líneas) en negro, los demás colores intactos.
- Configuración > Rendimiento > Mostrar las líneas finas de al menos un
  píxel: las líneas finísimas de tablas y dibujos no desaparecen al alejar.
- Ver > Disposición de página > Ocultar las imágenes: las páginas dibujadas
  solo con su texto y sus dibujos.
- Ctrl+V pega como sello una imagen copiada en otro programa, en medio de
  la página, de media página de ancho a lo sumo.
- La ortografía en los campos de varias líneas de los formularios (el panel
  Campos del formulario), con las sugerencias del diccionario en el clic
  derecho.
- Imprimir esta zona (el menú de Imagen de una zona): solo la zona, ajustada
  a la hoja.
- Elegir las páginas (el clic derecho de las miniaturas): las que están en
  blanco, las que tienen imágenes, las que no tienen texto, las apaisadas o
  las que contienen una palabra; luego Supr las borra.
- OCR: una nota para cada página leída, la parte de sus palabras leídas con
  confianza; las páginas mal leídas se nombran y quedan elegidas en las
  miniaturas (`py-pdftools ocr --report` escribe las notas).
- Dividir: los nombres de las partes con un patrón ({name}, {n}, {first},
  {last}, {label}, {bookmark}, {date}), en el diálogo y como
  `--split-names`.
- Combinar archivos: una página en blanco tras un archivo de un número
  impar de páginas, el nombre del archivo al pie de cada página, todas las
  páginas tan anchas como la primera, y los campos de formulario de cada
  archivo aparte.
- Páginas > Vista inicial: también el panel que se muestra (marcadores,
  miniaturas, capas, adjuntos, pantalla completa), el título del documento
  en la barra de la ventana, la ventana ajustada a la página, de derecha a
  izquierda, y los marcadores abiertos hasta un nivel
  (`py-pdftools view --panel`, `--doc-title`, `--fit-window`,
  `--direction`, `--open-bookmarks`).
- Herramientas > Palabras buscadas: cada palabra buscada en la web desde
  la selección se guarda con su oración, su documento y su página, para
  repasarla; un doble clic la abre allí; borrar, exportar como CSV o como
  tarjetas para Anki.
- Herramientas > Imágenes y su resolución: un doble clic vuelve a llevar a
  la imagen (no hacía nada).

## 1.31.0 — 2026-11-29

- Los marcadores como archivo de texto: Guardar los marcadores como texto y
  Marcadores de un archivo de texto (el clic derecho del panel Marcadores),
  y `py-pdftools bookmarks show` y `set`. Uno por línea, el título, | y la
  página como la imprime el libro (o @N), dos espacios de sangría por
  nivel: un índice largo se escribe rápido en un editor.
- OCR otra vez: los escaneos que ya traen el texto pobre de un OCR anterior
  (solo texto invisible) se pueden leer de nuevo, quitando antes su texto
  viejo (Leer también otra vez… en el panel OCR, `py-pdftools ocr --again`).
  Las páginas con texto visible nunca se leen.
- Comentarios propios: escritos una vez en Configuración > Anotaciones (Mis
  comentarios), el clic derecho en una página pone uno allí como nota
  (Añadir un comentario aquí).
- Una página de índice hecha con los marcadores, al principio: con sangría,
  puntos guía y las etiquetas de las páginas, cada línea un enlace a su
  lugar (Hacer con ellos una página de índice… en el panel Marcadores,
  `py-pdftools bookmarks contents`).
- Vaciar la lista, un botón junto a los documentos recientes de una ventana
  sin documento (como al final de Archivo ▸ Abrir reciente).
- Ayuda > Novedades: los cambios de las últimas versiones, en el idioma de
  la interfaz.

## 1.30.0 — 2026-11-29

- Arreglado: el texto que el OCR escribe en un documento perdía toda letra
  fuera de Latin-1. El griego, el cirílico, el hebreo o el árabe que
  Tesseract leía bien se guardaban como puntos, sin poder buscarse ni
  copiarse. Ahora se escribe con la fuente sin dibujos de OCRmyPDF, que
  cubre todo el plano básico de Unicode. En las páginas giradas un cuarto,
  las palabras tienen ahora su largo verdadero.
- El panel de la izquierda se puede cerrar arrastrando su borde hasta el
  borde de la ventana. Cerrado, el borde queda allí, más ancho, con una
  flecha: un clic en él, arrastrarlo de vuelta, un doble clic o F7 abren
  otra vez el panel con el ancho que tenía. Abierto, el borde lleva puntos.
- Más rápido: leer documentos con miles de anotaciones (un 40 %),
  comparar documentos (unas tres veces) y hallar la tinta de una página
  (Recortar automáticamente, ajustar al contenido).
- Los instaladores para Linux, macOS y Windows toman la versión anterior de
  una biblioteca cuando la más nueva no tiene paquete listo. En 1.29.1 la
  instalación en Windows fallaba porque lxml 6.2.1 salió sin él, con Python
  3.14 como con 3.15; la causa no era Python 3.15, como decían las notas de
  1.29.1.

## 1.29.1 — 2026-11-29

- Los instaladores para Windows, Linux y macOS usan Python 3.14 cuando
  está, y uno más nuevo solo si no está: con Python 3.15, la instalación
  fallaba en Windows, porque una biblioteca que py-pdftools necesita
  (lxml) aún no tiene paquete para él.
- Una prueba arreglada para macOS.

## 1.29.0 — 2026-11-29

- Archivo > Revertir (F5): el documento como se guardó la última vez,
  preguntando antes si hay cambios. El panel Marcadores pasó a F12.
- La pantalla completa (F11) empieza en la página que se ve; Mayús+F11
  empieza una presentación desde la primera página.
- Ver > Disposición de página: tres, cuatro o seis páginas lado a lado
  (Ctrl+Mayús+3, 4, 6), y Enmarcar los enlaces y Enmarcar las imágenes.
- Una fórmula (LaTeX) como sello, con vista previa (necesita LuaLaTeX o
  pdflatex).
- El texto de una página se lee por columnas: seleccionar, copiar y el
  cursor van de una columna a la siguiente (Configuración > Documentos >
  Orden del texto).
- Archivo > Abrir la carpeta que lo contiene (también en el menú del clic
  derecho de una pestaña).
- La casilla donde se escribe una nota tiene el color de la nota, con el
  texto en negro o en blanco, el que mejor se lea.
- Abrir con, en todos los sistemas, para todo lo que py-pdftools abre:
  libros electrónicos, Markdown, Word y los demás documentos que convierte.
- Más rápido: el arranque y la apertura de documentos grandes, el
  desplazamiento (sin tirones en páginas con imágenes grandes) y la lectura
  de documentos con miles de anotaciones.
- Una página que tarda demasiado en dibujarse ya no impide dibujar las
  demás, ni hace esperar al cerrar.
- Se quitaron Leer en voz alta y Ayuda > Restablecer todos los ajustes
  (queda Configuración > Restablecer los valores de fábrica).

## 1.28.1 — 2026-11-29

- Copiar una tabla ya no hace que el programa caiga al cerrarse, en algunos
  sistemas (las pruebas del RPM fallaban allí, así que 1.28.0 no tuvo RPM
  en Copr).
- En Windows funciona una orden del editor para SyncTeX con una parte entre
  comillas.
- Pruebas arregladas para Windows y macOS.

## 1.28.0 — 2026-11-29

- Archivo > Exportar > Tablas escribe las tablas de las páginas (con reglas
  o sin ellas) en Markdown o CSV; la herramienta Imagen de una zona copia la
  tabla que contiene (`py-pdftools export tables`).
- OCR: una lista de palabras propias (Configuración > OCR > Mis palabras),
  nunca dudosas; las páginas en blanco se saltan; una página puede
  enderezarse, limpiarse de motas o pasarse a blanco y negro antes de
  leerla; y una zona puede leerse de nuevo, en otro idioma, con la
  herramienta Imagen de una zona.
- Instantáneas: una zona a la vista en una ventana pequeña propia, que
  vuelve con el documento.
- Las palabras mal escritas se subrayan en las notas, los comentarios y los
  cuadros de texto, con sugerencias (con enchant; Configuración >
  Anotaciones).
- Una ventana sin documento muestra los recientes, con su primera página.
- SyncTeX: Ctrl+Mayús+clic sobre un PDF hecho por LaTeX abre la fuente en
  esa línea; `py-pdftools-gui --synctex-forward` va en el otro sentido.
- Archivo > Guardar una copia > Con tamaño reducido > Escaneos de texto en
  blanco y negro: escaneos de texto en un bit (CCITT G4), a menudo cinco o
  diez veces más pequeños.
- Herramientas > Inspeccionar el archivo muestra los objetos del PDF como un
  árbol, con los datos de sus flujos, y estadísticas (`py-pdftools audit`).
- PDF nuevo a partir de imágenes puede enderezar las fotos de páginas (sus
  esquinas halladas, o puestas a mano).
- Herramientas > Revisar la accesibilidad: regla por regla, con arreglos
  rápidos y un informe en HTML (`py-pdftools accessibility`).
- Preguntar por la selección: explicarla, traducirla o resumirla con un
  modelo de lenguaje del propio computador (Ollama, LM Studio); desactivado
  al principio.
- La herramienta Seleccionar objetos (Mayús+V) mueve, cambia de tamaño,
  borra y cambia de color los bloques de texto, las imágenes y los dibujos
  de la página misma, con un menú contextual completo.
- Páginas > Limpiar las páginas escaneadas: enderezadas, recortadas al
  texto, los pliegos partidos por el lomo, sin volver a codificar; el fondo
  puede igualarse (`py-pdftools clean-scans`).
- Navegación con cursor (Ver > Ir a, Mayús+F7): moverse por el texto y
  seleccionarlo con el teclado, también con las teclas de vim.
- Archivo > Nuevo > PDF nuevo desde un escáner, con scanimage de SANE
  (opcional).
- Las tablas y las pruebas funcionan también con el PyMuPDF, más antiguo, de
  Fedora.

## 1.27.1 — 2026-11-29

- Cada página de Configuración tiene Ayuda: una página del navegador web que
  explica cada ajuste, con su valor del principio, en español o en inglés
  como la interfaz.
- Dos pruebas corregidas para correr todas en un solo proceso, como lo hace
  la integración continua (el programa mismo no cambia).

## 1.27.0 — 2026-11-29

- Páginas > Otro PDF encima o debajo pone las páginas de otro PDF debajo de
  estas (un membrete: su primera página en la primera, la segunda en las
  demás; un fondo) o encima (un sello, un formulario), como un paso que
  Deshacer devuelve.
- Páginas > Recortar las páginas las recorta en el archivo: cada página a
  su contenido, todas a una caja alrededor de su contenido, por márgenes o
  a una zona enmarcada con la herramienta Imagen de una zona; o las páginas
  enteras otra vez. Lo de fuera puede quitarse para siempre, no solo
  ocultarse.
- Con el puntero un momento sobre un enlace dentro del documento, o sobre
  un marcador, aparece a su lado una imagen de adonde va.
- Ver > Barra de lectura (Ctrl+Mayús+B): una franja sobre la línea que se
  lee, que se mueve con Abajo y Arriba y se ensancha con Mayús; puede
  atenuar el resto de la página. Panel siguiente y Panel anterior están
  ahora en Ver > Paneles.
- Las miniaturas enmarcan la parte de su página que se ve.
- Colores de lectura: Oscuro, con los colores (los resaltados siguen
  amarillos), y Dejar las imágenes en sus colores.
- Comparar visualmente empareja antes las páginas por lo que tienen, para
  que una página añadida o quitada no haga diferir todas las siguientes.
- Se abren EPUB, MOBI, FB2, CBZ y XPS, hechos antes PDF (y DjVu, con ddjvu,
  de DjVuLibre).
- El texto exportado lee las columnas de una página una tras otra, y el
  Markdown deja tachado lo tachado.
- Estabilizar el trazo: una línea más tranquila al dibujar a mano alzada,
  con el ratón o con un lápiz.
- Un documento que el programa hace o al que llega (el PDF de un libro, una
  copia buscable o firmada, un PDF al que lleva un enlace) se abre en una
  pestaña nueva; el abierto se queda.
- Configuración: los ajustes del lápiz están en la página Anotaciones; cada
  página tiene Restablecer esta página, y Configuración > Restablecer los
  valores de fábrica devuelve todos los ajustes a como eran al principio.
- Configuración > OCR reúne todo lo del OCR: los idiomas, girar las páginas,
  las palabras dudosas y, nuevo, la resolución a la que se leen las
  páginas, cómo corta tesseract la página en líneas y cuántas páginas se
  leen a la vez. El panel del modo OCR y las copias con texto buscable
  empiezan con ellos.
- Comprobación del sistema está solo en el menú Ayuda.
- Las propiedades del documento se desplazan cuando no caben.
- La herramienta Enlace está solo en Editar > Enlaces (y en su barra), y
  Con texto buscable (OCR) solo en el menú OCR.

## 1.26.0 — 2026-11-28

- Moverse por un documento: Bajar una pantalla y Subir una pantalla
  (Mayús+AvPág, Mayús+RePág) dejan a la vista las últimas líneas (cuántas:
  Configuración > Documentos); A medio camino, adelante y A medio camino,
  atrás (Ctrl+J, Ctrl+K) encuentran una página partiendo por la mitad;
  Marcar este lugar (Ctrl+M) e Ir a la marca (Ctrl+Alt+M), un lugar en cada
  documento, que se conserva entre sesiones; Seguir un enlace por sus letras
  (Ctrl+Mayús+K).
- Cada documento vuelve a abrirse con sus páginas dispuestas como se dejaron
  (continuas o de una en una, dos lado a lado, recortadas, con la vista
  girada).
- Buscar y resaltar busca solo en el capítulo que se muestra (su marcador
  del primer nivel), y encuentra palabras cercanas entre sí, en cualquier
  orden.
- El menú del texto seleccionado lo busca en la web (Wikipedia, Wiktionary,
  Logeion, Perseus, DLE, WorldCat, Google Books; la lista está en
  Configuración > Documentos), y una pequeña barra de herramientas junto a
  la selección la resalta, la subraya, la tacha o la copia con un clic.
- La herramienta Imagen de una zona (Mayús+X) copia o guarda como imagen una
  zona enmarcada, con sus anotaciones, o copia su texto; el clic derecho
  copia o guarda la imagen que está bajo el puntero y copia la dirección de
  un enlace.
- Ver > Paneles > Capas muestra u oculta las capas de las páginas, solo en
  la vista.
- Archivo > Guardar una copia > En gris o CMYK, y Con el texto como
  contornos (sin necesidad de fuentes).
- Herramientas > Revisar el archivo encuentra un archivo dañado (y la barra
  de estado lo dice cuando se abre uno) y guarda una copia reparada.
- Vista anterior, Vista siguiente y volver a abrir un documento ya no dejan
  la vista un poco más arriba cada vez.

## 1.25.0 — 2026-11-28

- Archivo > Guardar una copia > Linealizada (vista web rápida) escribe el
  documento con su primera página al principio, para que un navegador lo
  muestre antes de haber descargado el archivo entero; se conservan su
  versión y su protección. En la línea de comandos: `py-pdftools pdf-version
  ARCHIVO --linearize -o SALIDA` (también con `--set`), y `py-pdftools
  pdf-version ARCHIVO` dice qué archivos están linealizados.
- `py-pdftools pdf-version` dice que no encuentra un archivo, en lugar de
  decir que no puede leerlo como PDF.

## 1.24.0 — 2026-11-27

- Las páginas pueden dibujarse con otro motor (Configuración > Rendimiento >
  Dibujar las páginas con): MuPDF, como siempre, PDFium (el motor de Chrome:
  el Qt PDF de Fedora, o pypdfium2 en la AppImage y los instaladores) o
  Poppler (con su pdftoppm). Solo cambia cómo se ven las páginas: anotar,
  buscar, guardar e imprimir siguen igual. Como hace Okular, el programa
  también puede preguntar qué motor usar al abrir un documento (desactivado
  al principio).
- Arranque más rápido: la primera página de un documento llega cerca de una
  quinta parte antes. Ya no espera la pausa que reúne los desplazamientos y
  los cambios de zoom; el panel del modo OCR se hace la primera vez que se
  entra en el modo; las barras de herramientas buscan sus acciones una sola
  vez, y el filtro que oculta las ayudas emergentes llega medio segundo
  después.
- Las listas de software de terceros dan crédito a los proyectos de los que
  aprendió py-pdftools (Okular, Skim, PDFCraft, calibre, Visual Studio Code,
  KDE Plasma) y a los programas que usa Pandoc.

## 1.23.0 — 2026-11-27

- Configuración > Anotaciones, una página nueva del diálogo Configuración,
  reúne los ajustes del archivo aparte de anotaciones: las anotaciones de
  este documento en un archivo aparte (era Archivo > Anotaciones en un
  archivo aparte; se aplica con Aceptar o Aplicar, y se guarda enseguida),
  las de los documentos nuevos y la ocultación de esos archivos (estos dos
  estaban en la página Documentos).
- Exportar las anotaciones para Skim (Archivo > Exportar > Anotaciones >
  Para Skim (.skim)…): un archivo `.skim` con el nombre del PDF, que Skim
  ofrece leer cuando abre el PDF. Los tipos que Skim no tiene van como el
  más cercano (el subrayado ondulado como subrayado, el resaltado de zona
  como un rectángulo relleno, los polígonos y los resaltados a mano alzada
  como dibujos, las llamadas como cuadros de texto); las marcas de insertar
  texto, los sellos y los archivos adjuntos se dejan fuera, y se cuentan.
- Con Pandoc, que es opcional: el informe de anotaciones y el aparato
  crítico como documentos de Word, ODT, EPUB, HTML o LaTeX (Archivo >
  Exportar > Anotaciones); el texto de las páginas, con sus títulos, listas
  e imágenes, como uno de esos documentos (Archivo > Exportar > Texto como
  documento), y un PDF hecho a partir de un documento en Markdown, Word,
  ODT, HTML, EPUB, LaTeX y los demás formatos que Pandoc lee (Archivo >
  Nuevo > PDF nuevo a partir de un documento), con LuaLaTeX, XeLaTeX o
  Typst, en una fuente con griego cuando hay una instalada. Sin Pandoc estas
  entradas quedan desactivadas; Ayuda > Comprobación del sistema dice qué
  instalar.

## 1.22.1 — 2026-11-27

- Corregido: Escape en las etiquetas o en una respuesta del panel
  Anotaciones iba a Editar > Deseleccionar todo en una ventana activa, y lo
  escrito allí se perdía; ahora se conserva (las etiquetas) o se añade (la
  respuesta). Las pruebas de la 1.22.0 fallaron por esto al construir su
  RPM, así que la 1.22.0 se publicó solo en GitHub y Codeberg: sus cambios,
  abajo, llegan con esta versión a Fedora (Copr), a Debian y Ubuntu (APT) y
  a Zenodo.

## 1.22.0 — 2026-11-27

- Aplanar anotaciones (Anotar > Aplanar anotaciones…, Aplanar… en el menú
  del botón derecho de las seleccionadas, y Archivo > Guardar una copia >
  Con las anotaciones aplanadas…): todas, las seleccionadas o las de algunos
  tipos, en el documento mismo (Deshacer lo revierte) o en una copia. Sus
  comentarios, con sus respuestas, pueden escribirse en la página, cada uno
  en un cuadro pequeño a la altura de su anotación, en el margen junto al
  texto. Las anotaciones que no se aplanan quedan exactamente como estaban.
- Copiar a un PDF nuevo… y Mover a un PDF nuevo…, para las páginas elegidas
  en las miniaturas (en su menú del botón derecho y en el menú Páginas): el
  PDF nuevo se abre en una pestaña; al mover, las páginas se borran luego
  del documento (Deshacer las devuelve).
- Escape, al escribir una nota, un cuadro de texto, una llamada o con la
  máquina de escribir, guarda lo escrito y vuelve a la herramienta
  Seleccionar (antes tiraba el texto); si no se está escribiendo nada,
  primero quita la selección y después deja la herramienta. En el panel
  Anotaciones, Escape conserva el comentario y las etiquetas, y añade la
  respuesta escrita.
- Los archivos aparte de anotaciones van ocultos en el gestor de archivos
  (.libro.pdf.pdfnotes, y marcados como ocultos en Windows); Configuración >
  Documentos > Ocultar los archivos aparte de anotaciones lo desactiva.
- Las preguntas que se hacen al pasar las anotaciones a un archivo aparte, o
  cuando el PDF debe guardarse con ellas, dicen con claridad qué ocurre y
  qué significa cada respuesta.
- Las propiedades de una anotación: su texto, de cinco líneas de alto, con
  barra de desplazamiento, y las categorías en cuatro filas; el diálogo es
  más bajo.
- El menú del botón derecho de las páginas ya no repite, en Más acciones de
  páginas, lo que ya tiene.
- Corregido: en Windows, guardar el archivo aparte de anotaciones podía
  fallar mientras otro programa lo retenía un momento.

## 1.21.0 — 2026-11-26

- Las anotaciones de un documento pueden guardarse fuera del PDF, en un
  archivo propio junto a él: para libro.pdf, libro.pdf.pdfnotes (XML). El
  PDF queda entonces exactamente como estaba. Archivo > Anotaciones en un
  archivo aparte pasa un documento de una manera a la otra y guarda
  enseguida; al pasar al archivo aparte pregunta si las anotaciones propias
  del PDF se quedan en él o se le quitan. Nada se pierde: las que venían del
  PDF también se editan, y al volver se cambian donde están; de las que se
  quitaron se guarda una copia exacta de sus objetos, que vuelve tal cual,
  con las claves y el aspecto que les dieron otros programas.
- Configuración > Documentos > Guardar las anotaciones: en el PDF mismo
  (como antes) o en un archivo aparte, para los documentos que aún no lo
  tienen.
- Archivo > Guardar una copia > Con las anotaciones en el PDF, para un
  documento que las guarda aparte.
- Si otro programa cambia el PDF, las anotaciones guardadas aparte siguen
  encontrando su lugar: las que ese programa añadió también se muestran, y
  las de una página que giró giran con ella. Un archivo aparte guardado
  desde otro equipo (por Dropbox, por ejemplo) vuelve a abrir el documento.
- Archivo > Importar anotaciones > De las notas de Skim (.skim): las notas
  de Skim, el lector de PDF del Mac, en sus dos formas.
- Importar de otra copia del PDF lee también el archivo aparte de esa copia,
  si lo tiene.
- El RPM ejecuta sus pruebas en paralelo: se construye en cerca de un
  minuto.

## 1.20.0 — 2026-11-26

- Corregido: un movimiento rápido de la goma dejaba sin borrar lo que
  cruzaba entre dos posiciones del ratón; ahora borra en todo el camino.
- Con las páginas dibujadas por la tarjeta gráfica, los resaltados, las
  áreas y el resaltado a mano alzada se dibujan translúcidos en vez de
  multiplicados, lo que el pintor de OpenGL no sabe hacer: escribía
  “Unsupported composition mode” por cada uno.
- Los mensajes de las bibliotecas de KDE (`kf.*`, del diálogo de archivos de
  Plasma) ya no llenan la terminal; `QT_LOGGING_RULES` sigue mandando.
- Corregido: guardar, un cambio del documento mismo que deja sus páginas
  como estaban (las etiquetas de página, en Foliar), y deshacerlo o
  rehacerlo llevaban la vista al principio de la página visible; ahora se
  queda exactamente donde estaba.
- El panel de anotaciones ya no se abre solo con el modo Anotar; F4 lo
  muestra. Configuración > Aspecto > Mostrar el panel de anotaciones al
  elegir el modo Anotar (desactivado al principio) devuelve lo de antes.
- Archivo > Abrir reciente abre el documento en una pestaña nueva junto a la
  visible, en vez de reemplazarlo; en una ventana sin documento se abre ahí,
  y uno ya abierto solo pasa al frente.
- Archivo > Exportar tiene Texto (Markdown)… y Texto (simple, UTF-8)…, cada
  diálogo con su tipo elegido al principio (HTML sigue en los dos), y
  Archivo > Exportar > Anotaciones tiene Como informe (texto simple,
  UTF-8)…, el informe sin las marcas de Markdown (títulos subrayados, el
  texto marcado entre comillas).
- Salir con más de un documento abierto, o cerrar una ventana de pestañas
  que tiene varios, pregunta antes. Configuración > General > Avisar antes
  de cerrar varios documentos a la vez (activado al principio) lo apaga, y
  también desmarcar “Volver a avisarme la próxima vez” en la pregunta.
- El instalador para Windows se puede firmar con Authenticode por SignPath
  (firma de código gratuita para proyectos de código abierto, con el
  certificado de SignPath Foundation), desde
  `.github/workflows/installers.yml` en cada etiqueta de versión, una vez
  que el proyecto sea aceptado allí; `CODE_SIGNING_POLICY.md` es su
  política, y el instalador dice ahora el nombre y la versión del producto.
- Corregido: con “Dibujar las páginas con la tarjeta gráfica (OpenGL)”
  activado (Configuración > Rendimiento), el texto de las páginas se veía
  borroso a cualquier zoom. La página cae a menudo entre dos píxeles de la
  pantalla, y OpenGL suavizaba allí su imagen; ahora una página mostrada a
  su propio tamaño se dibuja sobre píxeles enteros, tan nítida como sin la
  tarjeta gráfica.
- Los procesos que dibujan las páginas arrancan con el programa, mientras se
  construye su ventana, así que la primera página llega una décima de
  segundo antes; el que muere con una página se reemplaza enseguida.
- Las miniaturas se dibujan con menos prioridad que las páginas a la vista y
  la ventana, que reciben primero el procesador cuando el equipo está
  ocupado.
- Corregido: tras un cambio del documento mismo (etiquetas, páginas giradas
  o movidas, OCR, enlaces, marcadores...), la vista podía saltar a otra
  página, de la 40 a la 19: la lista de miniaturas, hecha de nuevo, se
  tomaba por un clic en una de ellas.
- Tras un cambio del documento mismo, al deshacerlo o al guardar, las
  páginas y miniaturas que el cambio no tocó se muestran enseguida tal como
  estaban dibujadas, vayan donde vayan, en lugar de dibujarse otra vez; solo
  se dibujan las que cambiaron. En un diccionario escaneado, las páginas a
  la vista volvieron en 0,1 s en lugar de 0,5 a 0,8.
- Las palabras de una página a la vista las lee el proceso que la dibuja, la
  primera vez, y llegan con ella: seleccionar texto, el cursor sobre el
  texto y los enlaces del texto ya no detienen la ventana un momento en una
  página densa (de 5 a 15 ms, a veces 90). Las de una página se leen una vez
  para todo, no dos.
- Configuración > Rendimiento > Guardar las miniaturas en el disco
  (desactivado al principio): un documento escaneado que se abre de nuevo
  muestra sus miniaturas enseguida (en una prueba, 0,1 s en lugar de 0,4).
  Se guardan según lo que dibuja cada página, hasta 200 MB, y se borran
  todas al escribir una copia censurada o al desactivar el ajuste.
- Las páginas que se guardan dibujadas se limitan por la memoria que ocupan
  (64, 256 o 768 MB, según el ajuste de memoria), no por su número: a un
  zoom bajo se guardan más, y a uno alto dieciséis páginas grandes ya no
  ocupan un gigabyte.
- `tools/release.py` publica ahora cada versión en Zenodo (`tools/zenodo.py
  upload --publish`), en vez de dejar un borrador; `--zenodo-draft` todavía
  lo deja. `tools/zenodo.py publish` publica un borrador que ya está allí
  (por omisión, el que espera con el título del proyecto).

## 1.19.0 — 2026-11-25

- Ver > Tema y Ver > Iconos, también en Configuración > Aspecto, cambian
  enseguida en todas las ventanas: cuatro temas de color más (Nord,
  Solarized claro y oscuro, Sepia), y los iconos del tema del escritorio,
  los propios del programa en todas partes o cualquier tema de iconos
  instalado. Los iconos propios del programa se dibujan con líneas claras
  sobre una interfaz oscura (el de Firma no se leía allí). En Windows y
  macOS los temas del programa usan el estilo Fusion de Qt, cuyos colores
  controlan; un tema se aplica de nuevo si el escritorio cambia los colores
  mientras el programa está abierto. La selección del tema claro es un poco
  más oscura, por el contraste.
- Ver > Leer en voz alta (F12) lee el texto con la voz del sistema, desde la
  página a la vista en adelante, una oración cada vez, con la oración
  resaltada (y la palabra, donde la voz la indica); Mayús+F12 hace una
  pausa, y la velocidad se conserva. Necesita QtTextToSpeech, de Qt: está en
  el PySide6 de las distribuciones, o con `pip install
  'py-pdftools[speech]'`.
- La ayuda emergente de cada botón de las barras de herramientas muestra
  otra vez el nombre de la herramienta y su tecla: se perdían tras el primer
  clic.
- Nota: arrastrar un recuadro da esa posición y ese tamaño a la ventana
  emergente de la nota; el icono queda donde empezó el arrastre. Mientras se
  mantiene pulsado el botón, Nota y Adjuntar archivo muestran un marco donde
  va el icono, y las herramientas que arrastran un recuadro muestran un
  marco de rayas durante el arrastre.
- La imagen de una firma digital es más grande, y su tamaño se elige en el
  diálogo de firmar.
- Toda búsqueda encuentra las comillas tal como se escriben o como se
  imprimen: `"` encuentra las comillas inglesas y las angulares, y `don't`
  encuentra `don’t`.
- Aplicar pasos a varios archivos tiene el paso Páginas como imágenes.
- Un archivo adjunto que se ejecutaría en vez de abrirse (`.exe`, `.js`,
  `.sh`, `.app`…) no se abre; puede guardarse. También se rechaza un enlace
  a un archivo así.
- Un error que el programa no esperaba muestra un diálogo con sus detalles,
  que un botón copia para un informe.
- Una presentación mantiene la pantalla encendida.
- Corregido: Cerrar el documento (Ctrl+W) preguntaba por los cambios sin
  guardar cuando el documento ya había salido de la pantalla; ahora pregunta
  antes.
- Corregido: la línea del tachado se dibujaba algunos puntos demasiado
  arriba en la pantalla; ahora está donde la tiene el archivo guardado.
- Corregido: en Imponer, Guardar (o Aplicar), pulsado menos de un segundo
  después de cambiar una opción, podía perderse: la vista previa automática
  que tocaba entonces ocupaba el lugar de la ejecución que el guardado
  esperaba.
- La ventana vuelve a una pantalla si quedó en una que ya no está, o si es
  más grande que esta. Las copias de los adjuntos abiertos se borran dos
  días después. Una copia censurada deja exactamente como estaban las
  páginas sin censuras.

## 1.18.1 — 2026-11-25

- Corregido: en Windows, y en Linux sin los ajustes de un escritorio, Salir
  había perdido Ctrl+Q en 1.18.0 (Qt no da allí una tecla estándar para
  ello): Ctrl+Q y Ctrl+W se nombran ahora de forma explícita, además de las
  teclas de la plataforma. La 1.18.0 llegó solo a GitHub y Codeberg; su RPM
  no se construyó.

## 1.18.0 — 2026-11-25

- Ctrl+W es ahora Archivo > Cerrar el documento: cierra solo este documento,
  su pestaña o su ventana, y el programa sigue abierto; tras el último
  documento queda una ventana vacía (era Cerrar la ventana, que con la
  última terminaba el programa). Alt+F4 ahora también sale, como Ctrl+Q.
- Corregido: Archivo > Guardar una copia > Con tamaño reducido (y
  `py-pdftools reduce`) podía volver negra una forma blanca, como el
  recuadro detrás del logo de un membrete. La función de MuPDF que vuelve a
  dibujar las imágenes pasaba cada página por un filtro que perdía un color
  de relleno dado sin espacio de color (algo válido en PDF). Ahora
  py-pdftools vuelve a dibujar las imágenes él mismo, objeto por objeto, y
  el contenido de las páginas nunca se reescribe: solo se comprime otra vez,
  byte a byte. Las imágenes en blanco y negro (de un bit) se dejan como
  están. Las páginas como imágenes tampoco reescriben ya el contenido de las
  páginas que no convierten.
- Ayuda > Restablecer todos los ajustes: después de preguntar, se cierran
  todas las ventanas (cada una pregunta por sus cambios sin guardar),
  `config.toml` se aparta como copia fechada
  (`config-AAAA-MM-DD-HHMMSS.toml`, a su lado) y el programa termina, para
  volver a empezar con los valores habituales. Los sellos, las firmas, los
  ID digitales, los certificados de confianza, las recetas y los perfiles no
  se tocan.

## 1.17.0 — 2026-11-25

- La parte Crítica textual de las propiedades de una anotación está plegada:
  una línea muestra la entrada como en un aparato (`Conjetura: lema ]
  lectura A`), y una flecha despliega sus campos. Marcar la parte los
  despliega. El diálogo queda unos 250 píxeles más bajo.
- Archivo > Guardar una copia > Con las páginas como imágenes: una copia en
  la que las páginas elegidas (todas, o una lista como `2-5, 9, last`) son
  imágenes de sí mismas, a la resolución elegida (300 ppp por omisión), en
  PNG o JPEG, en color o en gris. Se ven igual, pero ya no tienen texto,
  fuentes, anotaciones ni campos de formulario (estos dos, dibujados en la
  imagen). Los marcadores, las etiquetas, los enlaces, las demás páginas y
  la protección se mantienen. La copia se abre en una pestaña nueva. En la
  línea de comandos: `py-pdftools rasterize ARCHIVO -o SALIDA [--pages]
  [--dpi] [--format] [--quality] [--gray]`.
- `tools/zenodo.py`: la descripción del depósito es ahora el README entero
  de la etiqueta, en HTML. El borrador recibe además el colaborador (el
  director del proyecto), los idiomas, el copyright, el repositorio en
  GitHub, el lenguaje de programación y el estado del desarrollo; estos
  últimos, por la API de registros de Zenodo, porque la de depósitos no los
  admite. El token puede guardarse en el llavero del escritorio
  (`secret-tool store --label="Zenodo token" service zenodo`) en vez de en
  `$ZENODO_TOKEN`; `tools/zenodo.py check-token` dice si hay uno.
- `tools/zenodo.py` prepara el depósito de una versión en Zenodo. `collect`
  deja en `dist/zenodo/` el árbol de la etiqueta como
  `py-pdftools-VERSIÓN-source.tar.gz`, con su firma, un `SHA256SUMS` del
  depósito, firmado, y la clave pública, y comprueba cada firma con solo esa
  clave (`--packages` añade los archivos de la versión). `upload` lo sube a
  Zenodo como borrador, versión nueva del depósito si ya lo hay, y nunca lo
  publica. `tools/release.py` reúne ahora el depósito después de la etiqueta
  y lo sube como borrador, salvo con `--no-zenodo`. Los metadatos están en
  `.zenodo.json`.

## 1.16.0 — 2026-11-25

- **Instaladores para Windows y macOS que no necesitan nada más**:
  `py-pdftools-VERSION-windows-x64-setup.exe` (Windows 10 y posteriores) y
  `py-pdftools-VERSION-macos-arm64.dmg` (macOS 15 y posteriores, en Apple
  Silicon), cada uno con su propio Python, Qt y bibliotecas, pyHanko entre
  ellas. El de Windows instala para el usuario o para todos, con una entrada
  en el menú Inicio y py-pdftools en “Abrir con” para los PDF; en macOS el
  Finder lo ofrece para los PDF. No hay ninguno para los Mac con Intel:
  PyMuPDF y pikepdf ya no publican sus bibliotecas para ellos. Están
  firmados, con sus sumas de comprobación en `SHA256SUMS-installers`.
- **El menú Anotar en submenús**, agrupados como las barras de herramientas
  (Selección, Marcas de texto, Notas y texto, Formas, Dibujo); cada
  herramienta conserva su tecla.
- **Una señal para los comentarios**: un resaltado, un recuadro, una línea o
  un dibujo con un comentario tiene un pequeño globo de diálogo de su color
  junto a su esquina superior derecha; al señalarlo se muestra el
  comentario.
- **Anotaciones legibles en páginas escaneadas**: en una página mucho más
  grande que el papel (un escaneo puesto en el PDF a un punto por píxel mide
  más de un metro), las anotaciones nuevas se hacen más grandes en
  proporción: su texto, sus líneas, un cuadro de texto, una llamada, una
  marca de verificación, un sello, una firma. El campo donde se escribe una
  nota nunca es en la pantalla más pequeño que al 100 %.
- **Iconos de nota de un solo tamaño**: los iconos de las notas y de los
  adjuntos miden 16 píxeles en la pantalla a cualquier zoom, y se guardan
  con los indicadores de PDF que piden a los demás lectores hacer lo mismo.
- **Páginas con una unidad propia** (`/UserUnit`, en algunos PDF de gran
  formato): el texto y las líneas de sus anotaciones tienen el tamaño
  pedido; salían varias veces más grandes.
- Las opciones de los manuales de usuario tienen sus dos guiones
  (`--uninstall` se imprimía con una raya).

## 1.15.0 — 2026-11-24

- **Toda búsqueda, tan rápida como Buscar mientras se escribe**: Buscar y
  resaltar, Buscar todos y Buscar mientras se escribe leen cada página una
  sola vez, en un único índice del documento que comparten. Buscar todos en
  mil páginas tardaba casi medio minuto; ahora, menos de dos segundos la
  primera vez, y una décima de segundo después. Los lugares encontrados son
  los mismos que antes.
- **Buscar todos no congela la ventana**: los lugares entran en la lista a
  medida que se encuentran (los primeros, enseguida); una búsqueda nueva o
  el cierre del panel detiene la que está en curso, y las páginas se leen
  por adelantado mientras el panel está abierto.
- **El modo OCR se abre enseguida**: encontrar las páginas escaneadas ya no
  lee el texto de todas las páginas (en un libro de texto, una vigésima de
  segundo en lugar de casi la mitad).
- **`py-pdftools-gui --no-tray`**: un programa aparte esa vez, diga lo que
  diga Seguir funcionando en segundo plano (para probar una versión desde el
  código fuente junto a la instalada).
- Los manuales muestran Mis firmas en una imagen.

## 1.14.0 — 2026-11-24

- **Firmar digitalmente, dicho con claridad** (Archivo > Seguridad > Firmar
  digitalmente): en tres pasos. Su ID digital: sin uno, el diálogo dice qué
  es y ofrece crearlo allí mismo; con uno, de quién es y hasta cuándo vale,
  y su contraseña se comprueba mientras se escribe. Dónde se ve la firma, en
  palabras. Por qué firma. Lo demás, en Más opciones. El diálogo para crear
  un ID marca lo que es opcional y dice para qué sirven sus dos archivos.
- **Firmas a mano a partir de una imagen**: Mi firma (clic derecho sobre la
  herramienta Firma) toma un escaneo o una foto de una firma; el papel se
  vuelve transparente, medido en cada imagen (también el papel gris o
  azulado de una foto tomada en interiores); una imagen ya transparente se
  toma como se ve en una página, y se recorta a la firma.
- **Mis firmas**: se guardan varias (una firma entera, las iniciales…), cada
  una dibujada o tomada de una imagen, con su propio ancho; la herramienta
  Firma pone la elegida, y su clic derecho las enumera.
- El **tamaño** de la firma: un recuadro arrastrado con la herramienta Firma
  fija su ancho (un marco de rayas lo muestra mientras se arrastra), y cada
  firma tiene su ancho en centímetros para un clic.
- **Una firma digital visible puede mostrar la firma a mano**, con el
  nombre, la hora y el motivo en letra pequeña debajo.
- Ayuda > Buscar una orden tiene **Ctrl+Mayús+P**, como en VS Code
  (Ctrl+Alt+I sigue funcionando); Ver > Pantalla completa conserva F11.

## 1.13.0 — 2026-11-23

- **Un menú Buscar**, después de Editar, en todos los modos, con todas las
  búsquedas: Buscar mientras se escribe con su lugar siguiente y anterior,
  Buscar y resaltar (Buscar y censurar en Censurar) y Buscar todos.
- **Buscar mientras se escribe baja desde arriba**: un panel pequeño sobre
  la esquina superior derecha de las páginas, que se desliza hacia abajo
  cuando se lo llama y hacia arriba cuando se cierra, con Aa (mayúsculas), á
  (acentos), Todos, el lugar mostrado, las flechas y un menú. **Ctrl+F** y
  **/** lo hacen bajar, F3 y Mayús+F3 recorren sus lugares, y Buscar y
  resaltar tiene **Ctrl+Mayús+F**. La barra de estado se queda. El cuadro de
  búsqueda rápida ya no está: el panel hace lo que él hacía.
- **Las barras de herramientas por tipos de trabajo**: Archivo, Editar,
  Herramientas del ratón (Seleccionar texto, Mano, Ampliar una zona, Lupa),
  Navegación (Vista anterior, Vista siguiente), Navegación de páginas, Zoom,
  Buscar (el diálogo y el panel) y Herramientas (Clasificador de páginas e
  Índice de palabras). Las disposiciones guardadas se ponen una vez en el
  orden nuevo; los paneles quedan donde estaban.
- **Configuración > Barras de herramientas > Restablecer las barras de
  herramientas** (también en el clic derecho sobre una barra): todas las
  barras de herramientas como estaban al principio, en todos los modos,
  después de preguntar.
- **Aplicar** en Configuración, como en KDE Plasma: los cambios entran en
  efecto enseguida, y la ventana queda abierta.
- Las pruebas se ejecutan a la vez, cada archivo en un proceso propio (`uv
  run python tools/test.py`): unos veinte segundos en lugar de más de un
  minuto.

## 1.12.1 — 2026-11-23

- Buscar mientras se escribe está solo en la última fila de la ventana:
  mientras está abierto, la barra de estado se oculta y sus mensajes se
  muestran en el extremo derecho de la barra.
- Es instantáneo: una búsqueda avanza desde la página mostrada y se detiene
  en el primer lugar encontrado, que se muestra enseguida; Siguiente y
  Anterior siguen buscando desde allí. Los demás lugares se cuentan después,
  poco a poco mientras el programa está inactivo; entretanto la barra dice
  la página del lugar mostrado. Un texto que no está en el documento lee de
  todos modos cada página aún no leída, y la barra dice hasta dónde ha
  llegado.

## 1.12.0 — 2026-11-23

- **Buscar mientras se escribe** (Editar, Alt+Mayús+F): una barra de
  herramientas al pie de la ventana que busca en todo el documento con cada
  letra escrita, va al primer lugar desde la página mostrada y resalta todos
  los lugares encontrados. Siguiente y Anterior (Intro, Mayús+Intro, o F3,
  Mayús+F3 mientras está abierta), Todos, Mientras se escribe, Distinguir
  mayúsculas y Distinguir acentos; el cuadro conserva los últimos textos
  buscados y se vuelve rojizo cuando no se encuentra nada; dos botones
  llevan el texto a Buscar y resaltar (o Buscar y censurar) y a Resultados
  de la búsqueda. Las demás búsquedas siguen como estaban.
- Es rápido: busca en un índice del texto leído por adelantado mientras la
  barra está abierta, así que una búsqueda en mil páginas densas tarda unos
  pocos milisegundos.

## 1.11.0 — 2026-11-23

- **Menú Herramientas**, en todos los modos, entre Ver y Configuración: lo
  que trabaja sobre el documento entero o sobre varios (Clasificador de
  páginas, Índice de palabras, Aplicar pasos a varios archivos, Comparar,
  Buscar todos). El menú propio del modo Anotar, que antes se llamaba
  Herramientas, se llama ahora Anotar.
- **Clasificador de páginas** (Herramientas, Ctrl+Alt+G): todas las páginas
  en una cuadrícula de miniaturas grandes, para ordenar un documento largo
  arrastrando sus páginas, varias a la vez, y girarlas, duplicarlas o
  borrarlas; Aceptar hace de todo ello un solo paso del historial, y las
  etiquetas siguen a sus páginas.
- **Aplicar pasos a varios archivos** (Herramientas): algunos de estos
  pasos, el OCR, un encabezado o pie de página, una marca de agua, un tamaño
  de archivo reducido y PDF/A, en el orden elegido, sobre cada archivo de
  una lista; los resultados van a una carpeta, nunca sobre otro archivo, y
  un archivo que falla no detiene a los demás. Los pasos pueden guardarse
  como recetas con nombre.
- **Historial** (Ver > Paneles, F10): cada paso de deshacer desde que se
  abrió el documento, cada uno dicho en pocas palabras; un clic en un paso
  deshace o rehace todo hasta él.
- **Sellos propios** (clic derecho sobre la herramienta Sello > Mis sellos):
  hechos de una imagen o de una página de un PDF (solo lo que está dibujado
  en ella, sobre fondo transparente, a su tamaño real), guardados en una
  biblioteca y puestos como los estándar.

## 1.10.1 — 2026-11-23

- La prueba de los archivos adjuntos pasa en Windows: comparaba el archivo
  abierto como texto, y Qt escribe la ruta C:/... donde Python escribe
  C:\... (el programa mismo estaba bien).

## 1.10.0 — 2026-11-23

- **Archivos adjuntos** (Ver > Paneles, F9): los archivos que lleva el
  documento, adjuntos a él o a sus páginas, con su tamaño y su descripción;
  un doble clic abre uno, y pueden guardarse (varios en una carpeta),
  añadirse al documento o quitarse, y esto se deshace como cualquier otro
  cambio.
- Las pruebas de firma hacen sus carpetas de gpg en /tmp: en macOS la ruta
  del socket de gpg en las carpetas de pytest era demasiado larga, y no se
  creaba ninguna clave.

## 1.9.0 — 2026-11-23

- **Las teclas de Okular**, donde hacen lo mismo: F7 muestra u oculta las
  miniaturas (antes F3); F3 y Mayús+F3 van al lugar siguiente y al anterior
  de la búsqueda rápida; / pone el cursor en la búsqueda rápida;
  Ctrl+Mayús+P inicia la presentación (como F11), y B, durante ella, pone la
  pantalla negra hasta que se pulsa otra tecla.
- **Marcadores**: Ctrl+B añade uno en el lugar mostrado, y Ver > Ir a tiene
  el marcador siguiente y el anterior.
- **Pestañas**: Archivo > Reabrir la pestaña cerrada (Ctrl+Mayús+T) abre
  otra vez la última pestaña cerrada, en su página; Alt+Mayús+1 a
  Alt+Mayús+9 van a una pestaña (9, la última).
- **Copiar el texto sin saltos de línea** (Ctrl+Mayús+C): el texto
  seleccionado como un solo párrafo, con las palabras cortadas por un guion
  al final de una línea unidas de nuevo.
- **La Lupa** (Mayús+Z): mientras se mantiene pulsado el botón del ratón
  sobre una página, una lente muestra esa parte tres veces más cerca,
  dibujada de nuevo, nítida.
- **Recortar los márgenes** (Ver > Disposición de página): solo la parte
  entintada de cada página, para que el texto se vea más grande en el mismo
  espacio.
- **Resultados de la búsqueda** (Ver > Paneles, F8): todos los lugares de un
  texto en una lista, con su página y las palabras de alrededor; un clic
  lleva a cada uno.
- **Buscar una orden** (Ayuda, Ctrl+Alt+I): cualquier orden de los menús,
  encontrada por cualquier palabra de su nombre o de su lugar en ellos, y
  ejecutada.
- **Comparar visualmente** (Archivo > Comparar): este documento y otro PDF,
  página por página, lado a lado y con lo que se ve distinto enmarcado, o
  uno sobre otro (este en rojo, el otro en azul); la página siguiente y la
  anterior que difieren.
- **Accesibilidad**: cada campo y cada lista tiene un nombre para los
  lectores de pantalla; Ver > Panel siguiente (Ctrl+F6) y Panel anterior
  (Ctrl+Mayús+F6) llevan el teclado de una parte a otra de la ventana;
  Configuración > Aspecto > Tema tiene Alto contraste.
- En macOS, la comprobación de las firmas que hace la propia publicación
  encuentra gpg (las pruebas de firma fallaban en la máquina macOS de GitHub
  desde la 1.8.17).

## 1.8.18 — 2026-11-23

- **Barras de herramientas que se mantienen juntas**: cuando se suelta una
  barra, las barras de su fila vuelven a ponerse una junto a otra, desde el
  comienzo de la fila y en su orden, sin el espacio vacío que antes dejaba
  un arrastre entre ellas; cada una se queda en su fila. Para tener un
  espacio vacío donde se quiera, Personalizar las barras de herramientas
  tiene **Añadir un espacio**, junto a Añadir un separador: un espacio vacío
  que se estira, como en las barras de herramientas de KDE (al final de una
  fila empuja lo que sigue hasta el borde de la ventana).
- Las **asas** de las barras de herramientas, por las que se arrastran, son
  más anchas (14 píxeles; las de Fusion eran de 9).

## 1.8.17 — 2026-11-22

- **Cada versión, firmada**: además del RPM, cada archivo publicado (la
  rueda, el código fuente, el ZIP, la AppImage, el paquete de Debian) viene
  con su firma (`.asc`), con `SHA256SUMS` y su firma, y con la clave
  pública; la etiqueta de la versión también se firma. Cada firma se
  comprueba con la clave publicada antes de publicar nada. El README dice
  cómo comprobar una descarga.

## 1.8.16 — 2026-11-22

- **Zoom hasta el 10000 %** (se detenía en el 1600 %), escrito en el cuadro
  del zoom o elegido allí (se ofrecen 3200, 6400 y 10000 %), y con Ctrl++ o
  la rueda: solo se dibuja la parte a la vista, en mosaicos.
- **Una lista de idiomas de OCR para descargar**: en OCR > Idiomas, cada
  idioma tiene una casilla; los marcados forman una lista, que se muestra
  bajo la tabla y que Descargar toma uno tras otro. Uno que no puede
  descargarse no detiene a los demás, y se dice al final.

## 1.8.15 — 2026-11-22

- **Un solo archivo de configuración**: lo que la ventana guarda de sí misma
  (su tamaño, la disposición de cada modo, las barras de herramientas, los
  documentos recientes y los abiertos al final) está ahora también en
  `config.toml`, después de los ajustes, en las tablas `[window]` e
  `[impose]`, y ya no en un segundo archivo de Qt (`py-pdftools.conf` en
  Linux, el registro en Windows, un `.plist` en macOS); el primer arranque
  lo traslada allí y quita el archivo viejo.
- **“The tabbar”** en lugar de “the bar of the tabs”, en Configuración >
  General y en la documentación (en inglés).
- **Nombres más cortos y habituales** para unos noventa elementos de los
  menús, paneles, herramientas y ajustes, en inglés y en español, después de
  compararlos con los de PDFCraft: Ajustar página, Ajustar ancho, Vista de
  dos páginas, Miniaturas de las páginas, Propiedades del documento…, Buscar
  actualizaciones…, Validar las firmas…, Extraer páginas…, Insertar páginas
  de un archivo…, Marcar para censurar, Vista previa de la censura, los
  paneles Campos de formulario y Marcas de censura, Tachado, y otros. Los
  manuales y sus imágenes usan los nombres nuevos.

## 1.8.14 — 2026-11-22

- **El RPM en Copr**, al que no llegó la 1.8.13: una prueba hacía que Python
  se cayera al terminar, después de que todas habían pasado (el programa no
  se veía afectado); la prueba está arreglada.
- **Windows**: Empezar con la sesión (Configuración > General) es ahora un
  valor en la clave Run del registro del usuario, así que ya no se muestra
  una consola por un momento al iniciar la sesión; se quita el archivo .cmd
  que las versiones anteriores ponían en la carpeta Inicio.
- **macOS**: la aplicación que hace el instalador abre los PDF desde el
  Finder (Abrir con), y un documento abierto desde allí, o soltado sobre su
  icono en el Dock, va al programa que ya está en marcha; un clic en el Dock
  sin ninguna ventana abierta (en segundo plano) abre una; el icono de la
  barra de menús es negro, como los demás de allí.

## 1.8.13 — 2026-11-22

- **Las barras de herramientas, al principio**: todas en una fila,
  Navegación de páginas entre ellas (entre Navegación y Zoom, ya no al pie
  de la ventana); iconos pequeños (16), también en la barra de los modos,
  cuyos botones dicen en su ayuda emergente el nombre, la tecla y para qué
  sirve el modo; y Archivo sin Imprimir, que queda en el menú Archivo
  (Ctrl+P). Una barra de herramientas ya movida o cambiada conserva su lugar
  y sus botones.
- **Las barras de herramientas y los paneles sacados de una ventana con
  pestañas** se quedaban en la pantalla, cada uno con su icono en la barra
  de tareas, después de cerrar la ventana, y también cuando otra pestaña
  pasaba al frente; ahora se ocultan con su pestaña y vuelven con ella.

## 1.8.12 — 2026-11-22

- **Un arranque más rápido**: el espacio de trabajo de Imponer se hace la
  primera vez que se entra en el modo, no en cada arranque; tesseract se
  busca en otro hilo mientras se carga lo demás, y Ghostscript cuando se
  abre el menú Guardar como. Sin documento, la ventana aparece en unos 240
  ms en lugar de 330.
- **Los documentos con muchos enlaces se abren más rápido**: adónde va cada
  enlace se lee del enlace mismo (PyMuPDF volvía a listar las anotaciones de
  la página por cada enlace); el manual, con 590 enlaces, se lee tres veces
  más rápido. Los enlaces con direcciones que PyMuPDF no toma por
  direcciones web, que no mostraban nada en la lista de anotaciones,
  muestran ahora la dirección.
- **Ayuda > Buscar una versión nueva** pregunta a GitHub por la última
  versión (solo entonces: nunca por sí solo, y sin enviar nada sobre el
  usuario) y, si hay una más nueva, dice cómo instalarla según la manera en
  que se instaló esta copia (RPM, `.deb`, AppImage, instaladores, código
  fuente o pip), con un botón que lleva a la página de la versión.
- **El instalador para Windows** tomaba una opción escrita como para
  install.sh, `--uninstall`, por el Python que debía usar, y decía que
  faltaba Python 3.14; ahora acepta `--uninstall`, `--desktop` y `--python`
  además de `-Uninstall`, `-Desktop` y `-Python`, dice que cualquier otra
  palabra es una opción desconocida, y que un Python dado con `-Python` no
  sirve cuando no sirve.

## 1.8.11 — 2026-11-22

- **Índice de palabras** es también un botón de la barra de herramientas
  Buscar, con un icono propio (una lista de términos con sus páginas, y una
  lupa).

## 1.8.10 — 2026-11-22

- **Revisar la configuración** pasaba inadvertido al pie de Configuración >
  General, bajo una lista larga; ahora es un botón en la fila de Aceptar y
  Cancelar, visible desde todas las pestañas, y una entrada del menú Ayuda.
- **Configuración > Colores** muestra cada color como una muestra de él, con
  su nombre en la ayuda emergente, en lugar de su nombre y su significado,
  que repetían el campo de al lado.
- **pyHanko con el RPM**: instalado con `pip install --user`, no se
  encontraba, porque el RPM arranca Python con `-s`, que deja fuera los
  paquetes del usuario; ahora el programa lo busca allí (después de los del
  sistema), y Revisar la configuración y el menú dicen cómo instalarlo para
  cada tipo de instalación.
- **Zoom animado** con Ctrl y la rueda: el lugar bajo el puntero se desviaba
  uno o dos píxeles en cada giro, porque los redondeos de las barras de
  desplazamiento se sumaban cuadro a cuadro; ahora se fija cuando empieza el
  zoom y se queda quieto (lo encontraron las pruebas en el macOS de GitHub).

## 1.8.9 — 2026-11-22

- **Izquierda y Derecha** pasan las páginas en la vista de las páginas: a la
  anterior y a la siguiente (un par, con dos lado a lado), mientras las
  páginas caben a lo ancho de la vista; con un zoom mayor, desplazan la
  vista de lado como antes, y con anotaciones seleccionadas siguen
  moviéndolas.
- **Iconos en Windows y macOS**: la variante clara u oscura del tema de
  iconos se buscaba sin distinguir mayúsculas, que sus sistemas de archivos
  pasan por alto, así que podía tomarse un nombre no del todo correcto (lo
  encontraron las pruebas en el Windows de GitHub).

## 1.8.8 — 2026-11-21

- **Documentos largos, más rápido**: ajustar el zoom (en cada cambio de
  tamaño de la ventana, y cuando se abre o se cierra un panel) recorría
  todas las filas de páginas una vez por cada página; con 2000 páginas
  tardaba 300 ms, ahora 7, y activar dos páginas lado a lado, 96 ms en lugar
  de 690.
- **Desplazarse por documentos largos**: la página a la vista, y las páginas
  que había que dibujar, se encontraban recorriendo todas las páginas en
  cada paso del desplazamiento (3,3 ms con 2000 páginas, una quinta parte
  del tiempo de un cuadro); ahora se encuentran por bisección en las filas,
  en 0,01 ms.
- **Abrir documentos largos**: al disponer las páginas se pedía a MuPDF dos
  veces el tamaño de cada página, y se daban a cada página los elementos de
  su dibujo aunque nunca se viera; con 2000 páginas, 31 ms en lugar de 133,
  y dos páginas lado a lado se activan en 37 ms.
- **Zoom animado**: Acercar y Alejar, y Ctrl con la rueda, agrandan o
  achican las páginas en unos pocos cuadros en lugar de saltar (con la
  rueda, el lugar bajo el puntero se queda bajo él); la imagen nítida llega
  cuando el zoom se detiene.
- **Rueda suave**: un giro de la rueda del ratón se desliza tanto como antes
  saltaba, en unos pocos cuadros; los giros que llegan entretanto se suman,
  y un panel táctil, que ya se desplaza por píxeles, se deja como está. Los
  dos se desactivan en Configuración > Rendimiento > Animar el zoom y el
  desplazamiento con la rueda.
- **Páginas mostradas antes**: cada página dibujada para la vista se copiaba
  y luego se convertía al formato de la pantalla; ahora se convierte una
  sola vez, al llegar (1,3 ms en lugar de 3 para una página al 300 %). Las
  miniaturas se quedan en el formato más pequeño.
- **Colores de la interfaz** (Configuración > Aspecto): Claros y Oscuros no
  hacían nada donde el tema del escritorio conserva sus propios colores
  (KDE, mediante su portal); ahora fijan una paleta completa propia del
  programa, la vista detrás de las páginas los sigue enseguida, y los iconos
  toman la variante clara u oscura del tema de iconos del escritorio donde
  está instalada. Como el sistema devuelve los colores y los iconos del
  escritorio.
- **El cuadro de la página** se mostraba dos veces, en Navegación de páginas
  y en la barra de herramientas de arriba, junto al zoom. Ahora está solo en
  Navegación de páginas (o donde se ponga en Personalizar las barras de
  herramientas); la barra de arriba, ahora Cuadro del zoom, tiene solo el
  zoom. Los detalles de la página (su tamaño y su orientación) son la ayuda
  emergente del recuento, “de 180”.
- **Windows**: escribir sobre un archivo (guardar, proteger con contraseñas,
  combinar, PDF/A y PDF/X, datos de formulario) espera un momento, hasta
  unos dos segundos, cuando otro proceso retiene brevemente el archivo (el
  antivirus, o los procesos que dibujan las páginas al leerlo), en lugar de
  fallar enseguida (lo encontraron las pruebas en GitHub, que fallaban de
  vez en cuando).

## 1.8.7 — 2026-11-21

- **Revisar la configuración** se detenía con un error cuando un idioma de
  OCR elegido en Configuración no estaba instalado, justo el caso que debía
  señalar; ahora dice cuáles faltan (lo encontraron las pruebas en GitHub,
  cuyos equipos solo tienen inglés).

## 1.8.6 — 2026-11-21

- **Miniaturas**: en el centro de su panel, por ancho que se haga, no a su
  izquierda.
- **Etiquetas de página**: una página se muestra por su etiqueta, o por su
  número si no tiene, nunca por los dos: las miniaturas dicen “1”, no “2  1”,
  y el recuento junto al cuadro de la página dice solo cuántas páginas hay
  (“5”, no “2/5”). La lista de páginas de Foliar sigue mostrando los dos,
  porque sirve para poner las etiquetas.
- **Revisar la configuración** (Configuración > General): una lista de lo
  que py-pdftools necesita y de si lo tiene (Python y sus bibliotecas,
  pyHanko, tesseract y los idiomas de OCR elegidos, Ghostscript, el espacio
  de la carpeta temporal), si el archivo de configuración puede leerse y
  escribirse, cuáles de sus valores no son válidos o no se conocen, y los
  atajos usados dos veces, cada cosa con lo que hay que hacer; el informe
  puede copiarse como texto.
- **Tarjeta gráfica**: Configuración > Rendimiento > Dibujar las páginas con
  la tarjeta gráfica (OpenGL), desactivado al principio, desde el siguiente
  arranque, para un desplazamiento y un zoom más suaves. Donde OpenGL no
  funciona, las páginas se dibujan como de costumbre, y Revisar la
  configuración dice por qué.
- **Imponer**: F5 vuelve a ejecutar Vista previa. Era también la tecla del
  panel de marcadores, y con dos acciones en una tecla Qt no ejecutaba
  ninguna; los marcadores se retiran mientras Imponer está activo (no
  muestra páginas), y vuelven después.

## 1.8.5 — 2026-11-21

- **Marcadores**: su panel está oculto por omisión. Solo se abre cuando se
  pide (Ver > Paneles > Marcadores, F5), no cuando un documento pide que se
  muestren sus marcadores, ni por la disposición guardada de otra sesión;
  una vez abierto, se queda en todos los modos hasta que se cierra.
- **Ayudas emergentes**: las de las barras de herramientas se muestran
  siempre, incluso con Configuración > Aspecto > Mostrar las ayudas
  emergentes desactivado, que ahora gobierna solo las demás; los elementos
  de las barras que no tenían ninguna (el recuento de páginas, los campos de
  la barra de Imponer, Deshacer aplicación) tienen ahora una.
- **Búsqueda rápida**: un cuadro en la barra de herramientas Buscar
  (Ctrl+Mayús+F pone el cursor en él) que encuentra un texto sin abrir el
  diálogo: Intro va al lugar siguiente, desde la página mostrada,
  Mayús+Intro al anterior, sin distinguir mayúsculas ni acentos; a su lado,
  qué lugar de cuántos. Esc vuelve a las páginas.
- **Página y zoom**: algo de espacio entre el cuadro de la página y el
  recuento de páginas, que se tocaban.

## 1.8.4 — 2026-11-21

- **Debian y Ubuntu**: cada versión tiene ahora un `.deb`
  (`py-pdftools_VERSION-1_amd64.deb`), para Debian 12, Ubuntu 22.04 y
  posteriores, que se instala con `sudo apt install
  ./py-pdftools_*_amd64.deb`. Trae su propio Python 3.14, Qt y bibliotecas
  en `/opt/py-pdftools`, como la AppImage, con las órdenes `py-pdftools` y
  `py-pdftools-gui`, una entrada en el menú y las páginas del manual.

## 1.8.3 — 2026-11-21

- **Windows**: Proteger con contraseñas fallaba, porque escribe sobre el
  archivo que la ventana tenía abierto, cosa que Windows no permite; ahora
  el documento se cierra primero, y se muestra de nuevo si la protección
  falla. Los procesos que dibujan las páginas leen allí el documento en la
  memoria, para no mantener abierto su archivo: eso también podía hacer
  fallar el guardado.
- **Windows**: el CSV de los datos de un formulario, y la tabla de muchos
  formularios (`py-pdftools form table`), tenían una línea vacía después de
  cada fila.
- Las pruebas en GitHub vuelven a pasar en Ubuntu y Windows: en Ubuntu
  dibujan fuera de la pantalla, y tres pruebas siguen ahora las reglas de
  Windows.

## 1.8.2 — 2026-11-21

- **Barras de herramientas**: un cambio de su aspecto (texto junto a los
  iconos o debajo, solo iconos, solo texto, el tamaño de los iconos), de su
  bloqueo o de sus botones llega ahora a todas las ventanas y pestañas
  abiertas, no solo a aquella donde se hizo; las otras seguían mostrando las
  barras como estaban, y el cambio parecía perdido. También se escribe en el
  disco enseguida.

## 1.8.1 — 2026-11-21

- **Reconocer el texto de estas páginas (OCR)**, en el clic derecho sobre
  las miniaturas, funciona en todos los modos; estaba en gris en todos menos
  en el modo OCR.
- **Extraer a un PDF nuevo** abre el archivo nuevo en una pestaña nueva
  junto al documento.

## 1.8.0 — 2026-11-21

- **Índice de palabras** (de pdf-word-finder): Editar > Índice de palabras
  encuentra las palabras, frases o expresiones regulares de una lista y da
  las páginas donde aparece cada una, por sus etiquetas, como líneas listas
  para el índice de un libro (`Sharahzad 3, 5, 23, 34`), o en detalle, con
  cuántas veces y el contexto; copia el resultado, o lo guarda como texto o
  CSV. En la línea de comandos: `py-pdftools find-words`, con las opciones de
  pdf-word-finder.
- **El cuadro de la página y el cuadro del zoom**, antes fijos sobre las
  páginas, están en una barra de herramientas propia, Página y zoom, que
  puede moverse a cualquier parte u ocultarse.
- **La barra de las pestañas** se oculta mientras una ventana con pestañas
  tiene un solo documento; Configuración > General > Mostrar la barra de las
  pestañas con un solo documento abierto (desactivado al principio) la
  muestra siempre. Con la vista dividida, se muestra siempre.
- **Configuración** ya no aprieta sus filas en una ventana pequeña, donde
  los textos bajo un campo quedaban cubiertos por el siguiente: sus pestañas
  se desplazan.
- El campo para indicar **otro pdf2iso** ya no está en Configuración ni en
  los ajustes de la censura: pdf2iso forma parte de py-pdftools.
- **Página anterior y Página siguiente** están solo en la barra de
  herramientas Navegación de páginas, ya no también en Navegación.
- Los manuales de usuario llevan la versión correcta (la 1.7.0 los publicó
  diciendo 1.6).

## 1.7.0 — 2026-11-21

- **Navegación de páginas**, una barra de herramientas al pie de la ventana:
  Primera página, Página anterior, el cuadro de la página mostrada (“12 de
  180”, que acepta un número o una etiqueta), Página siguiente, Última
  página. Se edita como las demás en Personalizar las barras de
  herramientas, donde su cuadro también puede ir en cualquier otra barra.
- **Archivo > Propiedades del PDF**: qué es el documento (título, autor,
  fechas, los programas que lo hicieron, versión de PDF, páginas y tamaño de
  página, si está etiquetado, linealizado, firmado o cifrado, qué no
  permite) y las fuentes que usa, con su tipo, codificación, incrustación y
  páginas; Copiar lo pone todo en el portapapeles.
- **Texto más nítido**: después de la gamma, una máscara de enfoque hace más
  marcados los bordes de las letras, suave en Más nítido y más fuerte en Lo
  más nítido; se nota más cuando las páginas se ven con poco zoom.
- **Menos globos**: la sugerencia de un modo ya no se muestra al elegir un
  modo, y las ayudas emergentes están desactivadas; Configuración > Aspecto
  activa cualquiera de las dos (F1 sigue mostrando la sugerencia).
- Los manuales de usuario tienen un índice (unas 600 entradas en cada
  idioma).

## 1.6.2 — 2026-11-21

- **El manual de usuario**, en inglés y en español:
  [docs/MANUAL_en.pdf](docs/MANUAL_en.pdf) y
  [docs/MANUAL_es.pdf](docs/MANUAL_es.pdf), hechos con LaTeX a partir de
  `docs/MANUAL_en.tex` y `docs/MANUAL_es.tex`. Explica cómo instalar y
  arrancar el programa, la ventana, cada modo, el trabajo con archivos
  enteros, los ajustes, la línea de comandos y las teclas, con 34 imágenes de
  la ventana y sus diálogos en cada idioma, que `tools/manual_images.py`
  vuelve a hacer cada vez que cambia la ventana.
- Los README decían que el clic derecho sobre una barra de herramientas fija
  el aspecto de esa barra; desde la 1.6.0 fija el de todas.

## 1.6.1 — 2026-11-21

- **Texto más nítido en las páginas**: Configuración > Aspecto > Texto de
  las páginas (Como se dibuja, Más nítido, Lo más nítido). MuPDF dibuja
  suaves los bordes de las letras, sin ajustarlos a los píxeles de la
  pantalla como hacen las fuentes del escritorio; Más nítido, el valor por
  omisión, oscurece esos bordes.
- docs/THIRD-PARTY.md (y TERCEROS_es.md): el software de código abierto que
  usa py-pdftools, con sus licencias.

## 1.6.0 — 2026-11-21

- **Un arranque más rápido**: Configuración > General > Empezar con la
  sesión pone py-pdftools en el inicio automático del escritorio, en la
  bandeja y sin ventana (`py-pdftools-gui --background`); en segundo plano
  se mantiene una ventana lista para el siguiente documento, que se abre en
  unos 20 ms en lugar de medio segundo.
- **Configuración > Aspecto**: los colores de la interfaz (sistema, claros,
  oscuros), su tamaño, su idioma, las sugerencias de los modos, las barras
  de herramientas.
- **Configuración > Documentos**: cómo se muestra un documento abierto por
  primera vez, si se abre donde se dejó, si se pregunta antes de abrir
  direcciones web, cuántos documentos recientes se muestran (y borrarlos),
  dónde empiezan los diálogos de archivos.
- Corregido: el clic derecho sobre una barra de herramientas fija todas las
  barras, no solo esa.
- Corregido: la AppImage abría la ventana con las órdenes más nuevas de la
  línea de comandos (combine, export, form...).

## 1.5.0 — 2026-11-21

- **Los menús en grupos**: Archivo, Editar y Ver tienen submenús (Archivo >
  Nuevo, Exportar, Importar y Seguridad; Editar > Seleccionar, Organizar,
  Quitar anotaciones; Ver > Paneles, Anotaciones, Ir a, Zoom, Disposición de
  página).
- **Barras de herramientas como en KDE**: Configuración > Barras de
  herramientas (todas) y el clic derecho sobre una barra (esa): la posición
  del texto (solo iconos, solo texto, junto a los iconos o debajo), el
  tamaño de los iconos, su bloqueo; el diálogo Personalizar también los fija
  para cada barra.
- **Archivo > Exportar** (y `py-pdftools export`): las páginas como imágenes
  (PNG, JPEG, TIFF; una resolución; gris), las imágenes del documento y el
  texto (Markdown, HTML, simple).
- **Dividir** en los marcadores de un nivel (partes con su nombre) y por
  tamaño (ninguna parte mayor que lo pedido); un archivo por página con el
  nombre de su etiqueta (`py-pdftools pages --split-bookmarks`,
  `--split-size`).
- **La versión de PDF**: Archivo > Guardar una copia > Con otra versión de
  PDF, y `py-pdftools pdf-version`; se nombra lo que usa el documento y no
  tiene la versión elegida.
- **Etiquetas de página bajo las miniaturas, en todos los modos**: una
  etiqueta cambiada fuera de Foliar (Etiquetas > Numerar esta página, en el
  menú de las miniaturas) no se veía, porque solo Foliar mostraba etiquetas;
  ahora la barra de estado dice qué páginas tomaron qué etiquetas, o que ya
  las tenían.
- **Ctrl+A en las miniaturas** selecciona todas las páginas (en otras partes
  sigue seleccionando las anotaciones de la página); su menú tiene
  Seleccionar todas las páginas.
- Las etiquetas de página se leen con pikepdf al combinar, exportar y
  dividir: el PyMuPDF de algunas distribuciones (el de Fedora) leía mal
  algunas (“ageLabel2” por 2).
- py-pdfocr figura entre los programas de los que viene py-pdftools.

## 1.4.0 — 2026-11-20

- **Archivo > Guardar una copia > Más pequeña** (y `py-pdftools reduce`):
  una copia que ocupa menos espacio, en uno de cuatro niveles: imágenes
  dibujadas de nuevo a 220, 150 o 96 ppp (solo las que se muestran por
  encima de eso), fuentes reducidas a los caracteres usados, y fuera lo que
  nada usa; el diálogo muestra adónde van los bytes.
- **Enlaces creados y cambiados**: la herramienta Enlace (J, en Anotar)
  dibuja un enlace a una página, una dirección u otro PDF; un clic en un
  enlace lo cambia o lo quita; Editar > Enlaces hace enlaces de las
  direcciones del texto, o los quita todos. Los enlaces de las páginas
  giradas se encuentran ahora donde están.
- **Formularios rellenados**: el panel Formulario (F6) tiene un editor para
  cada campo, y los clics en la página marcan las casillas de verificación y
  los botones de opción. Los números, los porcentajes, las fechas y los
  números de teléfono se comprueban y se muestran en su formato, y las sumas
  se calculan, como lo piden los scripts del formulario, sin JavaScript.
- **Datos de formulario**: se exportan e importan como JSON, CSV, XFDF o
  FDF; una copia con el formulario aplanado; `py-pdftools form show | fill |
  table | flatten`.
- **Firmas digitales** (Archivo > Firmas digitales; con pyHanko, una
  dependencia opcional): se crea un ID digital autofirmado; el documento se
  firma de forma visible o no, se certifica y se bloquean sus campos, con un
  sello de tiempo de un servidor si se indica uno; las firmas se comprueban
  (intactas, válidas, de confianza, qué cambió después de ellas), sus
  firmantes pasan a ser de confianza, y se abre la versión que firmó cada
  una.

## 1.3.0 — 2026-11-20

- **Archivo > Combinar archivos** (y `py-pdftools combine`): un PDF hecho de
  varios, o de algunas de sus páginas en un orden, un archivo tras otro, con
  sus enlaces, anotaciones y campos de formulario; sus marcadores bajo uno
  por cada archivo, tal como están, o ninguno; sus etiquetas de página
  conservadas si se quiere. Los archivos protegidos se leen con sus
  contraseñas.
- **Archivo > PDF nuevo a partir de imágenes** (y `py-pdftools
  from-images`): un PDF de fotografías o escaneos, una página por imagen
  (cada cuadro de un TIFF), tan grande como es o en papel con un margen; las
  fotografías se giran como dice la cámara; después puede abrirse en el modo
  OCR.

## 1.2.0 — 2026-11-20

- **Redact > Find text only covered** (Censurar > Buscar texto solo
  cubierto): texto que sigue en el archivo debajo de un recuadro, una
  imagen o una anotación dibujados encima, de modo que parece censurado
  pero puede copiarse o encontrarse. Se muestra junto con lo que lo
  cubre, y se le pueden poner recuadros encima para que la copia
  censurada lo saque.
- **Las capas ocultas se eliminan** al sanear (una clase propia en
  Remove hidden information, Quitar información oculta) y al limpiar la
  copia censurada: lo que contienen las capas desactivadas se saca de las
  páginas, y también las capas mismas, con sus nombres.
- **File > Protect with passwords** (Archivo > Proteger con
  contraseñas): una contraseña para abrir el documento (AES-256), otra
  para sus permisos (imprimir, copiar, comentarios y formularios,
  páginas, otros cambios), o las dos. Un archivo protegido solo en sus
  permisos sigue así ahora cuando se guardan sus anotaciones, y en las
  copias censuradas y saneadas.
- Las barras de herramientas pueden cambiarse (Settings > Customize the
  toolbars, Configuración > Personalizar las barras de herramientas, o
  un clic derecho en una barra): sus botones y su orden, con todas las
  acciones de los menús, las herramientas y los modos; pueden añadirse y
  quitarse barras propias.
- Iconos en los botones de los modos, de la barra de OCR y del panel
  Impose.

## 1.1.0 — 2026-11-20

Moverse por un documento, en todos los modos. Esta versión trae también
los cambios de la 1.0.0, que no se etiquetó ni se publicó por separado.

- **Marcadores** (View > Bookmarks, Ver > Marcadores, F5): un panel con
  los marcadores del documento en forma de árbol, con un filtro. Su menú
  del clic derecho añade un marcador en el lugar que se muestra, y
  renombra, mueve, sangra, da estilo o borra marcadores, o los crea a
  partir de los títulos del texto.
- **Los enlaces** se siguen con un clic (Ctrl+clic con Select text): a
  su lugar en el documento, a otro PDF o, después de preguntar, a una
  dirección web o de correo. Las direcciones escritas en el texto también
  son enlaces. Los enlaces que inician un programa no se siguen.
- **Previous view y Next view** (Vista anterior y Vista siguiente,
  Alt+Izquierda, Alt+Derecha) recorren los lugares a los que se saltó con
  enlaces, marcadores, la casilla de página y Find.
- **Abrir en un lugar**: `book.pdf#page=12` o `#nameddest=intro`; cada
  archivo se abre donde se dejó, o como él mismo lo pide; y, si la
  configuración lo indica, los documentos abiertos al final de la última
  sesión vuelven a abrirse.
- **Dos páginas lado a lado** (Ctrl+Shift+2), con la primera página sola
  como portada si se quiere.
- Más zooms: ajustar a la altura (Ctrl+8), ajustar al área impresa
  (Ctrl+7), tamaño real (Ctrl+Shift+0), un porcentaje escrito en la
  casilla del zoom y la herramienta Zoom to area (Ampliar una zona, Z).
- Girar la vista (Ctrl+], Ctrl+[) sin cambiar el archivo.
- Colores de lectura (View > Reading colours, Ver > Colores de lectura):
  blanco, amarillo o verde sobre negro, claro sobre gris oscuro, o
  colores propios.
- Pantalla completa como presentación (F11); las páginas con un tiempo
  de visualización pasan solas, y las que tienen una transición aparecen
  con un fundido.
- **Pestañas y vista dividida**: File > Open in a new tab (Archivo >
  Abrir en una pestaña nueva, Ctrl+T), o todos los documentos así; View >
  Split the view (Ver > Dividir la vista, `Ctrl+\`) muestra dos
  documentos lado a lado.
- Un documento que otro programa cambia en el disco se vuelve a abrir en
  el mismo lugar (después de preguntar, si hay algo sin guardar).
- Los detalles de una página (etiqueta, tamaño, papel, orientación,
  anotaciones) al pasar el puntero sobre su miniatura.
- Mantener pulsado el espacio convierte cualquier herramienta en Hand
  (Mano); el botón central desplaza solo; los espacios entre las páginas
  pueden ocultarse.
- 466 pruebas.

## 1.0.0 — 2026-11-20

Sin etiqueta; sus cambios se publicaron con la 1.1.0.

- **El modo OCR**, entre Read (Leer) y Redact (Censurar) (Ctrl+2): su
  panel elige las páginas, ordena los idiomas, endereza las páginas que
  están de lado y fija por debajo de qué confianza una palabra es dudosa.
- **Select text** (Seleccionar texto, X), junto a Hand en todos los
  modos: arrastrar sobre el texto, también de una página a otra;
  Alt+arrastrar selecciona una columna; doble clic en una palabra, triple
  clic en una línea. Ctrl+C lo copia, y un clic derecho lo resalta, lo
  subraya, lo tacha, lo marca para censurarlo o lo busca.
- **Ejecución en segundo plano** (Settings > General): cuando se cierra
  la última ventana, el programa sigue corriendo con un icono en la
  bandeja del sistema, y `py-pdftools-gui`, si se inicia de nuevo, le
  pasa sus archivos, que abre enseguida. File > Quit (Archivo > Salir) lo
  termina.
- Settings > Performance (Configuración > Rendimiento): un perfil de
  memoria (bajo, normal, alto o todas las páginas) fija cuántas páginas,
  teselas y miniaturas se guardan y cuántos procesos las dibujan;
  selecciones con transparencia o como contornos; el suavizado del texto
  y de los gráficos.
- El menú de páginas está organizado en grupos, con un título que nombra
  las páginas elegidas, y en submenús.

## 0.5.0 — 2026-11-20

- **Varias miniaturas a la vez**: Ctrl+clic y Shift+clic eligen páginas
  sin ir a ellas, en cualquier modo, y un clic derecho da el menú de
  páginas para ellas. Son también las páginas elegidas de Foliate
  (Foliar).
- La casilla de página muestra la etiqueta de la página visible y acepta
  una etiqueta, (n) para la página n, o un número.
- Un gestor de idiomas de OCR, en la configuración, enumera todos los
  idiomas que tesseract puede leer y descarga, actualiza o elimina sus
  modelos más precisos.

## 0.4.0 — 2026-11-20

- **OCR**: Edit > Recognise text (OCR) (Editar > Reconocer el texto
  (OCR), Ctrl+Shift+O) lee las páginas escaneadas con el programa
  tesseract y escribe su texto, invisible, en el documento, como un solo
  cambio que puede deshacerse. Las páginas que están de lado pueden
  enderezarse antes, y las palabras dudosas se muestran junto a su imagen
  para corregirlas.
- La copia con texto buscable usa el mismo motor, con varias páginas a
  la vez.
- `py-pdftools ocr` hace lo mismo desde la línea de comandos (`--lang`,
  `--pages`, `--rotate`, `--report`, `--languages`, `--download`).
- La indicación de cada modo aparece sobre las páginas unos segundos, y
  de nuevo con Help > Tips for this mode (Ayuda > Consejos de este modo,
  F1).
- Las pruebas dibujan sus ventanas en un servidor X propio (Xvfb) cuando
  está instalado, no en la pantalla del usuario.

## 0.3.0 — 2026-11-20

Documentos grandes.

- **Copias de trabajo en el disco**, en `~/.cache/py-pdftools/work`, no
  en la carpeta temporal, que en Fedora está en la memoria: cada cambio
  de un documento grande ocupaba tanta RAM como el documento. El
  historial guarda los últimos diez cambios del documento.
- Una página que tarda más de 20 segundos en dibujarse, o hace morir su
  proceso, se muestra en gris con el motivo y no se vuelve a intentar.
- Solo se hacen las miniaturas cercanas a las visibles, y se guardan 400
  como máximo: las de 200 páginas escaneadas tardan 0,9 s en lugar de
  30 s.
- **Zoom profundo por teselas**: una página grande se dibuja entera a
  menor resolución, y la parte visible en teselas nítidas de 1024
  píxeles.
- 416 pruebas.

## 0.2.0 — 2026-11-19

- **Cinco modos**, en el orden del trabajo sobre un documento: Read,
  Redact, Annotate, Foliate (el antiguo modo Pages) e Impose (Leer,
  Censurar, Anotar, Foliar e Imponer; Ctrl+1 a Ctrl+5). Cada modo
  conserva su propia disposición de la ventana, también en la sesión
  siguiente.
- **pdf2iso viene incluido** (`core/pdf2iso.py`, de pdf2iso 2.1): las
  copias PDF/A y PDF/X solo necesitan Ghostscript. La línea de comandos
  tiene `py-pdftools pdf2iso`.
- Correcciones: las partes que hacen `pages --split-every` y
  `--split-at` conservan la protección del original y obedecen a
  `--conform`; un comentario más largo que una página ya no rompe el
  resumen de los comentarios; Save ya no falla con un TypeError después
  de deshacer un cambio del documento mismo; cambiar el idioma de la
  interfaz conserva los cambios sin guardar; una página dibujada sin sus
  anotaciones ya no las pierde la vez siguiente.
- El código que los cuatro programas tenían en varias copias está ahora
  en un solo lugar cada uno (`core/pdfdoc.py`, `core/matrix.py` y
  otros). Unos 1900 comentarios en el código.
- Las pruebas pasan en Linux y Windows (407 pruebas). Páginas de manual.

## 0.1.0 — 2026-11-19

- Primera versión: py-annotate, py-redact, py-foliation y py-imposition
  en una sola ventana y una sola línea de comandos, en inglés y en
  español.
- La ventana tiene cuatro modos: Annotate, Redact (de py-redact), Pages
  (de py-foliation: etiquetas de página, encabezados y pies, marcas de
  agua, el orden de las páginas) e Impose (de py-imposition). Los cambios
  del documento mismo se hacen sobre una copia de trabajo y se deshacen
  junto con las anotaciones, en un solo historial.
- La línea de comandos, `py-pdftools`, tiene `labels`, `view`,
  `header-footer`, `watermark`, `pages` e `impose`.
- Paquetes: una AppImage, un RPM firmado para Fedora (también en Copr,
  `nivaca/py-pdftools`) e instaladores para Linux, macOS y Windows.
