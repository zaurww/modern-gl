"""Where an item's cost came from: the receipts and their landed costs, per batch."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.inventory.landed_cost_charges import allocated_sql, taken_of_line_sql
from modern_gl.application.modules import attention
from modern_gl.application.modules.attention import Attention, attention_source
from modern_gl.domain.accounts import BATCH_EXPENSES_ACCOUNT
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection


@dataclass(frozen=True)
class CostSource:
    """A GL posting that can be taken as an expense of a batch (a broker's or customs
    invoice): what is left of it after other «Расходы по партии» documents."""

    document_id: int
    line_no: int
    doc_date: str
    number: int
    debit: str
    credit: str
    subconto: str  # the debit side's values, the credit side's if it has none
    memo: str
    amount: int
    used: int
    debit_account_id: int = 0
    debit_subconto: tuple[int | None, int | None, int | None] = (None, None, None)
    debit_class: str | None = None  # an expense posting is what a batch usually takes
    # the document's text and the numbers its postings pay: a line's own text may not
    # name the declaration (D221)
    doc_memo: str = ""

    @property
    def left(self) -> int:
        return self.amount - self.used


@dataclass(frozen=True)
class WaitingExpense:
    """An expense a batch can take: a purchase's service line (`line_id`) or a GL posting
    (`source`). `waits` — it sits on an account of procurement: it is there for a batch."""

    doc_date: str
    party: str
    memo: str
    invoice: str
    account_id: int
    subconto: tuple[int | None, int | None, int | None]
    amount: int
    used: int
    waits: bool
    line_id: int | None = None
    source: tuple[int, int] | None = None
    for_document_id: int | None = None  # the purchase of the goods it was said to be for
    about: str = ""  # its document's text: where a declaration's number may stand

    @property
    def left(self) -> int:
        return self.amount - self.used

    @property
    def key(self) -> tuple:
        return (self.line_id, self.source)


def waiting_accounts(conn: Connection, company_id: int) -> set[int]:
    """The accounts of procurement (15): the inventory type, no directories of their own.
    By the type, not the code; goods accounts have directories, production has cost items."""
    rows = conn.execute(
        "SELECT id FROM accounts WHERE company_id = ? AND account_type = 'inventory' "
        "AND sc1_kind_id IS NULL AND sc2_kind_id IS NULL AND sc3_kind_id IS NULL "
        "UNION SELECT account_id FROM account_roles WHERE company_id = ? AND role = ?",
        (company_id, company_id, BATCH_EXPENSES_ACCOUNT),
    )
    return {row[0] for row in rows}


def waiting_lines(
    conn: Connection,
    company_id: int,
    exclude_document_id: int | None = None,
    *,
    only_left: bool = True,
) -> list[WaitingExpense]:
    """Service lines of posted purchases with something a batch has not taken yet, newest
    first; the amount is without ƏDV. `only_left=False`: those taken in full too."""
    waiting = waiting_accounts(conn, company_id)
    rows = conn.execute(
        f"""
        SELECT l.id, d.doc_date, l.memo, l.amount, l.cost_account_id,
               l.cost_sc1, l.cost_sc2, l.cost_sc3, d.invoice,
               (SELECT t.target_document_id FROM inventory_expense_targets t
                WHERE t.company_id = l.company_id AND t.line_id = l.id) AS for_document_id,
               (SELECT c.name FROM inventory_line_counterparties c
                WHERE c.company_id = l.company_id AND c.line_id = l.id
                ORDER BY c.counterparty_id LIMIT 1) AS party,
               {taken_of_line_sql("l.company_id", "l.id")} AS used
        FROM inventory_lines l
        JOIN inventory_documents d ON d.company_id = l.company_id AND d.id = l.document_id
        WHERE l.company_id = ? AND d.status = 'posted' AND d.doc_type = 'receipt'
          AND l.item_id IS NULL AND l.cost_account_id IS NOT NULL AND l.amount > 0
        ORDER BY d.doc_date DESC, d.id DESC, l.line_no
        """,
        (exclude_document_id, company_id),
    ).fetchall()
    found = [
        WaitingExpense(
            r["doc_date"],
            r["party"] or "",
            r["memo"],
            r["invoice"] or "",
            r["cost_account_id"],
            (r["cost_sc1"], r["cost_sc2"], r["cost_sc3"]),
            r["amount"],
            r["used"],
            r["cost_account_id"] in waiting,
            line_id=r["id"],
            for_document_id=r["for_document_id"],
        )
        for r in rows
    ]
    return [row for row in found if row.left > 0 or not only_left]


def waiting_expenses(
    conn: Connection,
    company_id: int,
    exclude_document_id: int | None = None,
    *,
    only_waiting: bool = False,
) -> list[WaitingExpense]:
    """All a batch can take: purchases' services, then postings typed in the journal or
    made by the bank. `only_waiting`: only what sits on an account of procurement."""
    waiting = waiting_accounts(conn, company_id)
    lines = waiting_lines(conn, company_id, exclude_document_id)
    if only_waiting:
        lines = [row for row in lines if row.waits]
    sources = cost_sources(
        conn, company_id, exclude_document_id, debit_accounts=waiting if only_waiting else None
    )
    return lines + [
        WaitingExpense(
            source.doc_date,
            source.subconto,
            source.memo,
            "",
            source.debit_account_id,
            source.debit_subconto,
            source.amount,
            source.used,
            source.debit_account_id in waiting,
            source=(source.document_id, source.line_no),
            about=source.doc_memo,
        )
        for source in sources
    ]


@attention_source(attention.WAITING_EXPENSES)
def expenses_waiting_a_batch(conn: Connection, company_id: int, day: str) -> list[Attention]:
    """«Bu gün»: what waits on 15 for a batch, from a purchase or the bank: until then it is
    in no item's cost."""
    rows = [
        row for row in waiting_expenses(conn, company_id, only_waiting=True) if row.doc_date <= day
    ]
    if not rows:
        return []
    amount = sum(row.left for row in rows)
    return [Attention(tr("Расходы ждут партии"), len(rows), ("inventory",), amount)]


@attention_source(attention.IMPORTS_WITHOUT_COSTS)
def imports_without_costs(conn: Connection, company_id: int, day: str) -> list[Attention]:
    """«Bu gün»: purchases by a customs declaration whose goods no posted «Расходы по партии»
    has reached — the broker's or the terminal's e-qaimə may come a month later, in another
    year, and nothing else reminds of it."""
    count = conn.execute(
        """
        SELECT COUNT(*) FROM inventory_documents d
        WHERE d.company_id = ? AND d.doc_type = 'receipt' AND d.status = 'posted'
          AND d.invoice_kind = 'customs' AND d.doc_date <= ?
          AND EXISTS (SELECT 1 FROM inventory_lines l
                      WHERE l.company_id = d.company_id AND l.document_id = d.id
                        AND l.item_id IS NOT NULL)
          AND NOT EXISTS (
              SELECT 1 FROM inventory_lines src
              JOIN inventory_lines lc ON lc.company_id = src.company_id
                                     AND lc.source_receipt_line_id = src.id
              JOIN inventory_documents b ON b.company_id = lc.company_id
                                        AND b.id = lc.document_id
              WHERE src.company_id = d.company_id AND src.document_id = d.id
                AND b.doc_type = 'landed_cost' AND b.status = 'posted')
        """,
        (company_id, day),
    ).fetchone()[0]
    return [Attention(tr("Импорт без доп. расходов"), count, ("inventory",))] if count else []


def cost_sources(
    conn: Connection,
    company_id: int,
    exclude_document_id: int | None = None,
    *,
    only_left: bool = True,
    debit_accounts: set[int] | None = None,
) -> list[CostSource]:
    """Posted GL postings of the common book, not made by the warehouse, with something
    left to allocate (posted landed cost documents other than `exclude_document_id` count,
    as when posting),
    newest first. `only_left=False`: also those allocated in full. `debit_accounts`: only
    what is debited to them."""
    if debit_accounts is not None and not debit_accounts:
        return []
    accounts = sorted(debit_accounts or ())
    on_accounts = (
        f"AND p.debit_account_id IN ({', '.join('?' * len(accounts))})" if accounts else ""
    )
    rows = conn.execute(
        f"""
        SELECT p.document_id, p.line_no, d.doc_date, d.number, p.amount,
               p.debit_account_id, p.dt_sc1, p.dt_sc2, p.dt_sc3, da.account_class,
               COALESCE(NULLIF(p.memo, ''), d.memo) AS memo,
               d.memo || ' ' || COALESCE(
                   (SELECT string_agg(x.invoice, ' ') FROM postings x
                    WHERE x.company_id = p.company_id AND x.document_id = p.document_id
                      AND x.invoice IS NOT NULL), '') AS doc_memo,
               COALESCE(da.code, da.name) AS debit, COALESCE(ca.code, ca.name) AS credit,
               (SELECT string_agg(v.name, ', ') FROM subconto_values v
                WHERE v.id IN (p.dt_sc1, p.dt_sc2, p.dt_sc3)) AS dt_names,
               (SELECT string_agg(v.name, ', ') FROM subconto_values v
                WHERE v.id IN (p.ct_sc1, p.ct_sc2, p.ct_sc3)) AS ct_names,
               {allocated_sql("p.company_id", "p.document_id", "p.line_no")} AS used
        FROM postings p
        JOIN documents d ON d.id = p.document_id
        JOIN layers l ON l.id = d.layer_id
        JOIN accounts da ON da.id = p.debit_account_id
        JOIN accounts ca ON ca.id = p.credit_account_id
        WHERE p.company_id = ? AND d.status = 'posted' AND l.code = 'common' AND p.amount > 0
          {on_accounts}
          AND NOT EXISTS (SELECT 1 FROM document_owners o
                          WHERE o.company_id = d.company_id AND o.document_id = d.id
                            AND o.module = 'inventory' AND o.role = 'made')
        ORDER BY d.doc_date DESC, d.number DESC, p.line_no
        """,
        (exclude_document_id, company_id, *accounts),
    )
    return [
        CostSource(
            r["document_id"],
            r["line_no"],
            r["doc_date"],
            r["number"],
            r["debit"],
            r["credit"],
            r["dt_names"] or r["ct_names"] or "",
            r["memo"],
            r["amount"],
            r["used"],
            r["debit_account_id"],
            (r["dt_sc1"], r["dt_sc2"], r["dt_sc3"]),
            r["account_class"],
            r["doc_memo"],
        )
        for r in rows
        if r["amount"] > r["used"] or not only_left
    ]


@dataclass(frozen=True)
class BatchCharge:
    """An expense of a batch, a column of the batch cost report."""

    id: int
    title: str  # the cost type, else the comment, else the account
    amount: int
    currency: str | None = None
    currency_amount: int | None = None
    rate: int | None = None  # millionths of a manat per unit


@dataclass(frozen=True)
class BatchCostLine:
    """A receipt line of a batch: what it cost and what each expense added."""

    line_id: int
    number: int
    doc_date: str
    item_name: str
    warehouse_name: str
    quantity: int
    precision: int
    unit: str
    cost: int  # the receipt amount in manat
    currency: str | None
    currency_amount: int | None
    rate: int | None
    shares: dict[int, int]  # charge id -> its share of this line

    @property
    def expenses(self) -> int:
        return sum(self.shares.values())

    @property
    def total(self) -> int:
        return self.cost + self.expenses


def batch_cost(
    conn: Connection, company_id: int, document_id: int
) -> tuple[list[BatchCharge], list[BatchCostLine]]:
    """«Себестоимость партии» of a posted batch document: its charges and its lines with
    the receipt price (in a currency and at what rate), each expense and the total."""
    charges = [
        BatchCharge(
            r["id"],
            r["type_name"] or r["memo"] or r["account"] or "",
            r["amount"],
            r["currency"],
            r["currency_amount"],
            r["currency_rate"],
        )
        for r in conn.execute(
            """
            SELECT c.id, c.amount, c.memo, c.currency_amount, c.currency_rate,
                   t.name AS type_name, cur.code AS currency,
                   COALESCE(a.code || '  ' || a.name, a.name) AS account
            FROM landed_cost_charges c
            LEFT JOIN landed_cost_types t ON t.id = c.cost_type_id
            LEFT JOIN currencies cur ON cur.id = c.currency_id
            LEFT JOIN accounts a ON a.id = c.account_id
            WHERE c.company_id = ? AND c.document_id = ?
            ORDER BY c.line_no
            """,
            (company_id, document_id),
        )
    ]
    shares: dict[int, dict[int, int]] = {}
    for r in conn.execute(
        "SELECT line_id, charge_id, amount FROM landed_cost_shares "
        "WHERE company_id = ? AND document_id = ?",
        (company_id, document_id),
    ):
        shares.setdefault(r["line_id"], {})[r["charge_id"]] = r["amount"]
    lines = [
        BatchCostLine(
            r["id"],
            r["number"],
            r["doc_date"],
            r["item_name"],
            r["warehouse_name"],
            r["quantity"],
            r["precision"],
            r["unit"],
            r["amount"],
            r["currency"],
            r["currency_amount"],
            r["currency_rate"],
            shares.get(r["id"], {}),
        )
        for r in conn.execute(
            """
            SELECT lc.id, d.number, d.doc_date, v.name AS item_name, wv.name AS warehouse_name,
                   src.quantity, u.precision, u.code AS unit, src.amount,
                   src.currency_amount, d.currency_rate, cur.code AS currency
            FROM inventory_lines lc
            JOIN inventory_lines src ON src.id = lc.source_receipt_line_id
            JOIN inventory_documents d ON d.id = src.document_id
            JOIN inventory_items i ON i.id = src.item_id
            JOIN subconto_values v ON v.id = i.subconto_value_id
            JOIN inventory_units u ON u.id = i.unit_id
            JOIN warehouses w ON w.id = src.warehouse_id
            JOIN subconto_values wv ON wv.id = w.subconto_value_id
            LEFT JOIN currencies cur ON cur.id = d.currency_id
            WHERE lc.company_id = ? AND lc.document_id = ?
            ORDER BY lc.line_no
            """,
            (company_id, document_id),
        )
    ]
    return charges, lines
