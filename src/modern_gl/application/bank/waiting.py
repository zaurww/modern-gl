"""The drafts of the bank that wait for an e-qaimə (D300): a payment whose purpose names a
number the books do not have. Nothing a person can answer on the line — the e-qaimə are
not loaded yet; once they are, the draft is checked again (`recheck_waiting`)."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.bank.deposit_import import invoices_in
from modern_gl.application.bank.operations import CUSTOMER, SUPPLIER
from modern_gl.application.bank.places import BankPlace
from modern_gl.infrastructure.db import Connection


@dataclass(frozen=True)
class Waiting:
    lacking: int  # name an e-qaimə no posting of the books carries: load the e-qaimə
    came: int  # every number named is in the books now, the import's question still stands


def waiting_drafts(conn: Connection, company_id: int, place: BankPlace | None = None) -> Waiting:
    """The draft payments a file brought with a question, by what their numbers say now;
    `place` — of this bank account only."""
    memos = [
        r["memo"]
        for r in conn.execute(
            "SELECT d.memo FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = :c AND d.status = 'draft' AND o.kind IN (:s, :k) "
            "AND o.note <> '' "
            "AND (:a IS NULL OR (o.account_id = :a AND COALESCE(o.sc1, 0) = :v))",
            {
                "c": company_id,
                "s": SUPPLIER,
                "k": CUSTOMER,
                "a": place.account_id if place else None,
                "v": (place.value_id or 0) if place else 0,
            },
        )
    ]
    named = [numbers for numbers in map(invoices_in, memos) if numbers]
    if not named:
        return Waiting(0, 0)
    known = {
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT invoice FROM postings WHERE company_id = ? AND invoice <> ''",
            (company_id,),
        )
    }
    lacking = sum(1 for numbers in named if any(n not in known for n in numbers))
    return Waiting(lacking, len(named) - lacking)


def waiting_for_invoices(conn: Connection, company_id: int, place: BankPlace | None = None) -> int:
    """How many draft payments name an e-qaimə the books lack."""
    return waiting_drafts(conn, company_id, place).lacking
