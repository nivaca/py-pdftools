"""La contraseña de un documento protegido, pedida en una página de la ventana, como en GNOME Papers, no en una
casilla suelta: el nombre del archivo, el campo (con un botón para ver lo escrito), «Recordarla» en el depósito
de claves del sistema si lo hay (core/keyring_store.py), y el error en la misma página si no era. Mientras está,
lo demás de la ventana no responde, como con la casilla de antes; ask() espera la respuesta."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..core.interface import tr


class PasswordPage(QFrame):
    """The page over the document area of WINDOW; ask() returns (password, remember) or None if cancelled."""

    def __init__(self, window, path: Path, again: bool = False, can_remember: bool = False):
        area = window.centralWidget()
        super().__init__(area)
        self.window_ = window
        self.answer: tuple[str, bool] | None = None
        self.loop = QEventLoop(self)
        self.setAutoFillBackground(True)
        self.setObjectName("password-page")
        title = QLabel(tr("{name} is protected", name=path.name))
        font = QFont(title.font())
        font.setPointSizeF(font.pointSizeF() * 1.4)
        title.setFont(font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        said = QLabel(tr("Its password opens it."))
        said.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error = QLabel(tr("That password is not right. Try again."))
        self.error.setStyleSheet("color: #c0392b;")
        self.error.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error.setVisible(again)
        self.field = QLineEdit()
        self.field.setEchoMode(QLineEdit.EchoMode.Password)
        self.field.setPlaceholderText(tr("Password"))
        self.field.setAccessibleName(tr("Password"))
        self.field.setMinimumWidth(320)
        self.field.returnPressed.connect(self._open)
        self.show_it = QPushButton(tr("Show"))
        self.show_it.setCheckable(True)
        self.show_it.setToolTip(tr("Show what is typed"))
        self.show_it.toggled.connect(self._shown)
        row = QHBoxLayout()
        row.addWidget(self.field, 1)
        row.addWidget(self.show_it)
        self.remember = QCheckBox(tr("Remember it in the system's keyring"))
        self.remember.setToolTip(tr("The next time, the document opens without asking (the password is kept by "
                                    "the system, as other programs keep theirs)"))
        self.remember.setVisible(can_remember)
        self.b_open = QPushButton(tr("Open"))
        self.b_open.setDefault(True)
        self.b_open.clicked.connect(self._open)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self._cancel)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.b_open)
        box = QWidget()
        box.setMaximumWidth(460)
        inner = QVBoxLayout(box)
        for w in (title, said, self.error):
            inner.addWidget(w)
        inner.addSpacing(8)
        inner.addLayout(row)
        inner.addWidget(self.remember)
        inner.addSpacing(8)
        inner.addLayout(buttons)
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        middle = QHBoxLayout()
        middle.addStretch(1)
        middle.addWidget(box)
        middle.addStretch(1)
        lay.addLayout(middle)
        lay.addStretch(2)
        self._follow = _Follow(self)
        area.installEventFilter(self._follow)
        self.setGeometry(area.rect())

    def _shown(self, on: bool):
        self.field.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password)
        self.show_it.setText(tr("Hide") if on else tr("Show"))

    def _open(self):
        if self.field.text():
            self.answer = (self.field.text(), self.remember.isVisible() and self.remember.isChecked())
            self.loop.quit()

    def _cancel(self):
        self.answer = None
        self.loop.quit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            return
        super().keyPressEvent(event)

    def ask(self) -> tuple[str, bool] | None:
        """Show the page and wait for the answer: (password, remember it), or None."""
        w = self.window_
        # Lo demás de la ventana, apagado mientras se pregunta (como hacía la casilla, que era modal)
        parts = [p for p in (w.menuBar(), *w.findChildren(QWidget)) if p is not None
                 and p.parent() is w and p is not w.centralWidget() and p.isEnabled()]
        others = [c for c in w.centralWidget().findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                  if c is not self and c.isEnabled()]
        for p in parts + others:
            p.setEnabled(False)
        self.show()
        self.raise_()
        self.field.setFocus()
        closing = _Closing(self)
        w.installEventFilter(closing)
        try:
            self.loop.exec()
        finally:
            w.removeEventFilter(closing)
            for p in parts + others:
                try:
                    p.setEnabled(True)
                except RuntimeError:  # (gone with the window)
                    pass
            self.hide()
            self.deleteLater()
        return self.answer


class _Follow(QObject):
    """Keeps the page the size of the document area."""

    def __init__(self, page: PasswordPage):
        super().__init__(page)
        self.page = page

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            self.page.setGeometry(obj.rect())
        return False


class _Closing(QObject):
    """The window closed while the page asks: the question ends, cancelled."""

    def __init__(self, page: PasswordPage):
        super().__init__(page)
        self.page = page

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Close:
            self.page._cancel()
        return False
