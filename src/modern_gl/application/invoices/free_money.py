"""What a counterparty paid without a number, set against the unpaid list: a payment made
before its e-qaimə was known pays it, whatever was entered first — the order of entry
changes nothing (D206). A calculation, oldest first as the ƏDV module
lays the same money out (D185); no posting changes and a number stays what it was.

The free money is the counterparty's balance without a number on its settlement and
advance accounts: an unnumbered debt (an act) takes its money first. `open_invoices` keeps
the balance by number — what an advance offset and a number in a purpose read."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date

from modern_gl.application.books import COMMON, book_params, docs_cte
from modern_gl.application.invoices import (
    UNPAID,
    InvoiceRow,
    OpenInvoice,
    gathered_invoices,
    open_invoices,
    same_firm,
)
from modern_gl.application.invoices.counterparties import firm_of
from modern_gl.application.invoices.rules import invoice_accounts
from modern_gl.domain.accounts import ADVANCE_PAID, ADVANCE_RECEIVED
from modern_gl.infrastructure.db import Connection

_SIDES = {True: ("payable", ADVANCE_PAID), False: ("receivable", ADVANCE_RECEIVED)}


def _side_accounts(accounts: dict, payable: bool) -> dict[str, str]:
    """The accounts of a side for the queries: all of them, the advances, the debts."""
    debt, advance = _SIDES[payable]
    kinds = {i: a.account_type for i, a in accounts.items()}
    return {
        "sides": json.dumps([i for i, k in kinds.items() if k in (debt, advance)]),
        "advances": json.dumps([i for i, k in kinds.items() if k == advance]),
        "debts": json.dumps([i for i, k in kinds.items() if k == debt]),
    }


# Dt − Kt without a number on the accounts of the side, of the counterparty; `vat` — the
# part of it to or from a deposit. An advance offset carries the number of its e-qaimə, yet
# its advance side is no turnover of that e-qaimə (`rules.turnover_sides`, D287): it is counted
# here, or the advance it used up would pay a second time.
# The postings are found by their account and then each asked whether its document is in
# the book (`EXISTS`), not joined to the documents: a file without statistics yet (a year
# just loaded) had the join read every posting of the account for each document — 105 s on
# 100 000 postings instead of 0.03; nor `IN (SELECT id FROM docs)` — the list of every
# document of the book, made for each branch, 1.2 s on 50 000 documents.
_FREE_SQL = f"""
WITH {docs_cte()},
sides AS (SELECT value AS id FROM json_each(:sides)),
advances AS (SELECT value AS id FROM json_each(:advances)),
debts AS (SELECT value AS id FROM json_each(:debts)),
who AS (SELECT value AS id FROM json_each(:who)),
deposits AS (SELECT value AS id FROM json_each(:deposits)),
moved AS (
    SELECT p.document_id, p.amount AS money,
           CASE WHEN p.pays_vat = 1 OR p.credit_account_id IN (SELECT id FROM deposits)
                THEN p.amount ELSE 0 END AS vat
    FROM postings p
    WHERE p.company_id = :company_id
      AND p.document_id <> :without
      AND (p.invoice IS NULL OR (p.debit_account_id IN (SELECT id FROM advances)
                                 AND p.credit_account_id IN (SELECT id FROM debts)))
      AND p.debit_account_id IN (SELECT id FROM sides)
      AND (p.dt_sc1 IN (SELECT id FROM who) OR p.dt_sc2 IN (SELECT id FROM who)
           OR p.dt_sc3 IN (SELECT id FROM who))
    UNION ALL
    SELECT p.document_id, -p.amount AS money,
           CASE WHEN p.pays_vat = 1 OR p.debit_account_id IN (SELECT id FROM deposits)
                THEN -p.amount ELSE 0 END AS vat
    FROM postings p
    WHERE p.company_id = :company_id
      AND p.document_id <> :without
      AND (p.invoice IS NULL OR (p.credit_account_id IN (SELECT id FROM advances)
                                 AND p.debit_account_id IN (SELECT id FROM debts)))
      AND p.credit_account_id IN (SELECT id FROM sides)
      AND (p.ct_sc1 IN (SELECT id FROM who) OR p.ct_sc2 IN (SELECT id FROM who)
           OR p.ct_sc3 IN (SELECT id FROM who))
)
SELECT COALESCE(SUM(money), 0) AS money, COALESCE(SUM(vat), 0) AS vat FROM moved m
WHERE EXISTS (SELECT 1 FROM docs WHERE docs.id = m.document_id)"""


# Dt − Kt without a number on the accounts of a side, by account and subconto: every
# counterparty at once, for a report
_BY_ACCOUNT_SQL = f"""
WITH {docs_cte()},
sides AS (SELECT value AS id FROM json_each(:sides)),
advances AS (SELECT value AS id FROM json_each(:advances)),
debts AS (SELECT value AS id FROM json_each(:debts)),
moved AS (
    SELECT p.document_id, p.debit_account_id AS account_id,
           p.dt_sc1 AS sc1, p.dt_sc2 AS sc2, p.dt_sc3 AS sc3,
           p.amount AS money
    FROM postings p
    WHERE p.company_id = :company_id
      AND (p.invoice IS NULL OR (p.debit_account_id IN (SELECT id FROM advances)
                                 AND p.credit_account_id IN (SELECT id FROM debts)))
      AND p.debit_account_id IN (SELECT id FROM sides)
    UNION ALL
    SELECT p.document_id, p.credit_account_id AS account_id,
           p.ct_sc1 AS sc1, p.ct_sc2 AS sc2, p.ct_sc3 AS sc3,
           -p.amount AS money
    FROM postings p
    WHERE p.company_id = :company_id
      AND (p.invoice IS NULL OR (p.credit_account_id IN (SELECT id FROM advances)
                                 AND p.debit_account_id IN (SELECT id FROM debts)))
      AND p.credit_account_id IN (SELECT id FROM sides)
)
SELECT account_id, sc1, sc2, sc3, SUM(money) AS money FROM moved m
WHERE EXISTS (SELECT 1 FROM docs WHERE docs.id = m.document_id)
GROUP BY account_id, sc1, sc2, sc3"""


def free_money(
    conn: Connection,
    company_id: int,
    counterparty_id: int,
    payable: bool,
    on_date: date | str,
    layers: Sequence[str] = COMMON,
    without: int | None = None,
) -> tuple[int, int]:
    """(the money paid without a number and not owed back on anything without one, of it
    the ƏDV: to a deposit) at the end of the day; `without` — a document left out."""
    accounts = invoice_accounts(conn, company_id)
    sides = [i for i, a in accounts.items() if a.account_type in _SIDES[payable]]
    if not sides:
        return 0, 0
    parties, _ = same_firm(conn, company_id, counterparty_id)
    deposits = [i for i, a in accounts.items() if a.account_type == "vat_deposit"]
    row = conn.execute(
        _FREE_SQL,
        {
            **book_params(conn, company_id, on_date, on_date, layers),
            **_side_accounts(accounts, payable),
            "who": json.dumps(sorted(parties)),
            "deposits": json.dumps(deposits),
            "without": without or 0,
        },
    ).fetchone()
    way = 1 if payable else -1  # the sums are Dt − Kt: paid to a supplier, owed by a customer
    return max(way * row["money"], 0), max(way * row["vat"], 0)


def _free_by_firm(
    conn: Connection, company_id: int, payable: bool, params: dict, firms: dict[int, int]
) -> dict[int, int]:
    """What `free_money` gives, for every counterparty in one query, by firm."""
    accounts = invoice_accounts(conn, company_id)
    sides = [i for i, a in accounts.items() if a.account_type in _SIDES[payable]]
    if not sides:
        return {}
    found: dict[int, int] = {}
    way = 1 if payable else -1
    for r in conn.execute(_BY_ACCOUNT_SQL, {**params, **_side_accounts(accounts, payable)}):
        at = accounts[r["account_id"]].partner_at
        who: int | None = r[f"sc{at}"] if at else None
        if who is not None:
            firm = firms.get(who) or who
            found[firm] = found.get(firm, 0) + way * r["money"]
    return found


def mark_free_money(
    conn: Connection,
    company_id: int,
    rows: Iterable[InvoiceRow],
    on_date: date | str,
    layers: Sequence[str] = COMMON,
    unpaid: Iterable[InvoiceRow] | None = None,
) -> None:
    """Each e-qaimə of `rows` gets what the money without a number paid of it (`free`):
    over every unpaid one of the day, oldest first, whichever of them `rows` shows;
    `unpaid` — those of the day (`gathered_invoices` UNPAID), when the caller has them."""
    params = book_params(conn, company_id, on_date, on_date, layers)
    if unpaid is None:
        unpaid = gathered_invoices(conn, company_id, params, only=UNPAID).values()
    unpaid = [r for r in unpaid if r.kind == ""]
    if not unpaid:
        return
    firms = firm_of(conn, company_id)
    free = {way: _free_by_firm(conn, company_id, way, params, firms) for way in (True, False)}
    taken: dict[str, int] = {}
    for row in sorted(unpaid, key=lambda r: (r.doc_date, r.invoice)):
        who = row.counterparty_id
        if who is None:
            continue
        left = free[row.balance < 0]
        firm = firms.get(who, who)
        take = min(max(left.get(firm, 0), 0), abs(row.balance))
        if take:
            left[firm] -= take
            taken[row.invoice] = take
    for row in rows:
        if row.kind == "":
            row.free = taken.get(row.invoice, 0)


def lay_out(invoices: Sequence[OpenInvoice], money: int, vat: int) -> list[OpenInvoice]:
    """The list with the money taken off, oldest first; the ƏDV's money off their ƏDV.
    What is paid in full leaves the list."""
    found = []
    for invoice in invoices:
        take = min(invoice.amount, money)
        money -= take
        take_vat = min(invoice.vat, vat)
        vat -= take_vat
        left = invoice.amount - take
        if left > 0:
            found.append(replace(invoice, amount=left, vat=min(invoice.vat - take_vat, left)))
    return found


def unpaid_invoices(
    conn: Connection,
    company_id: int,
    counterparty_id: int,
    payable: bool,
    on_date: date | str,
    layers: Sequence[str] = COMMON,
    without: int | None = None,
) -> list[OpenInvoice]:
    """What is really unpaid on the day: `open_invoices` less the money without a number.
    `without` — the document being edited: a payment does not pay what it is to name."""
    found = open_invoices(conn, company_id, counterparty_id, payable, on_date, layers)
    money = free_money(conn, company_id, counterparty_id, payable, on_date, layers, without)
    return lay_out(found, *money)
