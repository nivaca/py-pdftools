"""Un aviso con botones sobre las páginas (como los de GNOME Papers, calibre o PDFCraft): «3 anotaciones borradas —
Deshacer», «Guardado archivo.pdf — Abrir · Mostrar en la carpeta». Se va solo pasados unos segundos, salvo un
error, que se queda hasta cerrarlo; la barra de estado decía lo mismo, pero sin botones y donde nadie mira."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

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
                           " QFrame#notice QLabel { color: white; }"
                           " QFrame#notice QPushButton { color: #9cd2ff; background: transparent; border: none;"
                           " font-weight: bold; padding: 2px 6px; }"
                           " QFrame#notice QToolButton { color: white; background: transparent; border: none; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 6, 6, 6)
        self.text = QLabel()
        self.text.setWordWrap(True)
        lay.addWidget(self.text, 1)
        self.row = QHBoxLayout()
        lay.addLayout(self.row)
        close = QToolButton()
        close.setText("✕")
        close.setToolTip(tr("Close"))
        close.setAccessibleName(tr("Close"))
        close.clicked.connect(self.hide)
        lay.addWidget(close)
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

    def _place(self):
        """Centred near the bottom of the host, at most 640 pixels wide."""
        width = max(min(self.host.width() - 48, 640), 200)
        self.setFixedWidth(width)
        self.adjustSize()
        self.move((self.host.width() - width) // 2, max(self.host.height() - self.height() - 28, 0))

    def eventFilter(self, obj: QObject, event):
        if obj is self.host and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return False
