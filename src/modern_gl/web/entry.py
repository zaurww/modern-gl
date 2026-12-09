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
from modern_gl.application.journal.pasted import read_pasted
from modern_gl.application.journal.preview import PreviewPosting, gl_postings
from modern_gl.application.ledger import Ledger, PostingInput
from modern_gl.application.queries import (
    DocumentData,
    document_by_number,
    load_document,
    past_postings,
    recent_subconto,
)
from modern_gl.application.quick_entry.last_time import last_time
from modern_gl.assistant.companies import Companies
from modern_gl.domain.errors import LedgerError, PeriodClosedError, ValidationError
from modern_gl.domain.money import format_minor, to_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import dry_run

LIMIT = 50  # a list shows the first matches; typing narrows it
POSITIONS = 3


def account_info(cat: Catalog, account: AccountInfo) -> dict[str, Any]:
    """An account as a cell shows it: its subconto positions, the owner of each (the
    counterparty whose contracts a contract cell lists)."""
    return {
        "id": account.id,
        "label": account.label,
        "short": account.short,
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
    return [{"id": v.id, "label": v.name} for v in found[:LIMIT]]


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
    """The form edits a draft of the journal with plain lines: one a module made is changed
    there; currency, e-qaimə, quantity and ƏDV deposit lines are not in this form yet —
    saving it would lose them."""
    plain = all(
        p.currency_id is None and not p.invoice and p.quantity is None and not p.pays_vat
        for p in doc.postings
    )
    return doc.status == "draft" and doc.made_by is None and plain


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

    side = partial(_side, cat)
    return {
        "number": doc.number,
        "date": doc.doc_date,
        "memo": doc.memo,
        "lines": [
            {
                "debit": side(p.debit_account_id, p.debit_subconto),
                "credit": side(p.credit_account_id, p.credit_subconto),
                "amount": format_minor(p.amount).replace(" ", ""),
                "memo": p.memo,
            }
            for p in doc.postings
        ],
    }


def postings_of(body: dict[str, Any]) -> list[PostingInput]:
    """The lines the form sent: account and element ids, the amount as text ("1200.50")."""
    lines = body.get("lines")
    if not isinstance(lines, list) or not lines:
        raise ValidationError(tr("нет проводок"))
    return [_posting(i, line) for i, line in enumerate(lines, start=1)]


def _posting(i: int, line: object) -> PostingInput:
    if not isinstance(line, dict):
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    debit, credit = line.get("debit"), line.get("credit")
    if type(debit) is not int:
        raise ValidationError(
            tr("строка {line}: не указан счёт дебета", line=i), line=i, cell="debit"
        )
    if type(credit) is not int:
        raise ValidationError(
            tr("строка {line}: не указан счёт кредита", line=i), line=i, cell="credit"
        )
    return PostingInput(
        debit,
        credit,
        _amount(i, line.get("amount")),
        _values(i, line.get("debit_subconto")),
        _values(i, line.get("credit_subconto")),
        str(line.get("memo") or ""),
    )


def _amount(i: int, typed: object) -> str:
    """The amount as typed ("1 200,50"), said wrong at its own cell."""
    text = str(typed or "").replace(" ", "").replace(",", ".")
    if not text:
        raise ValidationError(tr("строка {line}: не указана сумма", line=i), line=i, cell="amount")
    try:
        to_minor(text)
    except ValueError as e:
        raise ValidationError(
            tr("строка {line}: {error}", line=i, error=e), line=i, cell="amount"
        ) from e
    return text


def _values(i: int, values: object) -> list[int | None]:
    if values is None:
        return []
    if not isinstance(values, list) or len(values) > POSITIONS:
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    if any(v is not None and type(v) is not int for v in values):
        raise ValidationError(tr("строка {line}: неверные данные", line=i))
    return list(values)


def save(ledger: Ledger, company_id: int, body: dict[str, Any]) -> int:
    """The form saved: a new document or a draft's edits, kept as a draft or posted —
    one `Ledger` scenario each. Returns the document's number."""
    return load_document(ledger.conn, company_id, _write(ledger, company_id, body)).number


def check(ledger: Ledger, company_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """Would the form post, and the postings it would make (F7): posting itself, run and
    rolled back (`dry_run`) — the check and the posting cannot differ. When not, why and
    where: the line and the cell a form marks."""
    try:
        with dry_run(ledger.conn):
            postings = gl_postings(
                ledger.conn, company_id, _write(ledger, company_id, {**body, "action": "post"})
            )
    except PeriodClosedError as e:
        return {"ok": False, "problem": str(e), "line": None, "cell": "date"}
    except ValidationError as e:
        return {"ok": False, "problem": str(e), "line": e.line, "cell": e.cell}
    except (LedgerError, ValueError) as e:
        return {"ok": False, "problem": str(e), "line": None, "cell": None}
    return {"ok": True, "postings": [_shown(p) for p in postings]}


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
    postings = postings_of(body)
    post = body.get("action") == "post"
    number = body.get("number")
    if number is None:
        doc_id = (ledger.post_new if post else ledger.create_draft)(company_id, day, postings, memo)
    elif type(number) is int:
        doc = _document(Catalog(ledger.conn, company_id), number)
        if not editable(doc):
            raise ValidationError(tr("документ №{n} в браузере не изменить", n=number))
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
