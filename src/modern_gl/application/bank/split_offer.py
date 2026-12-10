"""The split the program offers (D283): a line of the bank that names no e-qaimə, whose
amount is exactly what several unpaid e-qaimə of its counterparty come to. The import lays
such a payment out by the oldest ones (650.00 = MT…01 600.00 + 50.00 of MT…02); when
others fit to the kopeck (MT…02 400.00 + MT…03 250.00), they are more likely what was paid —
offered with one button. The oldest in a row first; else the fewest that fit."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations

from modern_gl.application.bank.entry_line import line_positions
from modern_gl.application.bank.operations import OUT, BankOperation
from modern_gl.application.bank.split import Part
from modern_gl.application.catalog import Catalog
from modern_gl.application.invoices import OpenInvoice
from modern_gl.application.invoices.free_money import unpaid_invoices

MOST = 12  # the unpaid e-qaimə looked through: more — a person decides


def fitting(unpaid: Sequence[OpenInvoice], amount: int) -> list[OpenInvoice] | None:
    """Two or more e-qaimə that come to `amount`: the oldest in a row, else the fewest."""
    found = sorted(unpaid, key=lambda i: (i.doc_date, i.invoice))[:MOST]
    total = 0
    for n, invoice in enumerate(found):
        total += invoice.amount
        if total == amount:
            return found[: n + 1] if n else None
        if total > amount:
            break
    for size in range(2, len(found) + 1):
        for chosen in combinations(found, size):
            if sum(i.amount for i in chosen) == amount:
                return list(chosen)
    return None


def offered_parts(cat: Catalog, op: BankOperation) -> tuple[Part, ...]:
    """The parts offered for the operation; () — nothing to offer: it pays what the bank
    named (posted with its e-qaimə), or it is laid out so already."""
    accounts = {x.account_id for x in op.lines}
    if op.counterparty_id is None or len(accounts) != 1:
        return ()
    account_id = next(iter(accounts))
    named = any(x.invoice for x in op.lines)
    if account_id is None or not cat.takes_invoice(account_id) or (named and op.status != "draft"):
        return ()
    amount = op.bank_amount if op.bank_amount is not None else op.total
    unpaid = unpaid_invoices(
        cat.conn,
        cat.company_id,
        op.counterparty_id,
        op.direction == OUT,
        op.doc_date,
        without=op.document_id,
    )
    chosen = fitting(unpaid, amount)
    if not chosen or [(i.invoice, i.amount) for i in chosen] == [
        (x.invoice, x.amount) for x in op.lines
    ]:
        return ()
    line = op.lines[0]
    at = line_positions(cat, cat.accounts[account_id])[0]
    analytics = line.subconto[at] if at is not None and at < len(line.subconto) else None
    return tuple(Part((account_id, None), analytics, i.invoice, i.amount) for i in chosen)
