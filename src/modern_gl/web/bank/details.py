"""The details of a bank account in the browser (D78): its name, IBAN, the card's last
digits, closed or not — shown to correct, and saved. A cash desk has none. The rules are
`application.bank.account_commands`; here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import CARD, VAT_DEPOSIT, bank_accounts
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.ledger import Ledger
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import place_of


def shown(conn: Connection, company_id: int, place: BankPlace, day: str) -> dict[str, Any] | None:
    """What the form starts with; None — a cash desk. `card` — it has digits, `iban` —
    None for the ƏDV deposit: the portal knows it, not a bank."""
    if place.is_cash:
        return None
    account = next(a for a in bank_accounts(conn, company_id, day) if a.place.key == place.key)
    return {
        "name": place.name,
        "iban": None if account.kind == VAT_DEPOSIT else account.iban,
        "card": account.kind == CARD,
        "digits": account.card_digits,
        "closed": account.closed,
    }


def take(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{name, iban, digits, closed}` saved (one `Ledger` scenario)."""
    place = place_of(ledger.conn, company_id, key)
    ledger.bank.change_bank_details(
        company_id,
        place.account_id,
        place.value_id,
        name=str(data.get("name") or ""),
        iban=str(data.get("iban") or ""),
        card_digits=str(data.get("digits") or ""),
        closed=data.get("closed") is True,
    )
    return {"done": True}
