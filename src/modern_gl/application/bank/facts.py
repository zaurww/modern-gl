"""What the bank says is a fact (D-new): a line of a bank's statement — loaded from a file or
the portal, or typed by hand and found in one — keeps the amount by the bank
(`bank_operations.bank_amount`) and the way the money went. What it paid — the accounts,
the e-qaimə, the parts — is the user's; the parts of a posted operation add up to the
bank's amount. A line typed by hand and never found in a statement has no fact: the user
corrects it as before, and the bank's balance under the statement is its only check."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.bank.operations import IN, BankOperationInput
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, Row


def require_bank_fact(row: Row | None, data: BankOperationInput, post: bool) -> None:
    """Refuse what the bank did not say: `row` — the operation as stored (None — a new
    one), `data` — what is being saved. A draft may wait half laid out: it moves nothing."""
    stored = None if row is None else row["bank_amount"]
    if stored is not None and row is not None and data.direction != row["direction"]:
        raise ValidationError(
            tr("по банку это приход — направление строки банка не меняется")
            if row["direction"] == IN
            else tr("по банку это расход — направление строки банка не меняется")
        )
    fact = data.bank_amount if data.bank_amount is not None else stored
    if fact is None or not post or data.total == fact:
        return
    raise ValidationError(
        tr(
            "по банку {bank}, в операции {books} — сумма строки банка не меняется: "
            "разнесите по строкам всю сумму банка (разница {diff})",
            bank=format_minor(fact),
            books=format_minor(data.total),
            diff=format_minor(abs(fact - data.total)),
        )
    )


@dataclass(frozen=True)
class AmountDiffers:
    """A bank's line whose amount in the books is not the bank's."""

    document_id: int
    number: int
    doc_date: str
    bank_amount: int
    total: int


def amounts_that_differ(
    conn: Connection, company_id: int, account_id: int, value_id: int | None
) -> list[AmountDiffers]:
    """The operations of a bank account whose lines do not add up to the bank's amount:
    a draft left half laid out, a line changed before the amount was kept."""
    return [
        AmountDiffers(r["document_id"], r["number"], r["doc_date"], r["bank_amount"], r["total"])
        for r in conn.execute(
            "SELECT o.document_id, d.number, d.doc_date, o.bank_amount, "
            "COALESCE(SUM(l.amount), 0) AS total FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "LEFT JOIN bank_operation_lines l "
            "ON l.company_id = o.company_id AND l.operation_id = o.id "
            "WHERE o.company_id = ? AND o.account_id = ? AND COALESCE(o.sc1, 0) = ? "
            "AND o.bank_amount IS NOT NULL "
            "GROUP BY o.id, o.document_id, d.number, d.doc_date, o.bank_amount "
            "HAVING COALESCE(SUM(l.amount), 0) <> o.bank_amount "
            "ORDER BY d.doc_date, d.number",
            (company_id, account_id, value_id or 0),
        )
    ]
