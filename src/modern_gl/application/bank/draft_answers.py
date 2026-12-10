"""What a person can answer to a draft of a statement with one press (2026-12-10, the
newcomer's walk): the import leaves a payment a draft with a question — «no e-qaimə named
and no debt — an advance?», «laid out over the old ones» — and the line itself offers the
answers: post it as it is (an advance, when no e-qaimə is named), or choose the e-qaimə
the money pays."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from modern_gl.application.bank.operations import CUSTOMER, SUPPLIER, load_bank_operations
from modern_gl.application.catalog import Catalog
from modern_gl.application.common import batches
from modern_gl.infrastructure.db import Connection


@dataclass(frozen=True)
class DraftAnswer:
    # posted as it is, the money is an advance: a partner's payment that names no e-qaimə
    advance: bool
    # an e-qaimə can be chosen: the counterparty is known, a line is on a partner's account
    invoices: bool


def draft_answers(
    conn: Connection, company_id: int, document_ids: Sequence[int]
) -> dict[int, DraftAnswer]:
    """The answers of the draft bank operations among the documents, by document; a
    document that is not a bank operation (a conversion) is left out."""
    operations: dict[int, int] = {}
    for part in batches(list(document_ids)):
        marks = ", ".join("?" * len(part))
        for row in conn.execute(
            "SELECT id, document_id FROM bank_operations "
            f"WHERE company_id = ? AND document_id IN ({marks})",
            (company_id, *part),
        ):
            operations[row["id"]] = row["document_id"]
    if not operations:
        return {}
    cat = Catalog(conn, company_id)
    answers = {}
    for op in load_bank_operations(conn, company_id, list(operations)).values():
        if op.status != "draft":
            continue
        partner = op.counterparty_id is not None and any(
            cat.takes_invoice(x.account_id) for x in op.lines
        )
        named = any(x.invoice for x in op.lines)
        answers[operations[op.id]] = DraftAnswer(
            advance=partner and op.kind in (SUPPLIER, CUSTOMER) and not named,
            invoices=partner,
        )
    return answers
