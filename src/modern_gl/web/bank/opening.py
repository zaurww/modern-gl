"""The opening balance a bank account's first statement says, offered in the browser
(2026-12-10; the program does it after a file, D247): the statements of a year loaded,
no balance entered — every one says «fərq», and a newcomer cannot tell why. The page says
why in words and takes the bank's balance with one button."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank.file_openings import statement_openings
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.ledger import Ledger
from modern_gl.domain.dates import ru_date
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import place_of


def offer(conn: Connection, company_id: int, place: BankPlace) -> dict[str, Any] | None:
    """What the page says and offers; None — nothing to take."""
    found = statement_openings(conn, company_id, place)
    if found is None:
        return None
    # one word on the page: «5 000.00 ₼» never breaks between its digits
    money = f"{format_minor(found.lines[0].amount)} {place.currency or '₼'}".replace(" ", "\u00a0")
    return {
        "text": tr(
            "Начальный остаток не введён — поэтому выписки не сходятся с банком. По банку на "
            "начало {date} на счёте было {amount}.",
            date=ru_date(found.start),
            amount=money,
        ),
        "button": tr("Ввести остаток {amount}", amount=money),
    }


def take(ledger: Ledger, company_id: int, key: str) -> dict[str, Any]:
    """The bank's balance into the opening balances (`take_file_openings`, D247)."""
    found = statement_openings(ledger.conn, company_id, place_of(ledger.conn, company_id, key))
    if found is None:
        raise ValueError(tr("Начальный остаток уже введён"))
    return {"document": ledger.bank.take_file_openings(company_id, found)}
