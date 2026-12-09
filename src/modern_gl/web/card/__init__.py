"""«Карточка счёта» in the browser (D258): opened from the trial balance."""

from __future__ import annotations

from modern_gl.i18n import tr
from modern_gl.web.card.answers import account_card
from modern_gl.web.sections import Read, Section, register


def labels() -> dict[str, str]:
    """The words of the card pages."""
    return {
        "card": tr("Карточка счёта"),
        "corrAccount": tr("Корр. счёт"),
        "balance": tr("Сальдо"),
        "wholeAccount": tr("Весь счёт"),
    }


register(Section("card", reads=(Read("card", account_card, page=True),), labels=labels))
