"""What a bank operation is and what was entered (D47): its kinds, lines, loading one,
the lines paid last time, the purpose of payment by default."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from modern_gl.application.common import batches
from modern_gl.domain.errors import NotFoundError
from modern_gl.i18n import N_, tr, trd
from modern_gl.infrastructure.db import Connection

IN, OUT = "in", "out"  # mədaxil: money comes to the bank account; məxaric: it leaves
SUPPLIER, CUSTOMER, TAX, SALARY, FEE, TRANSFER, OTHER = (
    "supplier",
    "customer",
    "tax",
    "salary",
    "fee",
    "transfer",
    "other",
)
# what an operation is (Russian name — a translation key); the order of the form's list
KINDS = (
    (SUPPLIER, "Поставщик"),
    (CUSTOMER, "Покупатель"),
    (TAX, N_("Налоги")),
    (SALARY, N_("Зарплата")),
    (FEE, "Комиссия банка"),
    (TRANSFER, "Перевод между своими счетами"),
    (OTHER, N_("Прочее")),
)
KIND_NAMES = dict(KINDS)
# the kinds an operation names a counterparty for (taxes, salary, a fee, a transfer — none)
WITH_COUNTERPARTY = (SUPPLIER, CUSTOMER, OTHER)
# A line's account when nothing was paid to the counterparty before: the first account
# of the type (60, 62, 68.1, 70; another bank account for a transfer). A bank fee goes to
# the account of the settings (role bank_fee).
KIND_TYPES = {
    SUPPLIER: "payable",
    CUSTOMER: "receivable",
    TAX: "tax_payable",
    SALARY: "payroll",
    TRANSFER: "bank",
}
# the other way: what an operation is by the type of its line's account (D78: a line typed
# in the statement says no kind — 60 is a supplier, 70 the payroll, a bank account a transfer)
TYPE_KINDS = {**{t: k for k, t in KIND_TYPES.items()}, "vat_deposit": TRANSFER, "cash": TRANSFER}


def kind_of_account(account_type: str | None) -> str:
    return TYPE_KINDS.get(account_type or "", OTHER)


# Money places of the module: current accounts, the ƏDV deposit account and the cash desk
BANK_TYPES = ("bank", "vat_deposit", "cash")
# a cash desk has no bank to charge a fee
CASH_KINDS = tuple(k for k, _ in KINDS if k != FEE)
# The ƏDV deposit account pays and receives only ƏDV (D41): to a supplier's deposit
# account, from a customer, to the budget, or between deposit accounts.
VAT_DEPOSIT_KINDS = (SUPPLIER, CUSTOMER, TAX, TRANSFER)


@dataclass(frozen=True)
class BankLine:
    """Where the money goes (məxaric) or comes from (mədaxil): an account, its subconto
    (a contract, a tax, an employee…) and the e-qaimə the payment closes."""

    account_id: int | None  # None only in a draft
    amount: int  # minor units of the operation's currency; 0 only in a draft
    subconto: Sequence[int | None] = ()
    invoice: str = ""
    # money from this bank account straight to the supplier's ƏDV deposit: the ƏDV (D145)
    pays_vat: bool = False
    # what the line pays, when the payment pays several things (D221); empty — the
    # operation's text
    memo: str = ""


@dataclass(frozen=True)
class BankOperationInput:
    doc_date: str
    direction: str  # IN or OUT
    account_id: int | None  # the bank account's GL account; None only in a draft
    lines: Sequence[BankLine] = ()
    kind: str = OTHER
    subconto: Sequence[int | None] = ()  # of the bank account (Kapital Bank AZN)
    currency_id: int | None = None  # None: manat
    counterparty_id: int | None = None  # fills the counterparty of every line
    memo: str = ""  # the purpose of payment
    reference: str = ""  # reference of the bank statement line
    # the other side as the bank's statement names it: a hint to find the counterparty by,
    # never its name (the import of a file keeps them; a form that leaves them empty too)
    party_tin: str = ""
    party_name: str = ""
    # the amount by the bank, of a line loaded from it (`facts`): only an import gives it;
    # None keeps what the operation has — typed by hand, it has none
    bank_amount: int | None = None

    @property
    def total(self) -> int:
        return sum(line.amount for line in self.lines)


@dataclass(frozen=True)
class BankOperation(BankOperationInput):
    id: int = 0
    document_id: int = 0
    number: int = 0
    status: str = "draft"
    checked: bool = False  # posted and seen by a person, not only by the import


def load_bank_operation(conn: Connection, company_id: int, operation_id: int) -> BankOperation:
    found = load_bank_operations(conn, company_id, [operation_id])
    if operation_id not in found:
        raise NotFoundError(tr("документ {id} не найден", id=operation_id))
    return found[operation_id]


def next_to_check(conn: Connection, company_id: int, operation_id: int) -> int | None:
    """The operation to check after this one — a draft, or one the import posted and no
    person checked: the next one of the same bank account by day and number, else the
    first one before it (a statement is checked one line after another)."""
    row = conn.execute(
        "SELECT o2.id FROM bank_operations o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "JOIN bank_operations o2 ON o2.company_id = o.company_id AND o2.id <> o.id "
        "AND o2.account_id = o.account_id AND COALESCE(o2.sc1, 0) = COALESCE(o.sc1, 0) "
        "AND COALESCE(o2.sc2, 0) = COALESCE(o.sc2, 0) "
        "AND COALESCE(o2.sc3, 0) = COALESCE(o.sc3, 0) "
        "JOIN documents d2 ON d2.company_id = o2.company_id AND d2.id = o2.document_id "
        "AND (d2.status = 'draft' OR o2.is_checked = 0) "
        "WHERE o.company_id = ? AND o.id = ? "
        "ORDER BY CASE WHEN d2.doc_date > d.doc_date "
        "OR (d2.doc_date = d.doc_date AND d2.number > d.number) THEN 0 ELSE 1 END, "
        "d2.doc_date, d2.number LIMIT 1",
        (company_id, operation_id),
    ).fetchone()
    return None if row is None else row["id"]


def load_bank_operations(
    conn: Connection, company_id: int, operation_ids: Sequence[int]
) -> dict[int, BankOperation]:
    """The operations by id, two queries a part of `BATCH` (a rebuild of the year, the
    lines moved to another account); an id the company has not is left out."""
    found: dict[int, BankOperation] = {}
    for part in batches(list(dict.fromkeys(operation_ids))):
        found.update(_load_part(conn, company_id, part))
    return found


def _load_part(conn: Connection, company_id: int, ids: Sequence[int]) -> dict[int, BankOperation]:
    marks = ", ".join("?" * len(ids))
    lines: dict[int, list[BankLine]] = {}
    for x in conn.execute(
        f"SELECT * FROM bank_operation_lines WHERE company_id = ? AND operation_id IN ({marks}) "
        "ORDER BY operation_id, line_no",
        (company_id, *ids),
    ):
        lines.setdefault(x["operation_id"], []).append(
            BankLine(
                x["account_id"],
                x["amount"],
                (x["sc1"], x["sc2"], x["sc3"]),
                x["invoice"],
                bool(x["pays_vat"]),
                x["memo"],
            )
        )
    return {
        r["id"]: BankOperation(
            doc_date=r["doc_date"],
            direction=r["direction"],
            account_id=r["account_id"],
            lines=tuple(lines.get(r["id"], ())),
            kind=r["kind"],
            subconto=(r["sc1"], r["sc2"], r["sc3"]),
            currency_id=r["currency_id"],
            counterparty_id=r["counterparty_id"],
            memo=r["memo"],
            reference=r["reference"],
            party_tin=r["party_tin"],
            party_name=r["party_name"],
            bank_amount=r["bank_amount"],
            id=r["id"],
            document_id=r["document_id"],
            number=r["number"],
            status=r["status"],
            checked=bool(r["is_checked"]),
        )
        for r in conn.execute(
            "SELECT o.*, d.number, d.doc_date, d.memo, d.status FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            f"WHERE o.company_id = ? AND o.id IN ({marks})",
            (company_id, *ids),
        )
    }


def find_bank_operation(conn: Connection, company_id: int, reference: str) -> int | None:
    """An operation already entered for a bank statement line (future statement import)."""
    reference = reference.strip()
    if not reference:
        return None
    row = conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND reference = ? ORDER BY id LIMIT 1",
        (company_id, reference),
    ).fetchone()
    return row[0] if row else None


def latest_direction(conn: Connection, company_id: int, counterparty_id: int) -> str | None:
    """Which way money went with this counterparty last time (D78: a line typed in the
    statement says no direction before its amount)."""
    row = conn.execute(
        "SELECT o.direction FROM bank_operations o JOIN documents d ON d.id = o.document_id "
        "WHERE o.company_id = ? AND o.counterparty_id = ? "
        "ORDER BY d.doc_date DESC, d.number DESC LIMIT 1",
        (company_id, counterparty_id),
    ).fetchone()
    return row["direction"] if row else None


def _fee_line(conn: Connection, company_id: int) -> BankLine | None:
    """The fee account the bank's settings name (role bank_fee), with the subconto of its
    latest fee line; None when the settings name none."""
    row = conn.execute(
        "SELECT account_id FROM account_roles WHERE company_id = ? AND role = 'bank_fee'",
        (company_id,),
    ).fetchone()
    if row is None:
        return None
    account_id = row["account_id"]
    used = conn.execute(
        "SELECT l.sc1, l.sc2, l.sc3 FROM bank_operation_lines l "
        "JOIN bank_operations o ON o.company_id = l.company_id AND o.id = l.operation_id "
        "JOIN documents d ON d.id = o.document_id "
        "WHERE l.company_id = ? AND l.account_id = ? AND o.kind = ? "
        "ORDER BY d.doc_date DESC, d.number DESC LIMIT 1",
        (company_id, account_id, FEE),
    ).fetchone()
    return BankLine(account_id, 0, (used["sc1"], used["sc2"], used["sc3"]) if used else ())


def last_lines(
    conn: Connection, company_id: int, direction: str, counterparty_id: int
) -> list[BankLine]:
    """What the money of this counterparty went to (came from) last time: the accounts and
    subconto of its latest operation of the same direction, without amounts and e-qaimə.
    Payments made through the journal count too: the latest posting between a bank
    account and an account with this counterparty."""
    row = conn.execute(
        "SELECT o.id, o.kind FROM bank_operations o JOIN documents d ON d.id = o.document_id "
        "WHERE o.company_id = ? AND o.direction = ? AND o.counterparty_id = ? "
        "ORDER BY d.doc_date DESC, d.number DESC LIMIT 1",
        (company_id, direction, counterparty_id),
    ).fetchone()
    if row is not None and row["kind"] == FEE and (fee := _fee_line(conn, company_id)):
        return [fee]  # the settings' account, not the one they replaced
    if row is not None:
        return [
            BankLine(r["account_id"], 0, (r["sc1"], r["sc2"], r["sc3"]))
            for r in conn.execute(
                "SELECT account_id, sc1, sc2, sc3 FROM bank_operation_lines "
                "WHERE operation_id = ? AND account_id IS NOT NULL ORDER BY line_no",
                (row[0],),
            )
        ]
    # out: the bank account is credited, the counterparty's account debited
    bank_col, other_col, other = (
        ("credit_account_id", "debit_account_id", "dt")
        if direction == OUT
        else ("debit_account_id", "credit_account_id", "ct")
    )
    found = conn.execute(
        f"""
        SELECT p.{other_col} AS account_id, p.{other}_sc1 AS sc1, p.{other}_sc2 AS sc2,
               p.{other}_sc3 AS sc3
        FROM postings p
        JOIN documents d ON d.id = p.document_id AND d.status = 'posted'
        JOIN accounts b ON b.id = p.{bank_col}
        WHERE p.company_id = :c AND b.account_type IN ('bank', 'vat_deposit', 'cash')
          AND :v IN (p.{other}_sc1, p.{other}_sc2, p.{other}_sc3)
        ORDER BY d.doc_date DESC, d.number DESC, p.line_no LIMIT 1
        """,
        {"c": company_id, "v": counterparty_id},
    ).fetchone()
    if found is None:
        return []
    return [BankLine(found["account_id"], 0, (found["sc1"], found["sc2"], found["sc3"]))]


# ---- bank accounts and their statements -------------------------------------------------


def default_memo(direction: str, kind: str, counterparty: str = "") -> str:
    """The purpose of payment when none is typed: what it is, and to whom."""
    out, name = direction == OUT, counterparty
    if kind == SUPPLIER:
        text = (
            trd("Оплата поставщику {name}", name=name)
            if out
            else trd("Возврат от поставщика {name}", name=name)
        )
    elif kind == CUSTOMER:
        text = (
            trd("Возврат покупателю {name}", name=name)
            if out
            else trd("Оплата от покупателя {name}", name=name)
        )
    elif kind == TAX:
        text = trd("Уплата налогов") if out else trd("Возврат налогов")
    elif kind == SALARY:
        text = trd("Выплата зарплаты") if out else trd("Возврат зарплаты")
    elif kind == FEE:
        text = trd("Комиссия банка") if out else trd("Возврат комиссии банка")
    elif kind == TRANSFER:
        text = trd("Перевод между своими счетами")
    elif name:
        text = trd("Платёж {name}", name=name) if out else trd("Поступление от {name}", name=name)
    else:
        text = trd("Прочий расход") if out else trd("Прочий приход")
    return text.strip()


def allocate(total: int, owed: Sequence[int]) -> tuple[list[int], int]:
    """One payment over several e-qaimə, oldest first: each is paid in full while the
    money lasts, the last one partly. (Per e-qaimə, what is left over.) An overpayment
    is left over: an advance, a line without an e-qaimə."""
    paid = []
    for amount in owed:
        part = min(amount, total)
        paid.append(part)
        total -= part
    return paid, total


def net_first(total: int, owed: Sequence[tuple[int, int]]) -> list[int]:
    """One payment over several e-qaimə — (still owed, the ƏDV of it) — that may not pay
    them in full: each gets what it is owed without its ƏDV, oldest first (the ƏDV goes
    through the deposit account, on each number), and what is left pays their ƏDV, oldest
    first. What each takes; in full, each is paid in full as `allocate` does."""
    taxes = [min(amount, max(vat, 0)) for amount, vat in owed]
    nets, left = allocate(
        total, [amount - vat for (amount, _), vat in zip(owed, taxes, strict=False)]
    )
    vats, _ = allocate(left, taxes)
    return [net + vat for net, vat in zip(nets, vats, strict=True)]


def vat_deposit_part(
    data: BankOperationInput,
    account_id: int,
    subconto: tuple[int | None, ...],
    amount: int,
    day: str,
) -> BankOperationInput | None:
    """The second operation of a payment whose ƏDV goes through the deposit account (D41,
    D69): the same counterparty, line and e-qaimə, on the deposit account, its own day,
    in manat, the ƏDV amount. None when there is nothing to pay from the deposit."""
    if amount == 0 or not data.lines:
        return None
    return replace(
        data,
        doc_date=day,
        account_id=account_id,
        subconto=subconto,
        currency_id=None,
        reference="",
        lines=(replace(data.lines[0], amount=amount),),
    )


def split_by_deposit(owed: int, vat: int, with_deposit: bool, on_deposit: bool) -> tuple[int, int]:
    """An e-qaimə chosen for a payment: (from the bank, from the ƏDV deposit). With the
    deposit beside the bank, it pays the ƏDV and the bank the rest; the deposit account
    itself pays only the ƏDV (or everything when the e-qaimə has none)."""
    if with_deposit:
        return owed - vat, vat
    if on_deposit:
        return vat or owed, 0
    return 0, 0
