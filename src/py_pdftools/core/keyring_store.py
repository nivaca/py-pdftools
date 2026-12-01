"""Las contraseñas de los documentos protegidos, guardadas en el depósito de claves del sistema (KWallet, el anillo
de GNOME, el Llavero de macOS, el Administrador de credenciales de Windows), si se pide al escribirlas: así el
documento se abre la vez siguiente sin preguntar. Lo hace la biblioteca keyring, que no es obligatoria: sin ella,
no se ofrece recordarlas. Una contraseña guardada que ya no abre el archivo se olvida."""

from __future__ import annotations

from pathlib import Path

SERVICE = "py-pdftools"  # (the name the passwords are kept under, in the keyring)


def _keyring():
    try:
        import keyring
    except Exception:  # (not installed, or broken: nothing is remembered)
        return None
    return keyring


def available() -> bool:
    """Whether passwords can be remembered here: the library is there, and a real keyring behind it."""
    k = _keyring()
    if k is None:
        return False
    try:
        backend = k.get_keyring()
    except Exception:  # noqa: BLE001
        return False
    # (el «fail» de keyring, sin depósito de verdad detrás, no sirve)
    return "fail" not in type(backend).__module__ and getattr(backend, "priority", 1) > 0


def _key(path) -> str:
    return str(Path(path).expanduser().resolve())


def recall(path) -> str:
    """The password kept for PATH ('' if none, or if the keyring can't be reached)."""
    k = _keyring()
    if k is None:
        return ""
    try:
        return k.get_password(SERVICE, _key(path)) or ""
    except Exception:  # noqa: BLE001 (locked, refused, no D-Bus: as if there were none)
        return ""


def keep(path, password: str) -> bool:
    """PASSWORD kept for PATH. Whether it could be."""
    k = _keyring()
    if k is None or not password:
        return False
    try:
        k.set_password(SERVICE, _key(path), password)
    except Exception:  # noqa: BLE001
        return False
    return True


def forget(path) -> None:
    """The password kept for PATH, if any, forgotten (it no longer opens the file)."""
    k = _keyring()
    if k is None:
        return
    try:
        k.delete_password(SERVICE, _key(path))
    except Exception:  # noqa: BLE001 (there was none)
        pass
