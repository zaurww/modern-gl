"""What a cell of a form offers (D259): accounts, the elements of a directory, currencies,
the unpaid e-qaimə of a payment's counterparty; «as the last time» for a side of a line; a
new element typed in a cell. Any form that enters lines asks these; nothing is decided here."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from modern_gl.application.catalog import Catalog, search
from modern_gl.application.invoices import open_invoices
from modern_gl.application.invoices.rules import invoice_accounts
from modern_gl.application.journal.new_value import add_typed_value
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import past_postings, recent_subconto
from modern_gl.application.quick_entry.last_time import last_time
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import fold, tr
from modern_gl.web.shared.cells import LIMIT, account_info, currency, side
from modern_gl.web.shared.money import plain


def account_choices(cat: Catalog, text: str) -> list[dict[str, Any]]:
    by_label = {a.label: a for a in cat.leaf_accounts}
    return [account_info(cat, by_label[label]) for label in search(list(by_label), text)[:LIMIT]]


def value_choices(
    cat: Catalog, kind: int, owner: int | None, text: str, recent: Sequence[int] = ()
) -> list[dict[str, Any]]:
    """The elements of a directory a subconto cell offers (a contract — its owner's); before
    anything is typed, the ones this account had lately come first."""
    by_label = {v.label: v for v in cat.values(kind, owner)}
    found = [by_label[label] for label in search(list(by_label), text)]
    if not text.strip() and recent:
        order = {value_id: n for n, value_id in enumerate(recent)}
        found.sort(key=lambda v: order.get(v.id, len(order)))
    return [
        {"id": v.id, "label": v.name, "currency": currency(cat, v.currency_id)}
        for v in found[:LIMIT]
    ]


def currency_choices(cat: Catalog, text: str) -> list[dict[str, Any]]:
    """The currencies a currency cell offers: by code or name."""
    by_label = {c.label: c for c in cat.active_currencies}
    return [
        {"id": by_label[label].id, "label": by_label[label].code}
        for label in search(list(by_label), text)[:LIMIT]
    ]


def recent_values(cat: Catalog, account: int, position: int) -> list[int]:
    """The elements an account's subconto position (1..3) had lately, newest first."""
    return recent_subconto(cat.conn, cat.company_id, account, position, limit=LIMIT)


def last_line(cat: Catalog, side_of: str, account: int, values: list[int | None]) -> dict[str, Any]:
    """«As the last time»: the other side and the memo of the latest posting with this side
    (`application.quick_entry.last_time`); {"found": False} — none."""
    past = last_time(past_postings(cat.conn, cat.company_id), side_of, account, values)
    if past is None:
        return {"found": False}
    other, elements = (
        (past.credit, past.credit_sc) if side_of == "debit" else (past.debit, past.debit_sc)
    )
    return {"found": True, "other": side(cat, other, elements), "memo": past.memo}


def invoice_choices(
    cat: Catalog, side_of: str, account_id: int, values: list[int | None], day: str, text: str
) -> list[dict[str, Any]]:
    """The e-qaimə of the line's counterparty not yet settled on the day, oldest first: on
    the debit — what is owed to it (a payment to a supplier), on the credit — what it owes
    (a customer pays)."""
    partner_at = invoice_accounts(cat.conn, cat.company_id).get(account_id)
    position = partner_at.partner_at if partner_at else None
    counterparty = values[position - 1] if position and position <= len(values) else None
    if counterparty is None:
        return []
    found = open_invoices(cat.conn, cat.company_id, counterparty, side_of == "debit", day)
    wanted = fold(text.strip())
    return [
        {"id": n, "label": i.invoice, "owed": plain(i.amount), "date": i.doc_date}
        for n, i in enumerate(found)
        if wanted in fold(i.invoice)
    ][:LIMIT]


def new_value(ledger: Ledger, company_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """A name typed in a subconto cell, added to its directory or the counterparty entered
    already taken (`application.journal.new_value`): as the cell keeps it."""
    kind, owner = body.get("kind"), body.get("owner")
    if type(kind) is not int or (owner is not None and type(owner) is not int):
        raise ValidationError(tr("Неверные данные формы"))
    made = add_typed_value(ledger, company_id, kind, str(body.get("name") or ""), owner)
    return {"id": made.id, "label": made.name, "added": made.added, "currency": None}
