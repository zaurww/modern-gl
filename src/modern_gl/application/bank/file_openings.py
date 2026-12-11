"""Opening balances from the bank's statements (D247): whoever starts —
a new company, a past year restored, books kept elsewhere till now — the first statement
of an account says what was on it when the books here begin. The day the books begin is
the date of the opening balances; there is none yet — the first day of the files loaded.

An account is offered its balance only when its file starts on that day and the books
have nothing on it before: an account with a history in the books has no opening to
take, and a file of a later month says nothing about the start."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from modern_gl.application.bank.files import BankFile
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.statement import place_balance, statement
from modern_gl.application.bank.statements import bank_statements
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.queries import PostingData, load_document, opening_document
from modern_gl.domain.quantity import from_quantity
from modern_gl.infrastructure.db import Connection


@dataclass(frozen=True)
class FileOpening:
    """An account's balance at the start, as its statement opens: in its currency."""

    place: BankPlace
    amount: int


@dataclass(frozen=True)
class FileOpenings:
    start: str  # the day the books begin (ISO): the opening balances are at its start
    lines: tuple[FileOpening, ...]

    @property
    def day_before(self) -> str:
        """The date of the opening balances' document (and of a currency's rate)."""
        return (date.fromisoformat(self.start) - timedelta(days=1)).isoformat()


def file_openings(
    conn: Connection, company_id: int, files: Sequence[BankFile], places: Mapping[str, BankPlace]
) -> FileOpenings | None:
    """The balances the files give the start of the books; None — nothing to take."""
    placed = [(f, places[f.iban]) for f in files if f.iban in places]
    placed = [(f, p) for f, p in placed if not p.is_cash]
    if not placed:
        return None
    marker = opening_document(conn, company_id)
    start = marker.effective_date if marker else min(f.date_from for f, _ in placed)
    before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    lines: list[FileOpening] = []
    for file, place in sorted(placed, key=lambda fp: fp[0].date_from):
        if file.date_from != start or not file.opening:
            continue
        if any(line.place == place for line in lines):
            continue
        if place_balance(conn, company_id, place, before):
            continue  # the books have it already, or a history of their own
        lines.append(FileOpening(place, file.opening))
    return FileOpenings(start, tuple(lines)) if lines else None


def posting_input(p: PostingData) -> PostingInput:
    """A posting of a document as it would be typed again (amounts in manat, not qəpik)."""
    return PostingInput(
        p.debit_account_id,
        p.credit_account_id,
        Decimal(p.amount).scaleb(-2),
        p.debit_subconto,
        p.credit_subconto,
        p.memo,
        p.currency_id,
        None if p.currency_amount is None else Decimal(p.currency_amount).scaleb(-2),
        p.invoice,
        p.invoice_kind,
        p.pays_vat,
        None if p.quantity is None else from_quantity(p.quantity),
    )


def statement_openings(conn: Connection, company_id: int, place: BankPlace) -> FileOpenings | None:
    """The opening balance the account's first statement says (2026-12-10: a statement of
    2026 loaded, no balance entered — «fərq» and nothing to do about it): the bank's balance
    at the end of the first statement less what moved in it, posted and drafts. Offered
    only as files are (D247): the books have nothing on the account before, the statement
    starts the books (the opening balances' day, when there are any: nothing moved on the
    account between them); None — nothing to take."""
    found = bank_statements(conn, company_id, place)
    first = found[0] if found else None
    if first is None or first.bank_closing is None or place.is_cash:
        return None
    marker = opening_document(conn, company_id)
    start = marker.effective_date if marker else first.date_from  # one start for the books
    if start > first.date_from:
        return None  # the statement is older than the books: a history, not a start
    if first.opening or place_balance(conn, company_id, place, _before(first.date_from)):
        return None
    drafts = statement(conn, company_id, place, first.date_from, first.date_to).lines
    moved = sum(x.money_in - x.money_out for x in drafts if x.status == "draft")
    amount = first.bank_closing - (first.money_in - first.money_out) - moved
    if amount == 0:
        return None
    return FileOpenings(start, (FileOpening(place, amount),))


def opening_of(conn: Connection, company_id: int, place: BankPlace) -> int:
    """The balance the opening balances give the account, in its currency; 0 — none."""
    marker = opening_document(conn, company_id)
    if marker is None:
        return 0
    total = 0
    for p in load_document(conn, company_id, marker.document_id).postings:
        money = p.amount if place.currency_id is None else p.currency_amount or 0
        if (p.debit_account_id, p.debit_subconto[0]) == place.key:
            total += money
        elif (p.credit_account_id, p.credit_subconto[0]) == place.key:
            total -= money
    return total


def _before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()
