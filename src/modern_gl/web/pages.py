"""What the server still draws itself: a problem (D258)."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.layout import link, page


def problem(message: str) -> str:
    return page(tr("Не удалось показать страницу"), message, link("/", tr("Все компании")))
