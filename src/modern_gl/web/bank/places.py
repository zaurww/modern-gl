"""A bank account in an address (D268): its key — the GL account and the element of the bank
account directory, "21-41" ("21" — an account without the directory)."""

from __future__ import annotations

from modern_gl.application.bank import bank_places
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.catalog import Catalog
from modern_gl.domain.errors import NotFoundError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection


def key_of(place: BankPlace) -> str:
    return (
        str(place.account_id) if place.value_id is None else f"{place.account_id}-{place.value_id}"
    )


def place_of(conn: Connection, company_id: int, key: str) -> BankPlace:
    """The bank account of an address's key; NotFoundError — none."""
    found = next((p for p in bank_places(conn, company_id) if key_of(p) == key), None)
    if found is None:
        raise NotFoundError(tr("Такого банковского счёта нет"))
    return found


def account_names(conn: Connection, company_id: int) -> dict[int, str]:
    """The GL accounts by name: a page of the bank says an account so, never by its
    number (D276)."""
    cat = Catalog(conn, company_id)
    return {account_id: info.name for account_id, info in cat.accounts.items()}
