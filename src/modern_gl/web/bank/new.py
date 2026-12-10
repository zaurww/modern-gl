"""A new bank account typed in the browser (D78): its kind, IBAN, currency, name — the GL
account follows the kind (`application.bank.new_account`), never typed."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank.new_account import (
    KIND_HINTS,
    KIND_TITLES,
    KINDS,
    NewAccount,
    add_account,
)
from modern_gl.application.bank.places import bank_places
from modern_gl.application.currencies import list_currencies
from modern_gl.application.ledger import Ledger
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import key_of


def form(conn: Connection, company_id: int) -> dict[str, Any]:
    """What the form offers: the kinds with their hints, the currencies besides manat."""
    return {
        "kinds": [
            {"kind": k, "title": tr(KIND_TITLES[k]), "hint": tr(KIND_HINTS[k])} for k in KINDS
        ],
        "currencies": [
            {"id": c.id, "code": c.code}
            for c in list_currencies(conn, company_id)
            if c.code != "AZN" and c.active
        ],
    }


def add(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """The account made; its key — the page opens its statements."""
    codes = {str(c.id): c for c in list_currencies(ledger.conn, company_id)}
    chosen = codes.get(str(data.get("currency") or ""))
    if data.get("currency") and chosen is None:
        raise ValueError(tr("Нет такой валюты"))
    new = NewAccount(
        kind=str(data.get("kind") or ""),
        name=str(data.get("name") or ""),
        iban=str(data.get("iban") or ""),
        currency_id=chosen.id if chosen and chosen.code != "AZN" else None,
        currency=chosen.code if chosen else "",
        card_digits=str(data.get("digits") or ""),
    )
    value_id = add_account(ledger, company_id, new)
    place = next(p for p in bank_places(ledger.conn, company_id) if p.value_id == value_id)
    return {"key": key_of(place)}
