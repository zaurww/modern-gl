"""Карточка счёта and анализ счёта: an account's postings and its corresponding accounts."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date

from modern_gl.application.books import (
    COMMON,
    FROM,
    before_period,
    book_params,
    docs_cte,
    legs_cte,
)
from modern_gl.application.quantities import counted_accounts
from modern_gl.infrastructure.db import Connection, Row
from modern_gl.reporting.report_common import (
    _DOCS_CTE,
    AccountCard,
    CardLine,
    CorrRow,
    _accounts,
    _find_account,
    _subtree,
    name_documents,
)

_DOCS_COLUMNS = "d.id, d.doc_date, d.number, d.memo"


def account_card(
    conn: Connection,
    company_id: int,
    account: int | str,
    date_from: date | str,
    date_to: date | str,
    layers: Sequence[str] = COMMON,
    subconto: Sequence[int | None] = (),
    invoice: str | None = None,
) -> AccountCard:
    """Карточка счёта: opening balance, each movement with corr account, running balance.

    For a group account, movements of all its subaccounts are included. `subconto` —
    the card of one counterparty, or of one of its contracts: the values of the account's
    own side from the first subconto on (None = «не указано»). `invoice` — only the lines
    of that e-qaimə ("" — the lines without one; D110).
    """
    params = book_params(conn, company_id, date_from, date_to, layers)
    accounts = _accounts(conn, company_id)
    params["accounts"] = json.dumps(_subtree(accounts, _find_account(accounts, account)["id"]))
    for i, value in enumerate(subconto, 1):
        params[f"sc{i}"] = value
    params["invoice"] = invoice
    where = " AND {account} IN (SELECT value FROM json_each(:accounts))" + "".join(
        f" AND {{sc}}{i} = :sc{i}" if value is not None else f" AND {{sc}}{i} IS NULL"
        for i, value in enumerate(subconto, 1)
    )
    if invoice is not None:
        where += " AND COALESCE(p.invoice, '') = :invoice"
    card = AccountCard(opening=0)
    counted = set(json.loads(params["accounts"])) & counted_accounts(conn, company_id)
    quantity = 0  # how many before the period: run on, kept on a counted account
    for r in _card_opening(conn, before_period(params), where):
        card.opening += r["net"]
        quantity += r["q_net"]
        if r["currency"]:
            card.currency_opening[r["currency"]] = r["cur_net"]
    if counted:
        card.quantity_opening = quantity
    card.currency_closing = dict(card.currency_opening)
    for r in _card_rows(conn, params, where):
        line = _card_line(r, card.opening, quantity)
        if line.currency:
            net = line.currency_debit - line.currency_credit
            card.currency_closing[line.currency] = card.currency_closing.get(line.currency, 0) + net
        card.lines.append(line)
    name_documents(conn, company_id, card.lines)
    return card


# a card's line: the leg of a posting on the account, the currency only of a currency account
_CARD_LEGS = (
    "doc_date, number, document_id, memo, line_no, side, account_id, corr_id, dt, ct,"
    " currency_id, cur_dt, cur_ct, invoice, invoice_kind, q_dt, q_ct, sc1, sc2, sc3"
)
_OWN_CURRENCY = """
        own AS (
            SELECT legs.*, CASE WHEN a.currency <> 0 THEN legs.currency_id END AS cur_id,
                   COALESCE(CASE WHEN a.currency <> 0 THEN legs.cur_dt END, 0) AS c_dt,
                   COALESCE(CASE WHEN a.currency <> 0 THEN legs.cur_ct END, 0) AS c_ct
            FROM legs JOIN accounts a ON a.id = legs.account_id
        )"""


def _card_opening(conn: Connection, params: dict, where: str) -> list[Row]:
    """What the card's lines before the period add up to: in manat, in quantity, and in
    each currency (the rows without one under NULL)."""
    return conn.execute(
        f"""
        WITH {docs_cte(_DOCS_COLUMNS)}, {legs_cte(_CARD_LEGS, where)},{_OWN_CURRENCY}
        SELECT c.code AS currency, SUM(o.dt - o.ct) AS net,
               SUM(COALESCE(o.q_dt, 0) - COALESCE(o.q_ct, 0)) AS q_net,
               SUM(o.c_dt - o.c_ct) AS cur_net
        FROM own o LEFT JOIN currencies c ON c.id = o.cur_id
        GROUP BY c.code
        """,
        params,
    ).fetchall()


def _card_rows(conn: Connection, params: dict, where: str) -> list[Row]:
    """Each posting line of the accounts in the period, either side, with its corr
    account, the subconto of its own side and the balance run from the period's start;
    currency amounts only for currency accounts."""
    return conn.execute(
        f"""
        WITH {docs_cte(_DOCS_COLUMNS, start=FROM)}, {legs_cte(_CARD_LEGS, where)},{_OWN_CURRENCY},
        running AS (
            SELECT *, SUM(dt - ct) OVER (
                ORDER BY doc_date, number, line_no, side ROWS UNBOUNDED PRECEDING
            ) AS balance, SUM(COALESCE(q_dt, 0) - COALESCE(q_ct, 0)) OVER (
                ORDER BY doc_date, number, line_no, side ROWS UNBOUNDED PRECEDING
            ) AS q_balance
            FROM own
        )
        SELECT r.*, COALESCE(a.code, a.name) AS corr_code, c.code AS currency,
               v1.name AS sc1_name, v2.name AS sc2_name, v3.name AS sc3_name
        FROM running r JOIN accounts a ON a.id = r.corr_id
        LEFT JOIN currencies c ON c.id = r.cur_id
        LEFT JOIN subconto_values v1 ON v1.id = r.sc1
        LEFT JOIN subconto_values v2 ON v2.id = r.sc2
        LEFT JOIN subconto_values v3 ON v3.id = r.sc3
        ORDER BY r.doc_date, r.number, r.line_no, r.side
        """,
        params,
    ).fetchall()


def _card_line(r: Row, opening: int, quantity: int) -> CardLine:
    return CardLine(
        doc_date=r["doc_date"],
        number=r["number"],
        document_id=r["document_id"],
        memo=r["memo"],
        corr_code=r["corr_code"],
        corr_id=r["corr_id"],
        debit=r["dt"],
        credit=r["ct"],
        balance=opening + r["balance"],
        currency=r["currency"] or "",
        currency_debit=r["c_dt"],
        currency_credit=r["c_ct"],
        invoice=r["invoice"] or "",
        invoice_kind=r["invoice_kind"] or "",
        quantity_debit=r["q_dt"] or 0,
        quantity_credit=r["q_ct"] or 0,
        quantity_balance=quantity + r["q_balance"],
        subconto=tuple(
            name for name in (r["sc1_name"], r["sc2_name"], r["sc3_name"]) if name is not None
        ),
    )


def account_analysis(
    conn: Connection,
    company_id: int,
    account: int | str,
    date_from: date | str,
    date_to: date | str,
    layers: Sequence[str] = COMMON,
) -> list[CorrRow]:
    """Анализ счёта: period turnovers of the account broken down by corresponding account."""
    params = book_params(conn, company_id, date_from, date_to, layers)
    accounts = _accounts(conn, company_id)
    params["accounts"] = json.dumps(_subtree(accounts, _find_account(accounts, account)["id"]))
    raw = conn.execute(
        f"""
        WITH {_DOCS_CTE},
        moves AS (
            SELECT p.credit_account_id AS corr_id, p.amount AS dt, 0 AS ct
            FROM postings p CROSS JOIN docs
            WHERE docs.id = p.document_id AND p.company_id = :company_id
              AND docs.doc_date >= :date_from
              AND p.debit_account_id IN (SELECT value FROM json_each(:accounts))
            UNION ALL
            SELECT p.debit_account_id, 0, p.amount
            FROM postings p CROSS JOIN docs
            WHERE docs.id = p.document_id AND p.company_id = :company_id
              AND docs.doc_date >= :date_from
              AND p.credit_account_id IN (SELECT value FROM json_each(:accounts))
        )
        SELECT a.id, a.code, a.name, SUM(m.dt) AS dt, SUM(m.ct) AS ct
        FROM moves m JOIN accounts a ON a.id = m.corr_id
        GROUP BY a.id ORDER BY a.code IS NULL, a.code, a.name
        """,
        params,
    ).fetchall()
    return [
        CorrRow(
            corr_code=r["code"] or "",
            corr_name=r["name"],
            debit=r["dt"],
            credit=r["ct"],
            corr_id=r["id"],
        )
        for r in raw
    ]
