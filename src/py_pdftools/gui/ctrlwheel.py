"""Ctrl con la rueda del ratón cambia el tamaño de unas miniaturas (las del panel, las del clasificador), como en
PDF Arranger y Stirling-PDF: mueve el deslizador que ya lo hacía, de un paso por cada vuelta de la rueda."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractScrollArea, QSlider


class CtrlWheel(QObject):
    """Ctrl and the wheel over VIEW move SLIDER by STEP each notch (up: larger)."""

    def __init__(self, view: QAbstractScrollArea, slider: QSlider, step: int = 20):
        super().__init__(view)
        self.slider, self.step = slider, step
        view.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            notches = event.angleDelta().y() / 120
            if notches:
                self.slider.setValue(self.slider.value() + round(notches * self.step))
            return True  # (no se desplaza la lista)
        return False
