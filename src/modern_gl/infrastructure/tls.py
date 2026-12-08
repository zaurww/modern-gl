"""The TLS context of the program's own requests (GitHub, cbar.az, e-taxes.gov.az).

On Windows Python's default context trusts both the «ROOT» store and the «CA» store of
intermediates; OpenSSL then takes a cached intermediate as the end of the chain and fails
when its own issuer is not there (2026-12-08: Let's Encrypt «YR2» in «CA», «Root YR» only
in the server's chain — «unable to get issuer certificate», the update could not be
downloaded). Only the roots are trust anchors; the server sends the intermediates."""

from __future__ import annotations

import ssl
import sys
from collections.abc import Iterable

SERVER_AUTH = "1.3.6.1.5.5.7.3.1"

Entry = tuple[bytes, str, "set[str] | frozenset[str] | bool"]


def roots(entries: Iterable[Entry]) -> list[bytes]:
    """The certificates of a Windows store trusted for servers (DER)."""
    return [
        der
        for der, encoding, trust in entries
        if encoding == "x509_asn"
        and (trust is True or (trust is not False and SERVER_AUTH in trust))
    ]


def context() -> ssl.SSLContext:
    """Verifies the server's name and its chain up to a root of the system."""
    if sys.platform != "win32":
        return ssl.create_default_context()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # verifies the host and the chain
    for der in roots(ssl.enum_certificates("ROOT")):  # type: ignore[attr-defined]
        try:
            ctx.load_verify_locations(cadata=der)
        except ssl.SSLError:  # a certificate OpenSSL does not read: not an anchor
            continue
    return ctx
