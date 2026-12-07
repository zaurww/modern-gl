"""The bank's lines the user deleted (D-new): each stays in the statement of its day —
no operation, no postings, the bank's amount — until it is restored or marked a duplicate
(the bank's file had the line twice). A line typed by hand leaves nothing behind."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.bank.operations import IN
from modern_gl.application.bank.places import BankPlace
from modern_gl.infrastructure.db import Connection


@dataclass(frozen=True)
class RemovedLine:
    id: int
    doc_date: str
    number: int  # of the document it was
    direction: str
    amount: int  # by the bank
    reference: str
    kind: str
    party: str
    memo: str
    duplicate: bool

    @property
    def money_in(self) -> int:
        return self.amount if self.direction == IN else 0

    @property
    def money_out(self) -> int:
        return 0 if self.direction == IN else self.amount


def removed_lines(
    conn: Connection, company_id: int, place: BankPlace, date_from: str, date_to: str
) -> list[RemovedLine]:
    """The removed lines of a bank account in the period, by day and number."""
    return [
        RemovedLine(
            r["id"],
            r["doc_date"],
            r["number"],
            r["direction"],
            r["amount"],
            r["reference"],
            r["kind"],
            r["party"],
            r["memo"],
            bool(r["is_duplicate"]),
        )
        for r in conn.execute(
            "SELECT * FROM bank_operation_removals WHERE company_id = ? AND account_id = ? "
            "AND COALESCE(value_id, 0) = ? AND doc_date BETWEEN ? AND ? "
            "ORDER BY doc_date, number, id",
            (company_id, place.account_id, place.value_id or 0, date_from, date_to),
        )
    ]
