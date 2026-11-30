"""Protect: a bar says how strong each password is, and an eye shows what is typed (gui/protect_dialog.py,
core/protection.strength)."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication, QLineEdit

from py_pdftools.core.protection import Protection, strength


def test_strength():
    assert strength("") == (0, "")
    assert strength("abc")[1] == "Very weak"
    assert strength("aaaaaaaaaaaa")[0] < strength("qwmzrtpk")[0] * 1.2  # (repeats count little)
    assert strength("Tr0ub4dor&3-Horse")[1] in ("Strong", "Very strong")


def test_the_dialog():
    from py_pdftools.gui.protect_dialog import ProtectDialog

    QApplication.instance() or QApplication([])
    d = ProtectDialog(Protection())
    d.open_pw.setText("abc")
    assert d.open_strength.format() == "Very weak" and d.open_strength.value() < 28
    eye = d.open_pw.actions()[0]
    eye.trigger()
    assert d.open_pw.echoMode() == QLineEdit.EchoMode.Normal and d.open_again.echoMode() == QLineEdit.EchoMode.Normal
    assert d.owner_pw.echoMode() == QLineEdit.EchoMode.Password  # (the other group's own eye)
    eye.trigger()
    assert d.open_pw.echoMode() == QLineEdit.EchoMode.Password
    d.deleteLater()
