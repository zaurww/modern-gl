"""Where the bank's lines post, as the company says it (D294, «Hesab bağlantı kodları»):
the GL account of a built-in kind — a supplier, a customer, the payroll, a tax — and of a
tax by its budget code. No rule — the program's guess, as before: the first account of
the kind's type. A rule is the book's (D277, layer 3): the bank's facts do not change.
Before any rule — the fact: a payment goes to the account its debt lies on (D295)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from modern_gl.application.bank.balance import account_balance
from modern_gl.application.bank.operations import (
    CUSTOMER,
    IN,
    KIND_TYPES,
    OUT,
    SALARY,
    SUPPLIER,
    TAX,
)
from modern_gl.application.common import write_audit
from modern_gl.application.ledger.module import ModuleBase
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, transaction

RULE_KINDS = (SUPPLIER, CUSTOMER, SALARY, TAX)


@dataclass(frozen=True)
class KindRule:
    kind: str
    account_id: int | None  # the company's rule; None — none
    guess: int | None  # what the program takes without a rule


@dataclass(frozen=True)
class TaxRule:
    code: str  # the budget classification code
    name: str  # whom the latest payment with the code went to, as the bank named it
    account_id: int | None  # None — a code the books met and nobody answered yet


def first_account_of_type(conn: Connection, company_id: int, account_type: str) -> int | None:
    """The first active posting account of a type in the chart's order (60.1, 62.1)."""
    row = conn.execute(
        "SELECT id FROM accounts WHERE company_id = ? AND account_type = ? "
        "AND is_group = 0 AND active = 1 ORDER BY code IS NULL, code LIMIT 1",
        (company_id, account_type),
    ).fetchone()
    return row["id"] if row else None


def kind_rule(conn: Connection, company_id: int, kind: str) -> int | None:
    row = conn.execute(
        "SELECT account_id FROM bank_operation_kind_accounts WHERE company_id = ? AND kind = ?",
        (company_id, kind),
    ).fetchone()
    return row["account_id"] if row else None


def kind_rules(conn: Connection, company_id: int) -> list[KindRule]:
    """Every kind a rule may be given to, with the rule and the guess; a tax has no guess
    — which tax, only the user knows."""
    return [
        KindRule(
            kind,
            kind_rule(conn, company_id, kind),
            None if kind == TAX else first_account_of_type(conn, company_id, KIND_TYPES[kind]),
        )
        for kind in RULE_KINDS
    ]


def account_of_kind(conn: Connection, company_id: int, kind: str) -> int | None:
    """The account a line of `kind` goes to when nothing nearer says it (the user, the
    company's own kind, the counterparty's last time): the rule, else the guess."""
    found = kind_rule(conn, company_id, kind) if kind in RULE_KINDS else None
    return found or first_account_of_type(conn, company_id, KIND_TYPES[kind])


# a payment that settles a debt: to a supplier, from a customer
SETTLING = {(SUPPLIER, OUT), (CUSTOMER, IN)}


def debt_account(
    conn: Connection,
    company_id: int,
    counterparty_id: int,
    kind: str,
    direction: str,
    day: str,
    invoices: Collection[str] = (),
) -> int | None:
    """The settlement account the debt a payment settles lies on (D295) — a fact of the
    books, before any rule: of the e-qaimə it names, else the account of the kind's type
    the counterparty is owed most on (owes most on) at the day. None — no debt, or the
    payment settles nothing (a refund)."""
    if (kind, direction) not in SETTLING:
        return None
    payable = kind == SUPPLIER
    side, sc = ("credit", "ct") if payable else ("debit", "dt")
    numbers = sorted(set(invoices))
    marks = ", ".join("?" for _ in numbers)
    row = (
        conn.execute(
            f"SELECT a.id, SUM(p.amount) AS owed FROM postings p "
            f"JOIN documents d ON d.id = p.document_id AND d.status = 'posted' "
            f"JOIN layers l ON l.id = d.layer_id AND l.code = 'common' "
            f"JOIN accounts a ON a.company_id = p.company_id AND a.id = p.{side}_account_id "
            f"WHERE p.company_id = ? AND a.account_type = ? AND a.is_group = 0 AND a.active = 1 "
            f"AND d.doc_date <= ? AND ? IN (p.{sc}_sc1, p.{sc}_sc2, p.{sc}_sc3) "
            f"AND p.invoice IN ({marks}) "
            f"GROUP BY a.id ORDER BY owed DESC, a.code LIMIT 1",
            (company_id, KIND_TYPES[kind], day, counterparty_id, *numbers),
        ).fetchone()
        if numbers
        else None
    )
    if row is not None:
        return row["id"]
    best: tuple[int, int] | None = None
    for a in conn.execute(
        "SELECT id FROM accounts WHERE company_id = ? AND account_type = ? "
        "AND is_group = 0 AND active = 1 ORDER BY code IS NULL, code",
        (company_id, KIND_TYPES[kind]),
    ):
        balance = account_balance(conn, company_id, a["id"], counterparty_id, day)
        owed = -balance if payable else balance
        if owed > 0 and (best is None or owed > best[0]):
            best = (owed, a["id"])
    return best[1] if best else None


def tax_rule(conn: Connection, company_id: int, code: str) -> int | None:
    if not code:
        return None
    row = conn.execute(
        "SELECT account_id FROM bank_operation_tax_accounts WHERE company_id = ? AND tax_code = ?",
        (company_id, code),
    ).fetchone()
    return row["account_id"] if row else None


def tax_account(conn: Connection, company_id: int, code: str) -> int | None:
    """The account of a tax by the company's rules: of its budget code, else of the kind
    (a tax whose code says nothing). None — no rule: as last time, or the user says."""
    return tax_rule(conn, company_id, code) or kind_rule(conn, company_id, TAX)


def tax_rules(conn: Connection, company_id: int) -> list[TaxRule]:
    """The budget codes with a rule and those the bank's operations carry, by the code."""
    names = {
        r["tax_code"]: r["name"]
        for r in conn.execute(
            "SELECT o.tax_code, COALESCE(NULLIF(o.party_name, ''), d.memo, '') AS name "
            "FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = ? AND o.tax_code <> '' ORDER BY d.doc_date, d.number",
            (company_id,),
        )
    }
    rules = {
        r["tax_code"]: r["account_id"]
        for r in conn.execute(
            "SELECT tax_code, account_id FROM bank_operation_tax_accounts WHERE company_id = ?",
            (company_id,),
        )
    }
    return [
        TaxRule(code, names.get(code, ""), rules.get(code)) for code in sorted({*names, *rules})
    ]


class BankAccountRuleCommands(ModuleBase):
    def set_kind_account(self, company_id: int, kind: str, account_id: int | None) -> None:
        """The GL account the lines of a built-in kind go to; None — the program's guess."""
        if kind not in RULE_KINDS:
            raise ValidationError(tr("Неверный тип операции"))
        with transaction(self.conn):
            was = kind_rule(self.conn, company_id, kind)
            if was == account_id:
                return
            self.conn.execute(
                "DELETE FROM bank_operation_kind_accounts WHERE company_id = ? AND kind = ?",
                (company_id, kind),
            )
            if account_id is not None:
                self._posting_account(company_id, account_id)
                self.conn.execute(
                    "INSERT INTO bank_operation_kind_accounts (company_id, kind, account_id) "
                    "VALUES (?, ?, ?)",
                    (company_id, kind, account_id),
                )
            self._rule_note(company_id, {"kind": kind, "account": was})

    def set_tax_account(self, company_id: int, code: str, account_id: int | None) -> None:
        """The GL account a tax with the budget code is paid to; None — no rule."""
        code = code.strip()
        if not code:
            raise ValidationError(tr("Код бюджета не указан"))
        with transaction(self.conn):
            was = tax_rule(self.conn, company_id, code)
            if was == account_id:
                return
            self.conn.execute(
                "DELETE FROM bank_operation_tax_accounts WHERE company_id = ? AND tax_code = ?",
                (company_id, code),
            )
            if account_id is not None:
                self._posting_account(company_id, account_id)
                self.conn.execute(
                    "INSERT INTO bank_operation_tax_accounts (company_id, tax_code, account_id) "
                    "VALUES (?, ?, ?)",
                    (company_id, code, account_id),
                )
            self._rule_note(company_id, {"tax_code": code, "account": was})

    def _tax_noted(
        self, company_id: int, document: int, code: str, chosen: int | None = None
    ) -> None:
        """A loaded payment to the budget keeps its budget code; the account a person
        chose for it in the load's check is the rule from now on (D294)."""
        if not code:
            return
        self.conn.execute(
            "UPDATE bank_operations SET tax_code = ? WHERE company_id = ? AND document_id = ?",
            (code, company_id, document),
        )
        if chosen is not None:
            self.set_tax_account(company_id, code, chosen)

    def _posting_account(self, company_id: int, account_id: int) -> None:
        acc = self._account(company_id, account_id)  # the company's own: else NotFoundError
        if acc["is_group"] or not acc["active"]:
            raise ValidationError(tr("Нужен активный счёт проводок"))

    def _rule_note(self, company_id: int, was: dict) -> None:
        write_audit(self.conn, company_id, self.ledger.actor, "bank_account_rule", 0, "update", was)
