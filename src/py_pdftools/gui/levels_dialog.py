"""Ver > Colores de lectura > Brillo y contraste: tres deslizadores (brillo, contraste, gamma) para leer mejor
escaneos pálidos, como en SumatraPDF y KOReader. Cambian solo la vista, enseguida, en todas las ventanas; Cancelar
deja lo de antes y Normal lo de fábrica (gui/reading.LEVELS)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QSlider, QVBoxLayout

from ..core.interface import tr
from . import reading


class LevelsDialog(QDialog):
    """The sliders; APPLY(levels) is called as they move (a moment after), and with the levels of before on
    Cancel."""

    def __init__(self, apply, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Brightness and contrast"))
        self.apply = apply
        self.before = tuple(reading.LEVELS)
        brightness, contrast, gamma = self.before
        self.brightness = self._slider(-100, 100, brightness)
        self.contrast = self._slider(-100, 100, contrast)
        self.gamma = self._slider(40, 250, round(gamma * 100))  # (in hundredths)
        form = QFormLayout()
        self.said = {}
        for name, slider, text, tip in (
                ("brightness", self.brightness, tr("Brightness:"), tr("Lighter or darker")),
                ("contrast", self.contrast, tr("Contrast:"), tr("The light parts lighter and the dark ones darker")),
                ("gamma", self.gamma, tr("Gamma:"), tr("More than 1 darkens the greys: faded letters come out"))):
            slider.setToolTip(tip)
            label = QLabel()
            # (room for its value, "−100" or "2.50", in letters)
            label.setMinimumWidth(label.fontMetrics().horizontalAdvance("−100 "))
            self.said[name] = label
            row = QHBoxLayout()
            row.addWidget(slider, 1)
            row.addWidget(label)
            form.addRow(text, row)
        note = QLabel(tr("Only the pages in view change, not the file"))
        note.setStyleSheet("color: palette(placeholder-text);")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                                   | QDialogButtonBox.StandardButton.Reset)
        buttons.button(QDialogButtonBox.StandardButton.Reset).setText(tr("Normal"))
        buttons.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(self.normal)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(buttons)
        # (las páginas se dibujan de nuevo un momento después de mover un deslizador, no a cada paso)
        self.later = QTimer(self, singleShot=True, interval=150)
        self.later.timeout.connect(self._apply)
        for slider in (self.brightness, self.contrast, self.gamma):
            slider.valueChanged.connect(self._moved)
        self._say()

    @staticmethod
    def _slider(low: int, high: int, value) -> QSlider:
        s = QSlider(Qt.Orientation.Horizontal)
        s.setRange(low, high)
        s.setValue(int(value))
        s.setMinimumWidth(240)
        return s

    def levels(self) -> tuple:
        return (self.brightness.value(), self.contrast.value(), round(self.gamma.value() / 100, 2))

    def _say(self):
        b, c, g = self.levels()
        self.said["brightness"].setText(f"{b:+d}" if b else "0")
        self.said["contrast"].setText(f"{c:+d}" if c else "0")
        self.said["gamma"].setText(f"{g:.2f}")

    def _moved(self, *_):
        self._say()
        self.later.start()

    def _apply(self):
        self.apply(self.levels())

    def normal(self):
        for slider, value in ((self.brightness, 0), (self.contrast, 0), (self.gamma, 100)):
            slider.setValue(value)

    def accept(self):
        self.later.stop()
        self._apply()
        super().accept()

    def reject(self):
        self.later.stop()
        self.apply(self.before)
        super().reject()
