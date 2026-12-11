"""The opening balance a bank account's first statement says, offered in the browser
(2026-12-10; the program does it after a file, D247): the statements of a year loaded,
no balance entered — every one says «fərq», and a newcomer cannot tell why. The page says
why in words and takes the bank's balance with one button."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank.file_openings import opening_of, statement_openings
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
    day = ru_date(found.start)
    if place.account_type == "vat_deposit":
        text = tr(
            "Начальный остаток не введён — поэтому программа не сходится с порталом. На "
            "начало {date} на портале было {amount}.",
            date=day,
            amount=money,
        )
    else:
        text = tr(
            "Начальный остаток не введён — поэтому выписки не сходятся с банком. По банку на "
            "начало {date} на счёте было {amount}.",
            date=day,
            amount=money,
        )
    return {
        "text": text,
        "button": tr("Ввести остаток {amount}", amount=money),
        "minor": found.lines[0].amount,
    }


def take(ledger: Ledger, company_id: int, key: str) -> dict[str, Any]:
    """The bank's balance into the opening balances (`take_file_openings`, D247)."""
    found = statement_openings(ledger.conn, company_id, place_of(ledger.conn, company_id, key))
    if found is None:
        raise ValueError(tr("Начальный остаток уже введён"))
    return {"document": ledger.bank.take_file_openings(company_id, found)}


def left(conn: Connection, company_id: int, place: BankPlace) -> dict[str, Any] | None:
    """The loaded lines removed: the opening balance is not one of them — the page says it
    stayed and offers to take it back too (D290); None — there is none."""
    amount = opening_of(conn, company_id, place)
    if not amount:
        return None
    money = f"{format_minor(amount)} {place.currency or '₼'}".replace(" ", "\u00a0")
    return {
        "text": tr("Начальный остаток {amount} остался.", amount=money),
        "button": tr("Удалить и его"),
    }


def remove(ledger: Ledger, company_id: int, key: str) -> dict[str, Any]:
    """The account's opening balance taken back (`remove_opening`)."""
    ledger.bank.remove_opening(company_id, place_of(ledger.conn, company_id, key))
    return {"message": tr("Начальный остаток удалён.")}
