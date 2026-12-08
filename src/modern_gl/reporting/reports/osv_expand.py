"""Развороты ОСВ по месту (D190): the figures of one account — or of one
row under it — split by a subconto, by the corresponding accounts or by the months of
the period, as «Интерактивная ОСВ» for 1C 7.7 does it.

A row under an account is named by its steps: `(("sc1", 7), ("corr", 12))` — the
counterparty 7, its postings with the account 12. Each step narrows the moves (a subconto
value — only that value, a corr account — only the postings with it, a month — only that
month, the balance at its start) and the next kind splits what is left.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from modern_gl.application.books import COMMON, book_params, legs_cte
from modern_gl.application.catalog import AccountInfo, Catalog
from modern_gl.domain.dates import month_days, month_name
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, Row
from modern_gl.reporting.report_common import (
    DOCS_CTE,
    Turnovers,
    read_accounts,
    subtree,
)
from modern_gl.reporting.reports.subconto import value_names

# a kind of a split: a subconto position, the corresponding accounts, the months
SUBCONTO_KINDS = ("sc1", "sc2", "sc3")
CORR, MONTH = "corr", "month"
KINDS = (*SUBCONTO_KINDS, CORR, MONTH)

# (kind, value): a subconto value id (None — «не указано»), a corr account id, "YYYY-MM"
Step = tuple[str, int | str | None]


@dataclass
class ExpandRow(Turnovers):
    """One row of a split: the value it stands for and its name."""

    kind: str = ""
    value: int | str | None = None
    name: str = ""
    code: str = ""  # a corr account's code


def expand_rows(
    conn: Connection,
    company_id: int,
    account: int,
    date_from: date | str,
    date_to: date | str,
    layers: Sequence[str] = COMMON,
    steps: Sequence[Step] = (),
    by: str = "sc1",
) -> list[ExpandRow]:
    """The rows under one account (or under the row of its `steps`) split `by` a kind."""
    return expand_many(conn, company_id, [account], date_from, date_to, layers, steps, by)[account]


def expand_many(
    conn: Connection,
    company_id: int,
    accounts: Sequence[int],
    date_from: date | str,
    date_to: date | str,
    layers: Sequence[str] = COMMON,
    steps: Sequence[Step] = (),
    by: str = "sc1",
) -> dict[int, list[ExpandRow]]:
    """The same for several accounts in one query: account id -> its rows. A group
    account sums the rows of its subaccounts (a value's figures across them).
    Rows of a corr account split carry turnovers only: a balance «with an account» means
    nothing. A silent row (nothing at all) is left out."""
    if by not in KINDS:
        raise ValidationError(tr("неизвестный вид разворота: {kind}", kind=by))
    params = book_params(conn, company_id, date_from, date_to, layers)
    _narrow_to_months(params, steps)
    chart = read_accounts(conn, company_id)
    subtrees = {a: subtree(chart, a) for a in accounts}
    params["accounts"] = json.dumps(sorted({a for tree in subtrees.values() for a in tree}))
    raw = _sums(conn, params, steps, by)
    turnovers_only = by == CORR or any(kind == CORR for kind, _ in steps)
    names = _names(conn, company_id, chart, raw, by)
    result: dict[int, list[ExpandRow]] = {}
    for account, tree in subtrees.items():
        sums: dict[int | str | None, list[int]] = defaultdict(lambda: [0, 0, 0])
        for r in raw:
            if r["account_id"] in tree:
                total = sums[r["value"]]
                total[0] += r["opening"]
                total[1] += r["dt"]
                total[2] += r["ct"]
        if by == MONTH:
            rows = _month_rows(sums, params["date_from"], params["date_to"])
        else:
            rows = [_row(by, value, names, *figures) for value, figures in sums.items()]
            rows.sort(key=lambda r: (r.value is not None, r.code, r.name.casefold()))
        if turnovers_only:
            for row in rows:
                row.opening_dt = row.opening_ct = row.closing_dt = row.closing_ct = 0
        result[account] = [r for r in rows if not r.is_zero()]
    return result


def _narrow_to_months(params: dict, steps: Sequence[Step]) -> None:
    """A month step: the period is that month (cut to the report's own period)."""
    for kind, value in steps:
        if kind == MONTH:
            first, last = month_days(int(str(value)[:4]), int(str(value)[5:7]))
            params["date_from"] = max(params["date_from"], first.isoformat())
            params["date_to"] = min(params["date_to"], last.isoformat())
            if params["date_from"] > params["date_to"]:
                raise ValidationError(tr("месяц {month} вне периода", month=value))


_LEGS = "doc_date, account_id, sc1, sc2, sc3, corr_id, dt, ct"
_OF_ACCOUNTS = " AND {account} IN (SELECT value FROM json_each(:accounts))"


def _sums(conn: Connection, params: dict, steps: Sequence[Step], by: str) -> list[Row]:
    """Opening (before the period) and turnovers per account and per value of `by`,
    among the moves the steps leave."""
    where = []
    for n, (kind, value) in enumerate(steps):
        if kind in SUBCONTO_KINDS:
            if value is None:
                where.append(f"AND m.{kind} IS NULL")
            else:
                where.append(f"AND m.{kind} = :step{n}")
                params[f"step{n}"] = value
        elif kind == CORR:
            where.append(f"AND m.corr_id = :step{n}")
            params[f"step{n}"] = value
    key = {CORR: "m.corr_id", MONTH: "substr(m.doc_date, 1, 7)"}.get(by, f"m.{by}")
    return conn.execute(
        f"""
        WITH {DOCS_CTE}, {legs_cte(_LEGS, _OF_ACCOUNTS)}
        SELECT m.account_id, {key} AS value,
               SUM(CASE WHEN m.doc_date <  :date_from THEN m.dt - m.ct ELSE 0 END) AS opening,
               SUM(CASE WHEN m.doc_date >= :date_from THEN m.dt ELSE 0 END)        AS dt,
               SUM(CASE WHEN m.doc_date >= :date_from THEN m.ct ELSE 0 END)        AS ct
        FROM legs m
        WHERE 1 = 1 {" ".join(where)}
        GROUP BY m.account_id, {key}
        """,
        params,
    ).fetchall()


def _names(
    conn: Connection, company_id: int, chart: dict[int, Row], raw: list[Row], by: str
) -> dict[int | str | None, tuple[str, str]]:
    """value -> (code, name) of what a row stands for."""
    if by == CORR:
        return {
            a["id"]: (a["code"] or "", a["name"])
            for a in chart.values()
            if a["id"] in {r["value"] for r in raw}
        }
    if by == MONTH:
        return {}
    values = value_names(conn, company_id, {r["value"] for r in raw})
    return {v: ("", name) for v, name in values.items()}


def _row(
    by: str,
    value: int | str | None,
    names: dict[int | str | None, tuple[str, str]],
    opening: int,
    dt: int,
    ct: int,
) -> ExpandRow:
    code, name = names.get(value, ("", "—"))
    if by in SUBCONTO_KINDS and value is None:
        name = tr("<не указано>")
    row = ExpandRow(kind=by, value=value, name=name, code=code)
    row.add(Turnovers.from_net(opening, dt, ct))
    return row


def _month_rows(
    sums: dict[int | str | None, list[int]], date_from: str, date_to: str
) -> list[ExpandRow]:
    """Every month of the period with the balance running through it: the opening of a
    month is the balance at its start, and what moved before the period adds up."""
    opening = sum(figures[0] for figures in sums.values())
    rows = []
    year, month = int(date_from[:4]), int(date_from[5:7])
    while f"{year:04d}-{month:02d}" <= date_to[:7]:
        code = f"{year:04d}-{month:02d}"
        _, dt, ct = sums.get(code, [0, 0, 0])
        row = ExpandRow(kind=MONTH, value=code, name=month_name(code))
        row.add(Turnovers.from_net(opening, dt, ct))
        rows.append(row)
        opening += dt - ct
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return rows


# ---- what a row can be split by ----------------------------------------------------


def kinds_of(
    acc: AccountInfo, steps: tuple[Step, ...], months: int, cat: Catalog
) -> list[tuple[str, str]]:
    """(kind, its name) a row may be split by: the subconto positions not used yet, the
    corr accounts once, the months when the period has more than one."""
    used = {kind for kind, _ in steps}
    kinds: list[tuple[str, str]] = []
    for position, kind_id in zip(SUBCONTO_KINDS, acc.sc_kinds, strict=True):
        if kind_id is not None and position not in used:
            kinds.append((position, cat.kinds.get(kind_id, position)))
    if CORR not in used:
        kinds.append((CORR, tr("Корсчета")))
    if MONTH not in used and months > 1:
        kinds.append((MONTH, tr("По месяцам")))
    return kinds


def natural_kind(
    acc: AccountInfo, steps: tuple[Step, ...], months: int, cat: Catalog
) -> str | None:
    """What → opens a row by: the next subconto, else the corr accounts, else the months."""
    kinds = kinds_of(acc, steps, months, cat)
    return kinds[0][0] if kinds else None


def subconto_of(steps: tuple[Step, ...]) -> tuple[int | None, ...]:
    """The subconto values the steps name from the first position on, in order —
    what the card of the row is opened for; a gap or another kind ends them."""
    values: list[int | None] = []
    for position in SUBCONTO_KINDS:
        found = [v for k, v in steps if k == position]
        if not found:
            break
        values.append(found[0] if isinstance(found[0], int) else None)
    return tuple(values)


def months_of(steps: tuple[Step, ...]) -> str | None:
    """The month a row is narrowed to, if any."""
    return next((str(v) for k, v in steps if k == MONTH), None)
