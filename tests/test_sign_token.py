"""Firmar con una tarjeta o llave por PKCS #11 (signatures/token.py): con SoftHSM, una tarjeta hecha de software,
se pone en ella una clave y su certificado, se firma, y la firma se comprueba. Solo donde SoftHSM y python-pkcs11
están (en las demás máquinas se salta)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pymupdf
import pytest

from py_pdftools.signatures import token

SOFTHSM = next((p for p in ("/usr/lib64/softhsm/libsofthsm2.so", "/usr/lib/softhsm/libsofthsm2.so",
                            "/usr/lib64/pkcs11/libsofthsm2.so") if os.path.isfile(p)), None)
pytestmark = pytest.mark.skipif(
    SOFTHSM is None or not token.available() or shutil.which("softhsm2-util") is None
    or shutil.which("pkcs11-tool") is None or shutil.which("openssl") is None,
    reason="SoftHSM, python-pkcs11, OpenSC's pkcs11-tool and openssl are needed")


@pytest.fixture
def card(tmp_path, monkeypatch):
    """A token 'test' (PIN 1234) with a key and its certificate, in a SoftHSM of its own."""
    (tmp_path / "tokens").mkdir()
    conf = tmp_path / "softhsm2.conf"
    conf.write_text(f"directories.tokendir = {tmp_path / 'tokens'}\nobjectstore.backend = file\n")
    monkeypatch.setenv("SOFTHSM2_CONF", str(conf))
    run = lambda *a: subprocess.run(a, check=True, capture_output=True, cwd=tmp_path)  # noqa: E731
    run("softhsm2-util", "--init-token", "--free", "--label", "test", "--pin", "1234", "--so-pin", "0000")
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "key.pem", "-out", "cert.pem",
        "-days", "30", "-subj", "/CN=Card Holder")
    run("openssl", "pkcs8", "-topk8", "-nocrypt", "-in", "key.pem", "-outform", "DER", "-out", "key.der")
    run("openssl", "x509", "-in", "cert.pem", "-outform", "DER", "-out", "cert.der")
    for kind, path in (("privkey", "key.der"), ("cert", "cert.der")):
        run("pkcs11-tool", "--module", SOFTHSM, "--login", "--pin", "1234", "--token-label", "test",
            "--write-object", path, "--type", kind, "--id", "01", "--label", "holder")
    return SOFTHSM


def test_tokens_listed_and_a_wrong_pin(card):
    assert "test" in token.tokens(card)
    with pytest.raises(token.TokenError):
        token.signer(card, "test", "9999")
    with pytest.raises(token.TokenError):
        token.tokens(str(Path(card).with_name("missing.so")))


def test_signed_with_the_card(card, tmp_path):
    from py_pdftools.signatures import sign as S

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "To be signed with a card")
    doc.save(tmp_path / "d.pdf")
    options = S.Options(Path(), "1234", reason="Approved", token_module=card, token_label="test")
    name = S.sign(tmp_path / "d.pdf", tmp_path / "signed.pdf", options)
    signed = pymupdf.open(tmp_path / "signed.pdf")
    assert name and any(w.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE for w in signed[0].widgets())
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature

    with open(tmp_path / "signed.pdf", "rb") as f:
        status = validate_pdf_signature(PdfFileReader(f).embedded_signatures[0])
    assert status.intact and status.valid  # (the signature holds; its signer, self-made, is not trusted)
    assert "Card Holder" in status.signing_cert.subject.human_friendly
