"""The ƏDV deposit account reconciled with the portal in the browser (D118): once a
period is loaded, what the portal and the books say of it — the same, or what differs —
and the period marked reconciled, to be warned when either side changes later. The rules
are `application.bank.deposit_reconciliation`; here only JSON and the words."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank.deposit_import import DepositFetched
from modern_gl.application.bank.deposit_reconciliation import (
    BOOKS_ONLY,
    DIFFERENT,
    PORTAL_ONLY,
    SAME,
    DepositReconciliation,
    ReconciledRow,
    reconcile_deposit,
    reconciled_periods,
)
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.ledger import Ledger
from modern_gl.domain.dates import date_range, ru_date
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection

SHOWN = 50  # the rows that differ, the first ones: the rest are counted in the words


def verdict(seen: DepositReconciliation) -> str:
    """What the reconciliation found, in one line (the program's words)."""
    if seen.agreed:
        return tr("Всё совпадает: операции и остатки портала и программы одинаковы.")
    count = {state: 0 for state in (SAME, DIFFERENT, PORTAL_ONLY, BOOKS_ONLY)}
    for row in seen.rows:
        count[row.state] += 1
    text = tr(
        "Совпадает {same}, отличается {different}, только на портале {portal}, только в "
        "программе {books}",
        same=count[SAME],
        different=count[DIFFERENT],
        portal=count[PORTAL_ONLY],
        books=count[BOOKS_ONLY],
    )
    if seen.difference:
        text += tr("; остатки на конец расходятся на {diff} ₼", diff=format_minor(seen.difference))
    return text + "."


def _row(row: ReconciledRow) -> dict[str, Any]:
    op, line = row.op, row.line
    if row.state == PORTAL_ONLY:
        state = tr("только на портале — нет в программе")
    elif row.state == BOOKS_ONLY:
        state = tr("только в программе — нет на портале")
    else:
        state = row.note
    amount = op.net if op is not None else (line.money_in - line.money_out) if line else 0
    who = op.name if op is not None else (line.counterparty or line.memo) if line else ""
    return {
        "day": ru_date(row.day),
        "who": who,
        "amount": format_minor(amount).replace(" ", ""),
        "number": line.number if line is not None else None,
        "state": state,
    }


def _found(
    conn: Connection, company_id: int, place: BankPlace, fetched: DepositFetched
) -> DepositReconciliation:
    return reconcile_deposit(
        conn,
        company_id,
        place,
        fetched.operations,
        fetched.balance,
        fetched.date_from,
        fetched.date_to,
    )


def seen(
    conn: Connection, company_id: int, place: BankPlace, fetched: DepositFetched
) -> dict[str, Any]:
    """The period by the portal and the books: `agreed`, the words, the rows that differ;
    `marked` — reconciled already, with these very figures."""
    found = _found(conn, company_id, place, fetched)
    marked = any(
        (p.date_from, p.date_to, p.portal, p.books)
        == (found.date_from, found.date_to, found.portal, found.books)
        for p in reconciled_periods(conn, company_id, place)
    )
    return {
        "agreed": found.agreed,
        "marked": marked,
        "words": verdict(found),
        "rows": [_row(r) for r in found.rows if r.state != SAME][:SHOWN],
    }


def mark(
    ledger: Ledger, company_id: int, place: BankPlace, fetched: DepositFetched
) -> dict[str, Any]:
    """The period marked reconciled (one `Ledger` scenario) — only one that agrees."""
    found = _found(ledger.conn, company_id, place, fetched)
    if not found.agreed:
        raise ValueError(tr("Период не совпадает с порталом — сначала разберите расхождения"))
    ledger.bank.mark_deposit_reconciled(company_id, place, found)
    return {
        "done": True,
        "message": tr(
            "Период {period} отмечен сверенным: если потом на портале или в программе он "
            "изменится, здесь будет предупреждение.",
            period=date_range(found.date_from, found.date_to, "–"),
        ),
    }
