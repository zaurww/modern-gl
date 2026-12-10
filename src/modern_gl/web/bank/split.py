"""A line of the bank split into parts in the browser (D283): the parts it has now — each
as the typed line offers its account — and the parts saved; the same for a line of a file
being loaded, and the split the program offers. The rules are `application.bank.split`;
here only JSON."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from modern_gl.application.bank import Part, load_bank_operation, operation_of
from modern_gl.application.bank.entry_line import EntryAccount, line_positions
from modern_gl.application.bank.operations import BankOperation
from modern_gl.application.bank.words import kept_draft_text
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


def part_json(
    cat: Catalog, account_id: int | None, subconto: Sequence[int | None], part: Part
) -> dict[str, Any]:
    """A part as the page holds it: the account as the typed line offers it."""
    info = cat.accounts.get(account_id) if account_id is not None else None
    shown: dict[str, Any] = {
        "account": None,
        "analytics": None,
        "invoice": part.invoice,
        "amount": _money(part.amount),
        "memo": part.memo,
    }
    if info is None:
        return shown
    bank = next(
        (
            v
            for v, k in zip(subconto, info.sc_kinds, strict=False)
            if v is not None and cat.kind_codes.get(k or 0) == "bank_account"
        ),
        None,
    )
    label = f"{info.short}  {cat.value(bank).name}" if bank is not None else info.label
    shown["account"] = account_item(cat, EntryAccount((info.id, bank), label))
    value = part.analytics
    if value is None and bank is None:
        at = line_positions(cat, info)[0]
        value = subconto[at] if at is not None and at < len(subconto) else None
    if value is not None:
        shown["analytics"] = {"id": value, "label": cat.value(value).name}
    return shown


def operation_parts(cat: Catalog, op: BankOperation) -> dict[str, Any]:
    """The operation's total, way, day, counterparty and the parts it has now."""
    total = op.bank_amount if op.bank_amount is not None else op.total
    party = op.counterparty_id
    return {
        "date": op.doc_date,
        "direction": op.direction,
        "total": _money(total),
        "counterparty": None if party is None else {"id": party, "label": cat.value(party).name},
        "parts": [
            part_json(
                cat,
                x.account_id,
                x.subconto,
                Part(None, None, x.invoice, x.amount, x.memo),
            )
            for x in op.lines
        ],
    }


def offer_json(cat: Catalog, parts: Sequence[Part]) -> dict[str, Any]:
    """The split offered: in words — «1 000.00 = MT…01 600.00 + MT…02 400.00» — and its
    parts."""
    total = sum(p.amount for p in parts)
    said = " + ".join(f"{p.invoice} {format_minor(p.amount)}" for p in parts)
    return {
        "text": tr(
            "{total} — это {n} e-qaimə: {said}",
            total=format_minor(total),
            n=len(parts),
            said=said,
        ),
        "parts": [part_json(cat, p.account[0] if p.account else None, (), p) for p in parts],
    }


def parts(conn: Connection, company_id: int, key: str, number: int) -> dict[str, Any]:
    """The line №`number` of the bank account `key` (`operation_parts`)."""
    place = place_of(conn, company_id, key)
    op = load_bank_operation(conn, company_id, operation_of(conn, company_id, number))
    if (op.account_id, tuple(op.subconto)) != (place.account_id, tuple(place.subconto)):
        raise ValueError(tr("№{n} — не этого счёта", n=number))
    return {"number": number, **operation_parts(Catalog(conn, company_id), op)}


def sent_parts(sent: object) -> list[Part]:
    """The parts of a request: [{account, bank, analytics, invoice, amount, memo}]."""
    if not isinstance(sent, list) or not sent:
        raise ValueError(tr("Нет ни одной части"))
    typed: list[Part] = []
    for p in sent:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(p, dict):
            raise ValueError(tr("Неверные данные формы"))
        account = form_id(p.get("account"))  # pyright: ignore[reportUnknownMemberType]
        typed.append(
            Part(
                account=None if account is None else (account, form_id(p.get("bank"))),  # pyright: ignore[reportUnknownMemberType]
                analytics=form_id(p.get("analytics")),  # pyright: ignore[reportUnknownMemberType]
                invoice=str(p.get("invoice") or ""),  # pyright: ignore[reportUnknownMemberType]
                amount=to_minor(str(p.get("amount") or "0").strip() or "0"),  # pyright: ignore[reportUnknownMemberType]
                memo=str(p.get("memo") or ""),  # pyright: ignore[reportUnknownMemberType]
            )
        )
    return typed


def sent_splits(sent: object) -> dict[str, list[Part]]:
    """The lines of a file split before loading: {reference: parts}."""
    if sent is None:
        return {}
    if not isinstance(sent, dict):
        raise ValueError(tr("Неверные данные формы"))
    return {str(k): sent_parts(v) for k, v in sent.items()}  # pyright: ignore[reportUnknownVariableType]


def split(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """The line's parts saved (one `Ledger` scenario); ValueError — what to fix. `post` —
    a draft answered: posted with its parts, or `message` says why it is a draft still."""
    number = _number(data.get("number"))
    parts(ledger.conn, company_id, key, number)  # the line is of this account
    typed = sent_parts(data.get("parts"))
    operation = operation_of(ledger.conn, company_id, number)
    if data.get("post") is True:
        why = ledger.bank.answer_draft(company_id, operation, typed)
        return {"done": True, "message": kept_draft_text(why) if why else ""}
    ledger.bank.split_bank_operation(company_id, operation, typed)
    return {"done": True}
