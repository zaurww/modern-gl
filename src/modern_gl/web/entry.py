"""Entering a journal document in the browser (D259, a trial): the lists a cell offers, a
draft's lines with their ids, and saving through `Ledger` — the scenarios and checks of the
program, one transaction each. Nothing about accounting is decided here."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from functools import partial
from typing import Any

from modern_gl.application.catalog import AccountInfo, Catalog, search
from modern_gl.application.currencies import amount_at_rate
from modern_gl.application.journal.new_value import add_typed_value
from modern_gl.application.journal.pasted import read_pasted
from modern_gl.application.journal.preview import PreviewPosting, gl_postings
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import (
    DocumentData,
    PostingData,
    document_by_number,
    is_opening_document,
    load_document,
    past_postings,
    recent_subconto,
)
from modern_gl.application.quick_entry.last_time import last_time
from modern_gl.assistant.companies import Companies
from modern_gl.domain.errors import LedgerError, PeriodClosedError, ValidationError
from modern_gl.domain.money import format_minor
from modern_gl.domain.quantity import QUANTITY_SCALE, format_quantity
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import dry_run
from modern_gl.web.entry_lines import POSITIONS, counted, postings_of

LIMIT = 50  # a list shows the first matches; typing narrows it


def account_info(cat: Catalog, account: AccountInfo) -> dict[str, Any]:
    """An account as a cell shows it: its subconto positions, the owner of each (the
    counterparty whose contracts a contract cell lists)."""
    return {
        "id": account.id,
        "label": account.label,
        "short": account.short,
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
        {"id": v.id, "label": v.name, "currency": _currency(cat, v.currency_id)}
        for v in found[:LIMIT]
    ]


def currency_choices(cat: Catalog, text: str) -> list[dict[str, Any]]:
    """The currencies a currency cell offers: by code or name."""
    by_label = {c.label: c for c in cat.active_currencies}
    return [
        {"id": by_label[label].id, "label": by_label[label].code}
        for label in search(list(by_label), text)[:LIMIT]
    ]


def _currency(cat: Catalog, currency_id: int | None) -> dict[str, Any] | None:
    """A currency as its cell keeps it (a USD bank account brings its own); None — manat."""
    if currency_id is None or currency_id not in cat.currencies:
        return None
    return {"id": currency_id, "label": cat.currencies[currency_id].code}


def recent_values(cat: Catalog, account: int, position: int) -> list[int]:
    """The elements an account's subconto position (1..3) had lately, newest first."""
    return recent_subconto(cat.conn, cat.company_id, account, position, limit=LIMIT)


def last_line(cat: Catalog, side: str, account: int, values: list[int | None]) -> dict[str, Any]:
    """«As the last time»: the other side and the memo of the latest posting with this side
    (`application.quick_entry.last_time`); {"found": False} — none."""
    past = last_time(past_postings(cat.conn, cat.company_id), side, account, values)
    if past is None:
        return {"found": False}
    other, elements = (
        (past.credit, past.credit_sc) if side == "debit" else (past.debit, past.debit_sc)
    )
    return {"found": True, "other": _side(cat, other, elements), "memo": past.memo}


def _side(cat: Catalog, account_id: int, values: Sequence[int | None]) -> dict[str, Any]:
    padded = [*values, *[None] * POSITIONS][:POSITIONS]
    return {
        "account": account_info(cat, cat.accounts[account_id]),
        "subconto": [None if v is None else {"id": v, "label": cat.value(v).name} for v in padded],
    }


def editable(doc: DocumentData) -> bool:
    """The form edits a document of the journal with plain lines — a draft, or a posted one
    of an open period in place (`DocumentData.editable`, D32): one a module made is changed
    there; a customs declaration's number (a warehouse receipt's) and ƏDV deposit lines are
    not in this form yet — saving would lose them."""
    plain = all(p.invoice_kind != "customs" and not p.pays_vat for p in doc.postings)
    return doc.editable and plain


def actions(cat: Catalog, doc: DocumentData) -> dict[str, bool]:
    """What «⋯» of a document offers: copy it, unpost it (D19), delete it — as `Ledger`
    allows (a module's document is changed in its place, a closed period only by storno)."""
    posted = doc.status == "posted"
    storno = doc.reversal_of is not None and not doc.closed and doc.made_by is None
    return {
        "copy": copyable(cat, doc),
        "unpost": posted and doc.editable,
        "delete": doc.editable or storno,
    }


def change(ledger: Ledger, company_id: int, what: str, body: dict[str, Any]) -> None:
    """«Отменить проведение» or «Удалить» of document №`number`, with the reason told —
    one `Ledger` scenario; the journal of actions keeps the full content (D19, D96)."""
    number = body.get("number")
    if type(number) is not int:
        raise ValidationError(tr("неверный номер документа"))
    doc = _document(Catalog(ledger.conn, company_id), number)
    reason = str(body.get("reason") or "")
    if what == "unpost":
        ledger.unpost(company_id, doc.id, reason)
    else:
        ledger.delete_document(company_id, doc.id, reason)


def load(cat: Catalog, number: int) -> DocumentData:
    """Document №`number` with its postings; NotFoundError — none."""
    return _document(cat, number)


def _document(cat: Catalog, number: int) -> DocumentData:
    return load_document(
        cat.conn, cat.company_id, document_by_number(cat.conn, cat.company_id, number)
    )


def draft_form(cat: Catalog, number: int) -> dict[str, Any] | None:
    """A draft as the form edits it: its lines with the ids and the labels shown; None —
    not for this form."""
    doc = _document(cat, number)
    if not editable(doc):
        return None
    return {
        "number": doc.number,
        "date": doc.doc_date,
        "memo": doc.memo,
        "posted": doc.status == "posted",  # saved by posting it again, in place
        **_lines_of(cat, doc),
    }


def copyable(cat: Catalog, doc: DocumentData) -> bool:
    """A document the form copies: the journal's own — a module's is copied in its place,
    the opening balances are entered once; an ƏDV deposit payment is the bank's."""
    return (
        doc.made_by is None
        and not is_opening_document(cat.conn, cat.company_id, doc.id)
        and not any(p.pays_vat for p in doc.postings)
    )


def copy_form(cat: Catalog, number: int) -> dict[str, Any]:
    """A new document with the lines of document №`number`, dated today; the e-qaimə
    numbers stay with the old one."""
    doc = _document(cat, number)
    if not copyable(cat, doc):
        raise ValidationError(tr("документ №{n} в браузере не скопировать", n=number))
    today = date.today().isoformat()
    copied = _lines_of(cat, doc)
    for line in copied["lines"]:
        line["invoice"] = ""  # a new operation is not the same e-qaimə
    return {"number": None, "date": today, "memo": doc.memo, **copied}


def _lines_of(cat: Catalog, doc: DocumentData) -> dict[str, Any]:
    side = partial(_side, cat)
    return {
        "lines": [
            {
                "debit": side(p.debit_account_id, p.debit_subconto),
                "credit": side(p.credit_account_id, p.credit_subconto),
                "amount": _plain(p.amount),
                "memo": p.memo,
                "invoice": p.invoice or "",
                **_in_currency(cat, doc.doc_date, p),
                "quantity": ""
                if p.quantity is None
                else format_quantity(p.quantity, QUANTITY_SCALE),
            }
            for p in doc.postings
        ]
    }


def _plain(minor: int) -> str:
    return format_minor(minor).replace(" ", "")


def _in_currency(cat: Catalog, day: str, p: PostingData) -> dict[str, Any]:
    """A currency line's cells; the manat amount at the day's rate is left to follow it
    (empty), one of its own stays."""
    if p.currency_id is None or p.currency_amount is None:
        return {"currency": None, "currency_amount": "", "rate": ""}
    try:
        at_rate = amount_at_rate(cat.conn, cat.company_id, p.currency_id, day, p.currency_amount)[0]
    except ValueError:
        at_rate = None
    return {
        "currency": _currency(cat, p.currency_id),
        "currency_amount": _plain(p.currency_amount),
        "rate": "",
        "amount": "" if at_rate == p.amount else _plain(p.amount),
    }


def save(ledger: Ledger, company_id: int, body: dict[str, Any]) -> int:
    """The form saved: a new document or a draft's edits, kept as a draft or posted —
    one `Ledger` scenario each. Returns the document's number."""
    return load_document(ledger.conn, company_id, _write(ledger, company_id, body)).number


def check(ledger: Ledger, company_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """Would the form post, and the postings it would make (F7): posting itself, run and
    rolled back (`dry_run`) — the check and the posting cannot differ. When not, why and
    where: the line and the cell a form marks."""
    lines = _counted(ledger, company_id, body)
    try:
        with dry_run(ledger.conn):
            postings = gl_postings(
                ledger.conn, company_id, _write(ledger, company_id, {**body, "action": "post"})
            )
    except PeriodClosedError as e:
        return {"ok": False, "problem": str(e), "line": None, "cell": "date", **lines}
    except ValidationError as e:
        return {"ok": False, "problem": str(e), "line": e.line, "cell": e.cell, **lines}
    except (LedgerError, ValueError) as e:
        return {"ok": False, "problem": str(e), "line": None, "cell": None, **lines}
    return {"ok": True, "postings": [_shown(p) for p in postings], **lines}


def _counted(ledger: Ledger, company_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """What was counted for the currency lines (`entry_lines.counted`), when the date and
    the lines can be read."""
    try:
        return {"lines": counted(ledger.conn, company_id, _day(body.get("date")), body)}
    except ValidationError:
        return {"lines": []}


def _shown(p: PreviewPosting) -> dict[str, Any]:
    return {
        "debit": {"account": p.debit, "name": p.debit_name, "subconto": list(p.debit_subconto)},
        "credit": {"account": p.credit, "name": p.credit_name, "subconto": list(p.credit_subconto)},
        "amount": format_minor(p.amount),
        "memo": p.memo,
    }


def _write(ledger: Ledger, company_id: int, body: dict[str, Any]) -> int:
    day = _day(body.get("date"))
    memo = str(body.get("memo") or "")
    postings = postings_of(ledger.conn, company_id, day, body)
    post = body.get("action") == "post"
    number = body.get("number")
    if number is None:
        doc_id = (ledger.post_new if post else ledger.create_draft)(company_id, day, postings, memo)
    elif type(number) is int:
        doc = _document(Catalog(ledger.conn, company_id), number)
        if not editable(doc):
            raise ValidationError(tr("документ №{n} в браузере не изменить", n=number))
        if doc.status == "posted" and not post:
            raise ValidationError(tr("проведённый документ №{n} сохраняется проведением", n=number))
        if doc.status == "posted":  # in place, as in 1C (D32): the old content is audited
            ledger.repost(company_id, doc.id, day, postings, memo, doc.layer)
        else:
            (ledger.update_and_post if post else ledger.update_draft)(
                company_id, doc.id, day, postings, memo, doc.layer
            )
        doc_id = doc.id
    else:
        raise ValidationError(tr("неверный номер документа"))
    return doc_id


def _day(text: object) -> str:
    try:
        return date.fromisoformat(str(text)).isoformat()
    except ValueError:
        raise ValidationError(tr("укажите дату документа")) from None


@contextmanager
def writing(companies: Companies, name: str) -> Iterator[tuple[Ledger, int]]:
    """The company file itself, briefly (as the assistant's drafts, D84): the program may
    have it open — SQLite lets both write in turn. The reports read their snapshot again."""
    conn, company_id = companies.workspace.open(companies.path(name), lock=False)
    try:
        yield Ledger(conn), company_id
    finally:
        conn.close()


def pasted(cat: Catalog, text: str) -> dict[str, Any]:
    """Lines pasted from Excel as the form keeps them, and why some cells stayed empty."""
    lines, errors = [], []
    for n, line in enumerate(read_pasted(cat, text), start=1):
        lines.append(
            {
                "debit": _side_of(cat, line.debit, line.debit_sc),
                "credit": _side_of(cat, line.credit, line.credit_sc),
                "amount": line.amount,
                "memo": line.memo,
            }
        )
        errors += [tr("строка {line}: {error}", line=n, error=e) for e in line.errors]
    return {"lines": lines, "errors": errors}


def _side_of(cat: Catalog, account: AccountInfo | None, values: list[int | None]) -> dict[str, Any]:
    if account is None:
        return {"account": None, "subconto": [None] * POSITIONS}
    return _side(cat, account.id, values)


def new_value(ledger: Ledger, company_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """A name typed in a subconto cell, added to its directory or the counterparty entered
    already taken (`application.journal.new_value`): as the cell keeps it."""
    kind, owner = body.get("kind"), body.get("owner")
    if type(kind) is not int or (owner is not None and type(owner) is not int):
        raise ValidationError(tr("Неверные данные формы"))
    made = add_typed_value(ledger, company_id, kind, str(body.get("name") or ""), owner)
    return {"id": made.id, "label": made.name, "added": made.added, "currency": None}
