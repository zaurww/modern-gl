"""The books (D7, D63): a book is a set of layers, and «in the book» has one meaning for
every reader — the posted documents of those layers up to a day (`docs_cte`). The
reports, the write scenarios that need a balance (revaluation) and the assistant all
read the books through here."""

from __future__ import annotations

import json
from datetime import date, timedelta

from modern_gl.domain.dates import iso_date
from modern_gl.domain.errors import NotFoundError, ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection

COMMON = ("common",)
IFRS = ("common", "ifrs_adj")
TAX = ("common", "tax_adj")
BOOKS = {"common": COMMON, "ifrs": IFRS, "tax": TAX}  # by the name a file or a client uses

FROM, AFTER = "from", "after"  # where `docs_cte` starts: :date_from, the day after :after


def docs_cte(
    columns: str = "d.id",
    *,
    start: str = "",
    every_layer: bool = False,
    status: str = "'posted'",
) -> str:
    """`docs AS (…)`: the posted documents of the requested book (:layers) up to :date_to —
    the one meaning of «in the book» for every report. `start` — FROM :date_from or AFTER
    :after (else from the beginning); `every_layer` — all the books (the caller tells
    them apart by `l.code`); `status` — another SQL value instead of posted."""
    since = {
        "": "",
        FROM: "\n      AND d.doc_date >= :date_from",
        AFTER: "\n      AND d.doc_date > :after",
    }[start]
    book = "" if every_layer else "\n      AND l.code IN (SELECT value FROM json_each(:layers))"
    return f"""
docs AS (
    SELECT {columns}
    FROM documents d
    JOIN layers l ON l.id = d.layer_id
    WHERE d.company_id = :company_id
      AND d.status = {status}{since}
      AND d.doc_date <= :date_to{book}
)"""


# the columns of a leg, (its debit side, its credit side); any other name is a column of
# `docs` (doc_date, number, layer…)
_LEG = {
    "document_id": ("docs.id", "docs.id"),
    "account_id": ("p.debit_account_id", "p.credit_account_id"),
    "corr_id": ("p.credit_account_id", "p.debit_account_id"),  # the account on the other side
    "side": ("0", "1"),  # 0 the debit leg, 1 the credit leg
    "sc1": ("p.dt_sc1", "p.ct_sc1"),
    "sc2": ("p.dt_sc2", "p.ct_sc2"),
    "sc3": ("p.dt_sc3", "p.ct_sc3"),
    "dt": ("p.amount", "0"),
    "ct": ("0", "p.amount"),
    "net": ("p.amount", "-p.amount"),  # Dt − Ct
    "currency_id": ("p.currency_id", "p.currency_id"),
    "currency_amount": ("p.currency_amount", "p.currency_amount"),
    "cur_dt": ("p.currency_amount", "0"),
    "cur_ct": ("0", "p.currency_amount"),
    "cur_net": ("p.currency_amount", "-p.currency_amount"),
    "q_dt": ("p.quantity", "0"),
    "q_ct": ("0", "p.quantity"),
    "q_net": ("p.quantity", "-p.quantity"),
    "line_no": ("p.line_no", "p.line_no"),
    "invoice": ("p.invoice", "p.invoice"),
    "invoice_kind": ("p.invoice_kind", "p.invoice_kind"),
    "memo": ("COALESCE(NULLIF(p.memo, ''), docs.memo)",) * 2,  # the line's, else the document's
}


def legs_cte(columns: str, where: str = "", *, few_documents: bool = False) -> str:
    """`legs AS (…)`: every posting of the documents in `docs` (`docs_cte`, which carries
    the `docs` columns asked for) as two legs, its debit side and its credit side — the
    one way the reports read an account's moves. `columns`: names from `_LEG` (or of
    `docs`), comma-separated; `where`: a condition on a leg, `{account}` standing for its
    account column, `{sc}` for its subconto prefix (p.dt_sc / p.ct_sc).

    Postings drive the join (`postings p CROSS JOIN docs`): a planner left to choose
    reads the documents first and is several times slower on a large book.
    `few_documents` — `docs` is a short stretch (a month after a known balance): then
    the documents drive, each reading its own postings."""
    names = [c.strip() for c in columns.split(",")]
    # few documents: the planner reads each one's postings by `document_id`
    join = (
        "docs JOIN postings p ON p.document_id = docs.id"
        if few_documents
        else ("postings p CROSS JOIN docs")
    )

    def side(n: int, account: str, sc: str) -> str:
        picked = ", ".join(f"{_LEG[c][n] if c in _LEG else f'docs.{c}'} AS {c}" for c in names)
        condition = where.format(account=account, sc=sc)
        return f"""
    SELECT {picked}
    FROM {join}
    WHERE docs.id = p.document_id AND p.company_id = :company_id {condition}"""

    debit = side(0, "p.debit_account_id", "p.dt_sc")
    credit = side(1, "p.credit_account_id", "p.ct_sc")
    return f"legs AS ({debit}\n    UNION ALL{credit}\n)"


def before_period(params: dict) -> dict:
    """The parameters of `book_params` for what lies before its period: up to the day
    before :date_from — the opening balance of a card, read as one sum."""
    day = date.fromisoformat(params["date_from"]) - timedelta(days=1)
    return {**params, "date_to": day.isoformat()}


def book_params(conn: Connection, company_id: int, date_from, date_to, layers) -> dict:
    """The parameters of `docs_cte` for a period of a book; the dates checked, the layers
    known to the company."""
    date_from, date_to = iso_date(date_from), iso_date(date_to)
    if date_from > date_to:
        raise ValidationError(tr("начало периода позже конца"))
    known = {
        r["code"]
        for r in conn.execute("SELECT code FROM layers WHERE company_id = ?", (company_id,))
    }
    unknown = set(layers) - known
    if unknown:
        raise NotFoundError(tr("неизвестные слои: {layers}", layers=sorted(unknown)))
    return {
        "company_id": company_id,
        "date_from": date_from,
        "date_to": date_to,
        "layers": json.dumps(list(layers)),
    }
