"""The statements of one bank account (D78): a day, or a period (a weekend, a card's
month), with the balance at its start and end and what the bank's own statement says.
Lines are read from postings; a statement row keeps only the period and the bank's
balance, so a day money moved on is a statement even before anything is entered for it —
and a day with no line and no balance of the bank is not one, entered or not."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import accumulate

from modern_gl.application.bank.places import BankPlace, bank_places
from modern_gl.application.bank.removals import removed_lines
from modern_gl.application.bank.statement import statement_days
from modern_gl.application.modules import attention
from modern_gl.application.modules.attention import Attention, attention_source
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection

OPEN, OK, DIFF = "open", "ok", "diff"  # not checked against the bank; agrees; does not
# differs only by the drafts up to its end: posted, it agrees — nothing is wrong, it waits
WAITS = "waits"
EVER = ("1900-01-01", "9999-12-31")


@dataclass(frozen=True)
class BankStatement:
    id: int | None  # None: a day money moved on, nothing entered for it yet
    date_from: str
    date_to: str
    opening: int
    money_in: int
    money_out: int
    lines: int  # posted documents
    drafts: int  # draft bank operations: listed, they do not move the balance
    bank_closing: int | None  # the balance at the end by the bank, None: not entered
    # the bank's lines the user deleted and did not mark duplicates (D243): money the
    # bank moved and the books lack — and their sum
    removed: int = 0
    removed_amount: int = 0
    # the day before the books begin: the opening balance of the account, not a statement
    # of the bank — nothing to agree with (D290)
    is_opening: bool = False
    # what the drafts up to the end of the statement would move (+ in), posted: every one
    # since the books began — a draft of January keeps December apart from the bank
    drafts_net: int = 0

    @property
    def closing(self) -> int:
        return self.opening + self.money_in - self.money_out

    @property
    def difference(self) -> int | None:
        """The bank's balance less the program's: below zero, money left the bank that
        is not entered (a fee?)."""
        return None if self.bank_closing is None else self.bank_closing - self.closing

    @property
    def after_drafts(self) -> int | None:
        """The bank's balance less the program's once the drafts are posted: zero — the
        drafts are all that keeps them apart."""
        return None if self.difference is None else self.difference - self.drafts_net

    @property
    def status(self) -> str:
        if self.is_opening:
            return OK
        if self.bank_closing is None:
            return OPEN
        if self.difference == 0:
            return OK
        return WAITS if self.after_drafts == 0 else DIFF


def bank_statements(
    conn: Connection, company_id: int, place: BankPlace, also: tuple[str, str] | None = None
) -> list[BankStatement]:
    """Every statement of the bank account, oldest first: those entered (a period, the
    bank's balance) and each other day money moved on. `also` — the day being opened: it
    is listed while it is empty, and is written only with its first line or balance."""
    posted, drafted = statement_days(conn, company_id, place)
    gone = removed_lines(conn, company_id, place, *EVER)
    missing = [(r.doc_date, r.amount) for r in gone if not r.duplicate]
    days = [d.day for d in posted]
    # running sums: a period's figures are two lookups, not a pass over the days
    money_in = list(accumulate((d.money_in for d in posted), initial=0))
    money_out = list(accumulate((d.money_out for d in posted), initial=0))
    counts = list(accumulate((d.lines for d in posted), initial=0))
    drafted.sort()
    draft_days = [day for day, _ in drafted]
    drafts_net = list(accumulate((net for _, net in drafted), initial=0))
    entered = _entered(conn, company_id, place)
    covered = [(p[1], p[2]) for p in entered]
    busy = set(days) | {day for day, _ in drafted} | {r.doc_date for r in gone}
    # a day opened and left empty (no line, no balance of the bank) is not a statement
    periods = [
        p for p in entered if p[1] != p[2] or p[3] is not None or p[1] in busy or p[1:3] == also
    ]
    if also and not any(start <= also[1] and end >= also[0] for start, end in covered):
        periods.append((None, *also, None))
        covered.append(also)
    periods.extend(
        (None, day, day, None)
        for day in sorted(busy)
        if not any(start <= day <= end for start, end in covered)
    )
    periods.sort(key=lambda p: p[1])
    start_day = _opening_day(conn, company_id, place)
    result = []
    for statement_id, start, end, bank_closing in periods:
        first, last = bisect_left(days, start), bisect_right(days, end)
        drafts = bisect_right(draft_days, end) - bisect_left(draft_days, start)
        result.append(
            BankStatement(
                statement_id,
                start,
                end,
                money_in[first] - money_out[first],
                money_in[last] - money_in[first],
                money_out[last] - money_out[first],
                counts[last] - counts[first],
                drafts,
                bank_closing,
                sum(1 for day, _ in missing if start <= day <= end),
                sum(amount for day, amount in missing if start <= day <= end),
                is_opening=statement_id is None
                and start == start_day
                and counts[last] - counts[first] == 1
                and not drafts,
                drafts_net=drafts_net[bisect_right(draft_days, end)],
            )
        )
    return result


def _opening_day(conn: Connection, company_id: int, place: BankPlace) -> str | None:
    """The day the opening balances put money on the account; None — they do not."""
    row = conn.execute(
        "SELECT d.doc_date FROM opening_balance_documents o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "JOIN postings p ON p.document_id = d.id "
        "WHERE o.company_id = ? AND d.status = 'posted' "
        "AND ((p.debit_account_id = ? AND (? IS NULL OR ? IN (p.dt_sc1, p.dt_sc2, p.dt_sc3))) "
        "OR (p.credit_account_id = ? AND (? IS NULL OR ? IN (p.ct_sc1, p.ct_sc2, p.ct_sc3))))",
        (company_id, *(place.account_id, place.value_id, place.value_id) * 2),
    ).fetchone()
    return row["doc_date"] if row else None


def _entered(
    conn: Connection, company_id: int, place: BankPlace
) -> list[tuple[int | None, str, str, int | None]]:
    return [
        (r["id"], r["date_from"], r["date_to"], r["bank_closing"])
        for r in conn.execute(
            "SELECT id, date_from, date_to, bank_closing FROM bank_statements "
            "WHERE company_id = ? AND account_id = ? AND COALESCE(value_id, 0) = ? "
            "ORDER BY date_from",
            (company_id, place.account_id, place.value_id or 0),
        )
    ]


@attention_source(attention.BANK)
def bank_attention(conn: Connection, company_id: int, day: str) -> list[Attention]:
    """«Bu gün» (D86): statements whose balance is not the bank's, and bank operations
    left as drafts — up to the day."""
    differ = drafts = removed = removed_amount = 0
    for place in bank_places(conn, company_id):
        for st in bank_statements(conn, company_id, place):
            if st.date_from <= day:
                differ += st.status == DIFF
                drafts += st.drafts
                removed += st.removed
                removed_amount += st.removed_amount
    count, amount = _unidentified(conn, company_id, day)
    return [
        Attention(tr("Выписки не сходятся с банком"), differ, ("bank",)),
        Attention(tr("Черновики в банке"), drafts, ("bank",)),
        Attention(tr("Удалённые строки банка"), removed, ("bank",), removed_amount),
        Attention(tr("Невыясненные поступления и списания"), count, ("bank",), amount),
    ]


def _unidentified(conn: Connection, company_id: int, day: str) -> tuple[int, int]:
    """The posted bank operations up to the day still on the unidentified account
    (D184), and their sum: what waits to be moved to its account."""
    row = conn.execute(
        "SELECT COUNT(DISTINCT o.id) AS n, COALESCE(SUM(l.amount), 0) AS amount "
        "FROM account_roles r "
        "JOIN bank_operation_lines l ON l.company_id = r.company_id "
        "AND l.account_id = r.account_id "
        "JOIN bank_operations o ON o.company_id = l.company_id AND o.id = l.operation_id "
        "JOIN documents d ON d.id = o.document_id AND d.status = 'posted' "
        "WHERE r.company_id = ? AND r.role = 'unidentified' AND d.doc_date <= ?",
        (company_id, day),
    ).fetchone()
    return row["n"], row["amount"]
