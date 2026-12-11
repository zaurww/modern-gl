"""A bank statement's line typed in the browser (D78, D270): what the line offers — the
accounts (with the company's other bank accounts for a transfer), «as last time», the
unpaid e-qaimə of the counterparty — and the line posted as a bank operation. The rules
are `application.bank.entry_line`, the same as the program's line; here only JSON."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from modern_gl.application.bank.entry_line import (
    EntryAccount,
    TypedLine,
    as_last_time,
    entry_accounts,
    guessed_direction,
    line_positions,
    typed_operation,
)
from modern_gl.application.bank.operations import IN, OUT
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.split import document_of
from modern_gl.application.catalog import Catalog, search
from modern_gl.application.invoices import OpenInvoice
from modern_gl.application.invoices.free_money import unpaid_invoices
from modern_gl.application.ledger import Ledger
from modern_gl.domain.errors import NotFoundError
from modern_gl.domain.money import format_minor, to_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import place_of
from modern_gl.web.shared.cells import account_group

LIMIT = 50
NO_PLACE = "new"  # the key the accounts are listed by while the company has no bank account


def counterparty_kind(cat: Catalog) -> int | None:
    return next((k for k, code in cat.kind_codes.items() if code == "counterparty"), None)


def entry_frame(cat: Catalog) -> dict[str, Any]:
    """What the statement's page needs to type a line: the counterparty directory."""
    kind = counterparty_kind(cat)
    return {"counterpartyKind": kind, "counterpartyName": cat.kinds.get(kind or 0, "")}


def account_item(cat: Catalog, a: EntryAccount) -> dict[str, Any]:
    """An account of the line and what it brings: the analytics cell, e-qaimə, the way
    money usually goes. `id` — the account, or minus the bank of a transfer."""
    account_id, bank = a.key
    info = cat.accounts[account_id]
    analytics = line_positions(cat, info)[0] if bank is None else None
    kind = info.sc_kinds[analytics] if analytics is not None else None
    return {
        "id": account_id if bank is None else -bank,
        "account": account_id,
        "bank": bank,
        "label": info.name if bank is None else a.label,  # D276: by name, not number
        "group": account_group(cat, info) if bank is None else "",
        "analytics": None
        if kind is None
        else {
            "kind": kind,
            "name": cat.kinds.get(kind, ""),
            "optional": analytics in info.sc_optional,
        },
        "invoice": bank is None and cat.takes_invoice(account_id),
        "direction": guessed_direction(info),
    }


def accounts(cat: Catalog, place: BankPlace | None, text: str) -> list[dict[str, Any]]:
    """The accounts matching the text, the first ones; the company's other bank accounts
    that match — always (the list of accounts is long)."""
    offered = entry_accounts(cat, place)
    by_label = {a.label: a for a in offered}
    found = [by_label[label] for label in search(list(by_label), text)]
    plain = [a for a in found if a.key[1] is None][:LIMIT]
    banks = [a for a in found if a.key[1] is not None]
    return [account_item(cat, a) for a in plain + banks]


def last_time(cat: Catalog, place: BankPlace, counterparty_id: int) -> dict[str, Any] | None:
    """The account and analytics of this counterparty's money last time; None — none."""
    found = as_last_time(cat, counterparty_id)
    if found is None:
        return None
    account_id, subconto = found
    account = next(a for a in entry_accounts(cat, place) if a.key == (account_id, None))
    shown = account_item(cat, account)
    analytics = line_positions(cat, cat.accounts[account_id])[0]
    value = subconto[analytics] if analytics is not None and analytics < len(subconto) else None
    known = cat.value(value) if value is not None else None
    return {
        "account": shown,
        "analytics": None if known is None else {"id": known.id, "label": known.name},
    }


def invoices(
    cat: Catalog,
    counterparty_id: int,
    account_id: int,
    day: str,
    text: str,
    without: int | None = None,
) -> list[dict[str, Any]]:
    """The counterparty's unpaid e-qaimə on the day: owed to it, or by it. `without` — the
    document being split: its own money without a number does not pay them."""
    return [
        {
            "id": n,
            "label": i.invoice,
            "date": i.doc_date,
            "amount": format_minor(i.amount).replace(" ", ""),
        }
        for n, i in enumerate(_unpaid(cat, counterparty_id, account_id, day, without))
        if text.strip().lower() in i.invoice.lower()
    ][:LIMIT]


def _unpaid(
    cat: Catalog, counterparty_id: int | None, account_id: int, day: str, without: int | None = None
) -> list[OpenInvoice]:
    info = cat.accounts.get(account_id)
    if counterparty_id is None or info is None or not cat.takes_invoice(account_id):
        return []
    payable = guessed_direction(info) == OUT
    return unpaid_invoices(
        cat.conn, cat.company_id, counterparty_id, payable, date.fromisoformat(day), without=without
    )


def form_id(value: object) -> int | None:
    if value is None or value == "":
        return None
    if type(value) is not int:
        raise ValueError(tr("Неверные данные формы"))
    return value


def _amount(data: Mapping[str, Any]) -> tuple[int, str]:
    """(amount, direction): one of the two columns."""
    money_in = str(data.get("in") or "").strip()
    money_out = str(data.get("out") or "").strip()
    if money_in and money_out:
        raise ValueError(tr("Сумма — либо в приходе, либо в расходе, не в обоих"))
    if not money_in and not money_out:
        raise ValueError(tr("Впишите сумму"))
    return (to_minor(money_in), IN) if money_in else (to_minor(money_out), OUT)


def post_line(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """The line posted (one `Ledger` scenario); ValueError — what to fix."""
    place = place_of(ledger.conn, company_id, key)
    cat = Catalog(ledger.conn, company_id)
    day, start, end = (str(data.get(k) or "") for k in ("date", "from", "to"))
    try:
        date.fromisoformat(day)
    except ValueError as e:
        raise ValueError(tr("Неверная дата")) from e
    if start and end and not start <= day <= end:
        raise ValueError(tr("Дата — в пределах выписки"))
    account = form_id(data.get("account"))
    counterparty = form_id(data.get("counterparty"))
    amount, direction = _amount(data)
    typed = str(data.get("invoice") or "").strip()
    line = TypedLine(
        day=day,
        counterparty_id=counterparty,
        account=None if account is None else (account, form_id(data.get("bank"))),
        analytics=form_id(data.get("analytics")),
        invoice=typed,
        invoices=(),
        amount=amount,
        direction=direction,
        memo=str(data.get("memo") or ""),
    )
    unpaid = _unpaid(cat, counterparty, account, day) if account is not None and typed else []
    operation = typed_operation(ledger, cat, place, line, unpaid)
    ledger.bank.save_bank_operation(company_id, operation, post=True, checked=True)
    return {"done": True}


def lists(
    conn: Connection, company_id: int, key: str, what: str, query: Mapping[str, str]
) -> dict[str, Any]:
    """`bank/<key>/accounts?q=`, `…/last?counterparty=`,
    `…/invoices?counterparty=&account=&date=&q=`. The accounts are listed for a company
    without a bank account too (`NO_PLACE`: its first statement is being loaded)."""
    place = None if key == NO_PLACE and what == "accounts" else place_of(conn, company_id, key)
    cat = Catalog(conn, company_id)
    numbers = {k: query.get(k, "") for k in ("counterparty", "account", "number")}
    if not all(v.isdecimal() for v in numbers.values() if v):
        raise ValueError(tr("Неверный запрос списка"))
    counterparty = int(numbers["counterparty"]) if numbers["counterparty"] else None
    if what == "accounts":
        return {"items": accounts(cat, place, query.get("q", ""))}
    if place is None:
        raise NotFoundError(tr("Такого банковского счёта нет"))
    if what == "last" and counterparty is not None:
        return {"last": last_time(cat, place, counterparty)}
    if what == "invoices" and counterparty is not None and numbers["account"]:
        day = query.get("date", "")
        try:
            date.fromisoformat(day)
        except ValueError as e:
            raise ValueError(tr("Неверный запрос списка")) from e
        number = int(numbers["number"]) if numbers["number"] else None
        without = None if number is None else document_of(conn, company_id, number)
        account = int(numbers["account"])
        found = invoices(cat, counterparty, account, day, query.get("q", ""), without)
        return {"items": found}
    raise ValueError(tr("Неверный запрос списка"))
