"""An amount as the browser reads it."""

from __future__ import annotations

from modern_gl.domain.money import format_minor


def plain(minor: int) -> str:
    """ "1200.50": no spaces between the thousands — the browser formats it itself."""
    return format_minor(minor).replace(" ", "")
