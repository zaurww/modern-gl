"""A statement's line split into parts in the browser (D283): the parts it has
now — each as the typed line offers its account — and the parts saved. The rules are
`application.bank.split`; here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import Part, load_bank_operation, operation_of
from modern_gl.application.bank.entry_line import EntryAccount, line_positions
from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.domain.money import format_minor, to_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.line import account_item, form_id
from modern_gl.web.bank.places import place_of


def _money(amount: int) -> str:
    return format_minor(amount).replace(" ", "")


def _number(value: object) -> int:
    if type(value) is not int:
        raise ValueError(tr("Неверные данные формы"))
    return value


def parts(conn: Connection, company_id: int, key: str, number: int) -> dict[str, Any]:
    """The line №`number` of the bank account `key`: its total, way, counterparty and the
    parts it has now."""
    place = place_of(conn, company_id, key)
    op = load_bank_operation(conn, company_id, operation_of(conn, company_id, number))
    if (op.account_id, tuple(op.subconto)) != (place.account_id, tuple(place.subconto)):
        raise ValueError(tr("№{n} — не этого счёта", n=number))
    cat = Catalog(conn, company_id)
    shown = []
    for line in op.lines:
        info = cat.accounts.get(line.account_id) if line.account_id is not None else None
        if info is None:
            shown.append(
                {
                    "account": None,
                    "analytics": None,
                    "invoice": line.invoice,
                    "amount": _money(line.amount),
                    "memo": line.memo,
                }
            )
            continue
        bank = next(
            (
                v
                for v, k in zip(line.subconto, info.sc_kinds, strict=False)
                if v is not None and cat.kind_codes.get(k or 0) == "bank_account"
            ),
            None,
        )
        label = f"{info.short}  {cat.value(bank).name}" if bank is not None else info.label
        account = account_item(cat, EntryAccount((info.id, bank), label))
        at = line_positions(cat, info)[0] if bank is None else None
        value = line.subconto[at] if at is not None and at < len(line.subconto) else None
        shown.append(
            {
                "account": account,
                "analytics": None
                if value is None
                else {"id": value, "label": cat.value(value).name},
                "invoice": line.invoice,
                "amount": _money(line.amount),
                "memo": line.memo,
            }
        )
    total = op.bank_amount if op.bank_amount is not None else op.total
    party = op.counterparty_id
    return {
        "number": number,
        "date": op.doc_date,
        "direction": op.direction,
        "total": _money(total),
        "counterparty": None if party is None else {"id": party, "label": cat.value(party).name},
        "parts": shown,
    }


def split(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """The line's parts saved (one `Ledger` scenario); ValueError — what to fix."""
    number = _number(data.get("number"))
    parts(ledger.conn, company_id, key, number)  # the line is of this account
    sent = data.get("parts")
    if not isinstance(sent, list) or not sent:
        raise ValueError(tr("Нет ни одной части"))
    typed: list[Part] = []
    for p in sent:
        if not isinstance(p, dict):
            raise ValueError(tr("Неверные данные формы"))
        account = form_id(p.get("account"))
        typed.append(
            Part(
                account=None if account is None else (account, form_id(p.get("bank"))),
                analytics=form_id(p.get("analytics")),
                invoice=str(p.get("invoice") or ""),
                amount=to_minor(str(p.get("amount") or "0").strip() or "0"),
                memo=str(p.get("memo") or ""),
            )
        )
    operation = operation_of(ledger.conn, company_id, number)
    ledger.bank.split_bank_operation(company_id, operation, typed)
    return {"done": True}
