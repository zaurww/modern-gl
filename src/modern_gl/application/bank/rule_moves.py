"""A rule of «Коды привязки счетов» changed after the bank was loaded (D298): the
operations of the open period it speaks of — a tax by its budget code, the payroll, the
company's own kind, the bank's fee — that stand on another account, or wait for one, are
found and, when the user says so, moved: a posted one is posted again, a draft stays a
draft, the former lines stay in the journal of actions. A closed period keeps what it has
(D5). A supplier's or a customer's payment is not moved: it follows its debt (D295)."""

from __future__ import annotations

from dataclasses import fields, replace

from modern_gl.application.bank.commands import BankCommands
from modern_gl.application.bank.fee_moves import fees_elsewhere
from modern_gl.application.bank.operations import (
    SALARY,
    TAX,
    BankOperationInput,
    load_bank_operations,
)
from modern_gl.domain.accounts import BANK_FEE
from modern_gl.infrastructure.db import Connection, transaction

# an operation's line of the open period that is not on the account `r` names
_LINES = (
    "SELECT DISTINCT l.account_id AS old, r.account_id AS new, o.id FROM bank_operations o "
    "JOIN documents d ON d.id = o.document_id "
    "JOIN bank_operation_lines l ON l.company_id = o.company_id AND l.operation_id = o.id "
    "JOIN companies c ON c.id = o.company_id {rule} "
    "WHERE o.company_id = ? AND (l.account_id IS NULL OR l.account_id <> r.account_id) "
    "AND (c.closed_through IS NULL OR d.doc_date > c.closed_through) {which} "
    "ORDER BY o.id"
)
_BY_CODE = (
    "JOIN bank_operation_tax_accounts r ON r.company_id = o.company_id AND r.tax_code = o.tax_code",
    f"AND o.kind = '{TAX}'",
)
_BY_KIND = (  # the payroll; a tax whose budget code has no rule of its own
    "JOIN bank_operation_kind_accounts r ON r.company_id = o.company_id AND r.kind = o.kind",
    f"AND (o.kind = '{SALARY}' OR (o.kind = '{TAX}' AND NOT EXISTS (SELECT 1 "
    "FROM bank_operation_tax_accounts x WHERE x.company_id = o.company_id "
    "AND x.tax_code = o.tax_code)))",
)
_BY_OWN = (
    "JOIN bank_operation_typed t ON t.company_id = o.company_id AND t.operation_id = o.id "
    "JOIN bank_operation_type_accounts r ON r.company_id = t.company_id "
    "AND r.type_id = t.type_id",
    "",
)

Moves = dict[tuple[int | None, int], list[int]]  # (the account now, the rule's) → operations


def rule_misfits(conn: Connection, company_id: int, fee_account: int | None) -> Moves:
    """The operations of the open period that are not where the rules say."""
    found: Moves = {}
    for rule, which in (_BY_CODE, _BY_KIND, _BY_OWN):
        for r in conn.execute(_LINES.format(rule=rule, which=which), (company_id,)):
            found.setdefault((r["old"], r["new"]), []).append(r["id"])
    if fee_account is not None:
        for old, ids in fees_elsewhere(conn, company_id, fee_account).items():
            found.setdefault((old, fee_account), []).extend(ids)
    return found


def misfit_count(moves: Moves) -> int:
    return len({op for ids in moves.values() for op in ids})


class BankRuleMoveCommands(BankCommands):
    def move_to_rules(self, company_id: int) -> int:
        """Every operation of the open period that a rule speaks of goes to the rule's
        account — all or none. How many operations changed."""
        with transaction(self.conn):
            fee = self.ledger.account_role(company_id, BANK_FEE)
            moves = rule_misfits(self.conn, company_id, fee)
            for (old, new), ids in moves.items():
                if old is None:
                    self._fill_line_account(company_id, ids, new)
                else:
                    self.change_line_account(company_id, ids, old, new)
            return misfit_count(moves)

    def _fill_line_account(self, company_id: int, operation_ids: list[int], new_id: int) -> None:
        """The lines that wait for an account get it; the operation stays as it was."""
        operations = load_bank_operations(self.conn, company_id, operation_ids)
        for op in operations.values():
            lines = tuple(
                replace(line, account_id=new_id) if line.account_id is None else line
                for line in op.lines
            )
            data = BankOperationInput(
                **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
            )
            self.save_bank_operation(
                company_id, replace(data, lines=lines), op.id, post=op.status == "posted"
            )
