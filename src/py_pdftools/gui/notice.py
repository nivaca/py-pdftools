"""Un aviso con botones sobre las páginas (como los de GNOME Papers, calibre o PDFCraft): «3 anotaciones borradas —
Deshacer», «Guardado archivo.pdf — Abrir · Mostrar en la carpeta». Se va solo pasados unos segundos, salvo un
error, que se queda hasta cerrarlo; la barra de estado decía lo mismo, pero sin botones y donde nadie mira."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

from ..core.interface import tr

SECONDS = 7  # (the time a notice stays, unless the mouse is over it)


class Notice(QFrame):
    """The notice, over the bottom of HOST (the pages' view)."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self.setObjectName("notice")
        # Oscuro y redondeado, como el consejo de los modos (hint.py): se lee sobre cualquier página
        self.setStyleSheet("QFrame#notice { background: rgba(32, 32, 32, 230); border-radius: 8px; }"
                           " QFrame#notice QLabel { color: white; background: transparent; }"
                           " QFrame#notice QWidget#noticebuttons { background: transparent; }"
                           " QFrame#notice QPushButton { color: #9cd2ff; background: transparent; border: none;"
                           " font-weight: bold; padding: 2px 6px; }"
                           " QFrame#notice QToolButton { color: white; background: transparent; border: none; }")
        # El texto, los botones y la X: los botones a la derecha del texto si cabe en una línea; si no, en una
        # fila suya debajo (véase _arrange), para que el texto tenga todo el ancho
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(14, 6, 6, 6)
        self.grid.setHorizontalSpacing(6)
        self.grid.setVerticalSpacing(2)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.grid.addWidget(self.text, 0, 0)
        self.grid.setColumnStretch(0, 1)
        self.holder = QWidget()  # (the buttons, in a row)
        self.holder.setObjectName("noticebuttons")
        self.row = QHBoxLayout(self.holder)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.addStretch(1)
        close = QToolButton()
        close.setText("✕")
        close.setToolTip(tr("Close"))
        close.setAccessibleName(tr("Close"))
        close.clicked.connect(self.hide)
        self.close_button = close
        self.grid.addWidget(close, 0, 2, Qt.AlignmentFlag.AlignTop)
        self.buttons: list[QPushButton] = []
        self.timer = QTimer(self, singleShot=True, interval=SECONDS * 1000)
        self.timer.timeout.connect(self._timeout)
        host.installEventFilter(self)
        self.hide()

    def show_notice(self, text: str, actions=(), error: bool = False, seconds: int = SECONDS):
        """TEXT with a button for each (label, callback) of ACTIONS; gone after SECONDS, but an ERROR stays."""
        for b in self.buttons:
            b.deleteLater()
        self.buttons = []
        for label, callback in actions:
            b = QPushButton(label)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            # (pulsado, el aviso se va: lo que hizo lo dice la barra de estado)
            b.clicked.connect(lambda _=False, c=callback: (self.hide(), c()))
            self.row.addWidget(b)
            self.buttons.append(b)
        self.text.setText(text)
        self.text.setStyleSheet("color: #ffb4ab;" if error else "")
        self._place()
        self.show()
        self.raise_()
        if error:
            self.timer.stop()
        else:
            self.timer.start(seconds * 1000)

    def _timeout(self):
        # (con el puntero encima, espera: quizá se va a pulsar un botón)
        if self.underMouse():
            self.timer.start(1500)
        else:
            self.hide()

    def _arrange(self, width: int) -> None:
        """The buttons beside the text, if the text fits on one line there; else on a row of their own, under it."""
        self.grid.removeWidget(self.holder)
        margins = self.grid.contentsMargins()
        room = width - margins.left() - margins.right() - self.close_button.sizeHint().width() - 12
        buttons = self.holder.sizeHint().width() if self.buttons else 0
        one_line = self.text.fontMetrics().horizontalAdvance(self.text.text()) <= room - buttons
        if one_line or not self.buttons:
            self.grid.addWidget(self.holder, 0, 1, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.grid.addWidget(self.holder, 1, 0, 1, 2, Qt.AlignmentFlag.AlignRight)
        self.holder.setVisible(bool(self.buttons))

    def _place(self):
        """Centred near the bottom of the host, at most 640 pixels wide, as high as its text needs at that width
        (without it, a long text was cut: its height was taken before it was wrapped)."""
        width = max(min(self.host.width() - 48, 640), 200)
        self._arrange(width)
        self.setFixedWidth(width)
        self.grid.invalidate()
        self.grid.activate()
        height = self.grid.totalHeightForWidth(width) if self.grid.hasHeightForWidth() else self.sizeHint().height()
        self.setFixedHeight(max(height, self.grid.totalMinimumSize().height()))
        self.move((self.host.width() - width) // 2, max(self.host.height() - self.height() - 28, 0))

    def eventFilter(self, obj: QObject, event):
        if obj is self.host and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False
