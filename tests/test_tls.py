"""The program's own requests trust only the system's roots (infrastructure/tls.py):
a cached intermediate of the «CA» store broke the update download (2026-12-08)."""

from __future__ import annotations

import ssl
import sys

import pytest

from modern_gl.infrastructure import tls


def test_only_certificates_trusted_for_servers_are_anchors():
    entries = [
        (b"root", "x509_asn", frozenset({tls.SERVER_AUTH})),
        (b"any", "x509_asn", True),
        (b"mail", "x509_asn", frozenset({"1.3.6.1.5.5.7.3.4"})),
        (b"off", "x509_asn", False),
        (b"crl", "pkcs_7_asn", True),
    ]
    assert tls.roots(entries) == [b"root", b"any"]


def test_the_context_checks_the_name_and_the_chain():
    ctx = tls.context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname


@pytest.mark.skipif(sys.platform != "win32", reason="the stores of Windows")
def test_intermediates_of_the_ca_store_are_not_anchors():
    stores = ssl.enum_certificates  # type: ignore[attr-defined]  Windows only
    loaded = {ssl.DER_cert_to_PEM_cert(d) for d in tls.roots(stores("ROOT"))}
    middle = [d for d, enc, _ in stores("CA") if enc == "x509_asn"]
    anchors = tls.context().get_ca_certs(binary_form=True)
    assert not {ssl.DER_cert_to_PEM_cert(d) for d in middle if d in anchors} - loaded
