"""An account the bank calls the company's own and the books have no bank account for
(D303): a loan account, a deposit. The company says once what the IBAN is — the GL account
its lines go to — and the lines that waited as transfers are posted there; the next
statement's lines to that IBAN go there by themselves. The rule is the book's (D277)."""

from __future__ import annotations

from dataclasses import dataclass, fields

from modern_gl.application.bank.bulk_commands import BankBulkCommands
from modern_gl.application.bank.operations import (
    OTHER,
    BankOperationInput,
    load_bank_operations,
)
from modern_gl.application.bank.waiting import waiting_transfers
from modern_gl.domain.errors import LedgerError, ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, transaction


@dataclass(frozen=True)
class IbanRule:
    iban: str
    account_id: int | None  # None — lines wait for it and nobody answered
    waiting: int  # the draft transfers that wait for the account


@dataclass(frozen=True)
class Answered:
    changed: int  # the waiting lines that got the account
    posted: int  # … and were posted; the rest say why not


def iban_rule(conn: Connection, company_id: int, iban: str) -> int | None:
    if not iban:
        return None
    row = conn.execute(
        "SELECT account_id FROM bank_operation_iban_accounts WHERE company_id = ? AND iban = ?",
        (company_id, iban),
    ).fetchone()
    return row["account_id"] if row else None


def lines_last_time(
    conn: Connection, company_id: int, iban: str, account_id: int
) -> tuple[int | None, tuple[int | None, ...]]:
    """Whom and what the latest posted line to `iban` on the rule's account named: the
    operation's counterparty and the line's subconto (a loan on 66 — the bank that gave
    it). Nothing posted yet — none: the first lines a person completes."""
    row = conn.execute(
        "SELECT o.counterparty_id, l.sc1, l.sc2, l.sc3 FROM bank_operations o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "JOIN bank_operation_lines l ON l.company_id = o.company_id AND l.operation_id = o.id "
        "WHERE o.company_id = ? AND o.party_iban = ? AND l.account_id = ? "
        "AND d.status = 'posted' ORDER BY d.doc_date DESC, d.number DESC, l.line_no LIMIT 1",
        (company_id, iban, account_id),
    ).fetchone()
    return (None, ()) if row is None else (row[0], (row["sc1"], row["sc2"], row["sc3"]))


def iban_rules(conn: Connection, company_id: int) -> list[IbanRule]:
    """The IBANs with a rule and those draft transfers wait for, by the IBAN."""
    rules = {
        r["iban"]: r["account_id"]
        for r in conn.execute(
            "SELECT iban, account_id FROM bank_operation_iban_accounts WHERE company_id = ?",
            (company_id,),
        )
    }
    waiting = list(waiting_transfers(conn, company_id).values())
    return [
        IbanRule(iban, rules.get(iban), waiting.count(iban)) for iban in sorted({*rules, *waiting})
    ]


class BankIbanRuleCommands(BankBulkCommands):
    def set_iban_account(self, company_id: int, iban: str, account_id: int | None) -> None:
        """The GL account the lines to `iban` go to; None — no rule: they wait as
        transfers for the account's statement, as before."""
        iban = "".join(iban.split()).upper()
        if not iban:
            raise ValidationError(tr("IBAN не указан"))
        with transaction(self.conn):
            was = iban_rule(self.conn, company_id, iban)
            if was == account_id:
                return
            self.conn.execute(
                "DELETE FROM bank_operation_iban_accounts WHERE company_id = ? AND iban = ?",
                (company_id, iban),
            )
            if account_id is not None:
                acc = self._account(company_id, account_id)
                if acc["is_group"] or not acc["active"]:
                    raise ValidationError(tr("Нужен активный счёт проводок"))
                self.conn.execute(
                    "INSERT INTO bank_operation_iban_accounts (company_id, iban, account_id) "
                    "VALUES (?, ?, ?)",
                    (company_id, iban, account_id),
                )
            self._audit(
                company_id, "bank_account_rule", 0, "update", {"iban": iban, "account": was}
            )

    def answer_iban(self, company_id: int, iban: str, account_id: int) -> Answered:
        """«Это не наш счёт в банке — это счёт такой-то»: the rule from now on, and the
        draft transfers that waited for the account go to it and are posted — a person
        answered what they are, nobody looked at each: the statement marks them."""
        ids = [i for i, named in waiting_transfers(self.conn, company_id).items() if named == iban]
        with transaction(self.conn):
            self.set_iban_account(company_id, iban, account_id)
            if ids:
                self.change_kind(company_id, ids, OTHER)
                self.set_line_account(company_id, ids, account_id)
            self.conn.executemany(  # one loaded before the IBAN was kept: it is known now
                "UPDATE bank_operations SET party_iban = ? WHERE company_id = ? AND id = ?",
                [(iban, company_id, i) for i in ids],
            )
        posted = 0
        for op in load_bank_operations(self.conn, company_id, ids).values():
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            try:
                with transaction(self.conn):
                    self.save_bank_operation(company_id, data, op.id, post=True)
                    self._set_note(company_id, op.id, "")
            except LedgerError as e:  # a closed period, a subconto the account asks for
                with transaction(self.conn):
                    self._set_note(company_id, op.id, str(e))
                continue
            posted += 1
        return Answered(len(ids), posted)
