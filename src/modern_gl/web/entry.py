"""Entering a journal document in the browser (D-new, a trial): the lists a cell offers, a
draft's lines with their ids, and saving through `Ledger` — the scenarios and checks of the
program, one transaction each. Nothing about accounting is decided here."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

from modern_gl.application.catalog import AccountInfo, Catalog, search
from modern_gl.application.ledger import Ledger, PostingInput
from modern_gl.application.queries import DocumentData, document_by_number, load_document
from modern_gl.assistant.companies import Companies
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr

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


def value_choices(cat: Catalog, kind: int, owner: int | None, text: str) -> list[dict[str, Any]]:
    """The elements of a directory a subconto cell offers (a contract — its owner's)."""
    by_label = {v.label: v for v in cat.values(kind, owner)}
    return [
        {"id": by_label[label].id, "label": by_label[label].name}
        for label in search(list(by_label), text)[:LIMIT]
    ]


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

    def side(account_id: int, values: tuple[int | None, ...]) -> dict[str, Any]:
        padded = [*values, *[None] * POSITIONS][:POSITIONS]
        return {
            "account": account_info(cat, cat.accounts[account_id]),
            "subconto": [
                None if v is None else {"id": v, "label": cat.value(v).name} for v in padded
            ],
        }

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
    if type(debit) is not int or type(credit) is not int:
        raise ValidationError(tr("строка {line}: укажите счета дебета и кредита", line=i))
    return PostingInput(
        debit,
        credit,
        str(line.get("amount") or "").replace(" ", "").replace(",", "."),
        _values(i, line.get("debit_subconto")),
        _values(i, line.get("credit_subconto")),
        str(line.get("memo") or ""),
    )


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
    return load_document(ledger.conn, company_id, doc_id).number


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
