"""A cell of a form as the browser keeps it (D259): an account with its subconto positions,
a side of a line, a currency — the same for every form that enters lines."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from modern_gl.application.catalog import AccountInfo, Catalog

LIMIT = 50  # a list shows the first matches; typing narrows it
POSITIONS = 3


def account_group(cat: Catalog, account: AccountInfo) -> str:
    """The group an account is in, said in grey beside its name: two «Digər» apart."""
    parent = cat.accounts.get(account.parent_id) if account.parent_id is not None else None
    return parent.name if parent else ""


def account_info(cat: Catalog, account: AccountInfo) -> dict[str, Any]:
    """An account as a cell shows it — by its name, never its number (D275: charts number
    differently; the number still finds it); its subconto positions, the owner of each
    (the counterparty whose contracts a contract cell lists)."""
    return {
        "id": account.id,
        "label": account.name,
        "short": account.name,
        "code": account.code,  # not shown: for the reports and the tests
        "group": account_group(cat, account),
        "currency": account.currency,  # domain.currency: 0 manat, 1 only in currency, 2 either
        "counted": account.id in cat.counted,  # it may say how many (D199)
        "invoice": cat.takes_invoice(account.id),  # its lines may name an e-qaimə (D38)
        "subconto": [
            {
                "pos": pos,
                "kind": kind,
                "name": cat.kinds.get(kind, ""),
                "owner": cat.owner_slot(account, pos),
            }
            for pos, kind in enumerate(account.sc_kinds)
            if kind is not None
        ],
    }


def currency(cat: Catalog, currency_id: int | None) -> dict[str, Any] | None:
    """A currency as its cell keeps it (a USD bank account brings its own); None — manat."""
    if currency_id is None or currency_id not in cat.currencies:
        return None
    return {"id": currency_id, "label": cat.currencies[currency_id].code}


def side(cat: Catalog, account_id: int, values: Sequence[int | None]) -> dict[str, Any]:
    """A side of a line: the account and its elements, three positions."""
    padded = [*values, *[None] * POSITIONS][:POSITIONS]
    return {
        "account": account_info(cat, cat.accounts[account_id]),
        "subconto": [None if v is None else {"id": v, "label": cat.value(v).name} for v in padded],
    }
