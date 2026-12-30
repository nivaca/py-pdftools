"""La aplicación de Qt del programa: una QApplication que atiende ella misma los eventos que Qt solo le da a ella.

Hoy, los del lápiz de una tableta que se acerca a la pantalla o se aleja (véase touch.py): antes los recogía un
filtro de eventos de toda la aplicación, que veía cada evento de cada objeto del programa, y cada uno pasaba por
Python. El método event, en cambio, solo recibe los dirigidos a la aplicación, que son pocos.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

_PROXIMITY = (QEvent.Type.TabletEnterProximity, QEvent.Type.TabletLeaveProximity)


class Application(QApplication):
    tells_proximity = True  # (touch._Proximity needs no filter of its own)

    def event(self, event):
        kind = event.type()
        if kind in _PROXIMITY:
            from .touch import _Proximity

            _Proximity.tell(kind == QEvent.Type.TabletEnterProximity)
        return super().event(event)
