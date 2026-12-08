"""ОСВ: the trial balance by accounts, with their subconto and currencies."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from modern_gl.application.books import COMMON, book_params, legs_cte
from modern_gl.domain.accounts import wrong_side
from modern_gl.infrastructure.db import Connection, Row
from modern_gl.reporting.report_common import (
    DOCS_CTE,
    CurrencyRow,
    Osv,
    OsvRow,
    Turnovers,
    fold_chart,
    read_accounts,
)
from modern_gl.reporting.reports.subconto import Key, Sums, add_up, name_subconto


def trial_balance(
    conn: Connection,
    company_id: int,
    date_from: date | str,
    date_to: date | str,
    layers: Sequence[str] = COMMON,
) -> Osv:
    """Оборотно-сальдовая ведомость.

    Active-passive accounts with subconto get an expanded balance (развёрнутое сальдо):
    debit and credit balances are netted per first subconto value, not across them,
    so receivables and payables of different counterparties do not cancel out.
    Group rows sum their children's columns.
    """
    params = book_params(conn, company_id, date_from, date_to, layers)
    accounts = read_accounts(conn, company_id)
    values, flags, by_value = _account_turnovers(accounts, _moves_by_account(conn, params))
    rows, total = _osv_rows(accounts, values, flags)
    in_currency = _currency_moves(conn, params)
    return Osv(
        rows=rows,
        total=total,
        subconto=name_subconto(
            conn, company_id, by_value, accounts, _currency_closing(accounts, in_currency)
        ),
        currency=_currency_turnovers(in_currency),
    )


def _moves_by_account(conn: Connection, params: dict) -> dict[int, list[Row]]:
    """Opening balance and turnovers of each account per its subconto values (sc1…sc3)."""
    raw = conn.execute(
        f"""
        WITH {DOCS_CTE}, {legs_cte("doc_date, account_id, sc1, sc2, sc3, dt, ct")}
        SELECT account_id, sc1, sc2, sc3,
               SUM(CASE WHEN doc_date <  :date_from THEN dt - ct ELSE 0 END) AS opening,
               SUM(CASE WHEN doc_date >= :date_from THEN dt ELSE 0 END)      AS dt,
               SUM(CASE WHEN doc_date >= :date_from THEN ct ELSE 0 END)      AS ct
        FROM legs GROUP BY account_id, sc1, sc2, sc3
        """,
        params,
    ).fetchall()
    per_account: dict[int, list[Row]] = defaultdict(list)
    for r in raw:
        per_account[r["account_id"]].append(r)
    return per_account


def _account_turnovers(
    accounts: dict[int, Row], per_account: dict[int, list[Row]]
) -> tuple[
    dict[int, Turnovers],
    dict[int, tuple[bool, bool]],
    dict[int, Sums],
]:
    """Each account's turnovers (expanded per first subconto for a two-sided account),
    whether its balance is on the wrong side, and its sums by every subconto it has (the
    rows of «Развернуть по субконто», D110)."""
    values: dict[int, Turnovers] = {}
    flags: dict[int, tuple[bool, bool]] = {}
    by_value: dict[int, Sums] = {}
    for account_id, parts in per_account.items():
        acc = accounts[account_id]
        levels = next((i - 1 for i in (1, 2, 3) if acc[f"sc{i}_kind_id"] is None), 3)
        sums: Sums = defaultdict(lambda: [0, 0, 0])
        for part in parts:
            add_up(sums, tuple(part[f"sc{n}"] for n in range(1, levels + 1)), part)
        if acc["two_sided"] and levels:
            t = Turnovers()
            for path, (opening, dt, ct) in sums.items():
                if len(path) == 1:
                    t.add(Turnovers.from_net(opening, dt, ct))
        else:
            t = Turnovers.from_net(
                sum(p["opening"] for p in parts),
                sum(p["dt"] for p in parts),
                sum(p["ct"] for p in parts),
            )
        values[account_id] = t
        check = (acc["account_class"], bool(acc["contra"]), bool(acc["two_sided"]))
        flags[account_id] = (
            wrong_side(*check, t.opening_dt - t.opening_ct),
            wrong_side(*check, t.closing_dt - t.closing_ct),
        )
        if levels:
            by_value[account_id] = sums
    return values, flags, by_value


def _osv_rows(
    accounts: dict[int, Row],
    values: dict[int, Turnovers],
    flags: dict[int, tuple[bool, bool]],
) -> tuple[list[OsvRow], Turnovers]:
    """The rows in the order of the chart, groups summing their children; silent
    accounts (and their silent subtrees) are left out."""

    def make(acc: Row, depth: int) -> OsvRow:
        row = OsvRow(
            account_id=acc["id"],
            code=acc["code"] or "",
            name=acc["name"],
            depth=depth,
            is_group=bool(acc["is_group"]),
        )
        own = values.get(acc["id"])
        if own is not None:
            row.add(own)
            row.opening_wrong, row.closing_wrong = flags[acc["id"]]
        return row

    rows, tops = fold_chart(accounts, make, lambda row: not row.is_zero())
    total = Turnovers()
    for top in tops:
        total.add(top)
    return rows, total


_CURRENCY_LEGS = "doc_date, account_id, currency_id, sc1, sc2, sc3, cur_dt, cur_ct"


def _currency_moves(conn: Connection, params: dict) -> list[Row]:
    """Opening and turnovers of currency accounts in each currency (in that currency, only
    sides on a currency account), per the subconto values of the side; by currency code."""
    return conn.execute(
        f"""
        WITH {DOCS_CTE},
        {legs_cte(_CURRENCY_LEGS, " AND p.currency_id IS NOT NULL")}
        SELECT m.account_id, m.currency_id, c.code, m.sc1, m.sc2, m.sc3,
               SUM(CASE WHEN doc_date <  :date_from THEN cur_dt - cur_ct ELSE 0 END) AS opening,
               SUM(CASE WHEN doc_date >= :date_from THEN cur_dt ELSE 0 END)      AS dt,
               SUM(CASE WHEN doc_date >= :date_from THEN cur_ct ELSE 0 END)      AS ct
        FROM legs m
        JOIN accounts a ON a.id = m.account_id
        JOIN currencies c ON c.id = m.currency_id
        WHERE a.currency <> 0
        GROUP BY m.account_id, m.currency_id, c.code, m.sc1, m.sc2, m.sc3 ORDER BY c.code
        """,
        params,
    ).fetchall()


def _currency_turnovers(raw: list[Row]) -> dict[int, list[CurrencyRow]]:
    """Turnovers of each currency account in each currency, by currency code."""
    sums: dict[tuple[int, int], CurrencyRow] = {}
    for r in raw:
        key = (r["account_id"], r["currency_id"])
        row = sums.setdefault(key, CurrencyRow(currency_id=r["currency_id"], code=r["code"]))
        row.add(Turnovers.from_net(r["opening"], r["dt"], r["ct"]))
    result: dict[int, list[CurrencyRow]] = defaultdict(list)
    for (account_id, _), row in sums.items():
        if not row.is_zero():
            result[account_id].append(row)
    return dict(result)


def _currency_closing(
    accounts: dict[int, Row], raw: list[Row]
) -> dict[int, dict[Key, dict[str, int]]]:
    """Net balance at the end in each currency, per subconto path of each account and per
    each row above it — the paths of «Развернуть по субконто» (as ОСВ по субконто)."""
    by_path: dict[tuple[int, Key, str], int] = defaultdict(int)
    for r in raw:
        acc = accounts[r["account_id"]]
        levels = next((i - 1 for i in (1, 2, 3) if acc[f"sc{i}_kind_id"] is None), 3)
        path = tuple(r[f"sc{n}"] for n in range(1, levels + 1))
        by_path[(r["account_id"], path, r["code"])] += r["opening"] + r["dt"] - r["ct"]
    found: dict[int, dict[Key, dict[str, int]]] = defaultdict(lambda: defaultdict(dict))
    for (account_id, path, code), net in by_path.items():
        for k in range(1, len(path) + 1) if net else ():
            amounts = found[account_id][path[:k]]
            amounts[code] = amounts.get(code, 0) + net
    return {
        account_id: {
            path: {c: n for c, n in amounts.items() if n} for path, amounts in paths.items()
        }
        for account_id, paths in found.items()
    }
