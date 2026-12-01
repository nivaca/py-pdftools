"""Firmar con una tarjeta inteligente, una llave USB o un documento nacional de identidad, por su módulo PKCS #11,
como permite Stirling-PDF: la clave no sale nunca de la tarjeta, y el PIN se pide al firmar. Lo hacen pyHanko
(pyhanko.sign.pkcs11) y python-pkcs11, que no son obligatorios (los trae el extra cards). El módulo es una
biblioteca del sistema: la de OpenSC sirve para la mayoría de las tarjetas, y la de p11-kit reúne las que el
sistema tenga."""

from __future__ import annotations

import glob
import os
import sys

from ..core.interface import tr

# Where the modules usually are (the first found is offered): OpenSC, p11-kit's proxy, on each system
CANDIDATES = (
    "/usr/lib64/opensc-pkcs11.so", "/usr/lib64/pkcs11/opensc-pkcs11.so", "/usr/lib/x86_64-linux-gnu/opensc-pkcs11.so",
    "/usr/lib/opensc-pkcs11.so", "/usr/lib64/p11-kit-proxy.so", "/usr/lib/x86_64-linux-gnu/p11-kit-proxy.so",
    "/usr/local/lib/opensc-pkcs11.so", "/opt/homebrew/lib/opensc-pkcs11.so", "/Library/OpenSC/lib/opensc-pkcs11.so",
    r"C:\Windows\System32\opensc-pkcs11.dll",
)


class TokenError(Exception):
    pass


def available() -> bool:
    """Whether python-pkcs11 and pyHanko's PKCS #11 signer are installed."""
    try:
        import pkcs11  # noqa: F401
        from pyhanko.sign import pkcs11 as _p11  # noqa: F401
    except Exception:  # noqa: BLE001
        return False
    return True


def modules() -> list[str]:
    """The PKCS #11 modules found on this computer, the usual ones first."""
    found = [p for p in CANDIDATES if os.path.isfile(p)]
    if sys.platform.startswith("linux"):
        found += [p for p in sorted(glob.glob("/usr/lib*/pkcs11/*.so")) if p not in found]
    return found


def _lib(module: str):
    import pkcs11

    try:
        return pkcs11.lib(module)
    except Exception as e:  # noqa: BLE001 (not a module, or it can't be loaded)
        raise TokenError(tr("{module} cannot be loaded as a PKCS #11 module: {error}", module=module,
                            error=e)) from None


def tokens(module: str) -> list[str]:
    """The labels of the tokens (cards, keys) present through MODULE."""
    lib = _lib(module)
    try:
        return [t.label.strip() for t in lib.get_tokens()]
    except Exception as e:  # noqa: BLE001
        raise TokenError(tr("The cards cannot be read: {error}", error=e)) from None


def signer(module: str, label: str, pin: str):
    """(session, pyHanko's signer) for the first key of the token LABEL through MODULE, opened with PIN; the
    caller closes the session."""
    from pkcs11 import Attribute, ObjectClass
    from pyhanko.sign import pkcs11 as p11

    try:
        # (pyHanko 0.20 en adelante: el token se elige por sus criterios, aquí su etiqueta)
        from pyhanko.config.pkcs11 import TokenCriteria

        session = p11.open_pkcs11_session(module, token_criteria=TokenCriteria(label=label), user_pin=pin)
    except Exception as e:  # noqa: BLE001 (a PIN not right, a card taken out...)
        raise TokenError(tr("The card {label} cannot be opened: {error}", label=label, error=e)) from None
    try:
        keys = list(session.get_objects({Attribute.CLASS: ObjectClass.PRIVATE_KEY}))
        if not keys:
            raise TokenError(tr("There is no key on the card {label}", label=label))
        key_id = keys[0][Attribute.ID]
        return session, p11.PKCS11Signer(session, key_id=key_id, cert_id=key_id)
    except TokenError:
        session.close()
        raise
    except Exception as e:  # noqa: BLE001
        session.close()
        raise TokenError(tr("The key of the card {label} cannot be used: {error}", label=label, error=e)) from None
