"""The bank's balance at the end of a statement, typed in the browser (D78): the statement
is checked against it — «сверена», or how far it is from the bank. An empty field takes
the balance back («не введён»). `BankModule.set_bank_closing` writes; here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import bank_statements
from modern_gl.application.ledger import Ledger
from modern_gl.domain.money import to_minor
from modern_gl.i18n import tr
from modern_gl.web.bank.places import place_of
from modern_gl.web.view import iso_date


def take(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{from, to, amount}`: the bank's balance of the statement; "" — not entered. Only
    a statement the account's list has (a day money moved on) takes one — not any period."""
    place = place_of(ledger.conn, company_id, key)
    first = iso_date(str(data.get("from") or ""), "")
    last = iso_date(str(data.get("to") or ""), "")
    known = bank_statements(ledger.conn, company_id, place)
    if not first or not last or (first, last) not in {(s.date_from, s.date_to) for s in known}:
        raise ValueError(tr("Неверный период"))
    typed = str(data.get("amount") or "").strip()
    amount = to_minor(typed) if typed else None  # ValueError — in the user's words
    ledger.bank.set_bank_closing(company_id, place.account_id, place.value_id, first, last, amount)
    return {"done": True}
