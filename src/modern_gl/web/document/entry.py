"""Entering a journal document in the browser (D259): a draft's lines with their ids, and
saving through `Ledger` — the scenarios and checks of the program, one transaction each.
Nothing about accounting is decided here; what a cell offers — `web.cells`."""

from __future__ import annotations

from datetime import date
from functools import partial
from typing import Any

from modern_gl.application.catalog import AccountInfo, Catalog
from modern_gl.application.currencies import amount_at_rate
from modern_gl.application.journal.pasted import read_pasted
from modern_gl.application.journal.preview import PreviewPosting, gl_postings
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import (
    DocumentData,
    PostingData,
    document_by_number,
    is_opening_document,
    load_document,
)
from modern_gl.domain.errors import LedgerError, PeriodClosedError, ValidationError
from modern_gl.domain.money import format_minor
from modern_gl.domain.quantity import QUANTITY_SCALE, format_quantity
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import dry_run
from modern_gl.web.document.lines import counted, postings_of
from modern_gl.web.shared.cells import POSITIONS, currency, side
from modern_gl.web.shared.money import plain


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
    side_at = partial(side, cat)
    return {
        "lines": [
            {
                "debit": side_at(p.debit_account_id, p.debit_subconto),
                "credit": side_at(p.credit_account_id, p.credit_subconto),
                "amount": plain(p.amount),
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
        "currency": currency(cat, p.currency_id),
        "currency_amount": plain(p.currency_amount),
        "rate": "",
        "amount": "" if at_rate == p.amount else plain(p.amount),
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
    return side(cat, account.id, values)
