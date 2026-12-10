"""One line of a statement corrected where it stands (F2): its day, its text, whom it is
with — and its amount, when a person typed the line. What the bank said stays (D243): a
line loaded from the bank keeps its amount; what it paid is «Разделить», not this. One
transaction; a posted line is posted again in place and keeps its number (D32), a draft
stays a draft; the audit trail keeps what the line had."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from modern_gl.application.bank.bulk_commands import BankBulkCommands
from modern_gl.application.bank.operations import (
    KIND_NAMES,
    WITH_COUNTERPARTY,
    BankLine,
    BankOperation,
    load_bank_operation,
)
from modern_gl.domain.errors import ValidationError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import transaction


class BankEditCommands(BankBulkCommands):
    def correct_bank_line(
        self,
        company_id: int,
        operation_id: int,
        *,
        doc_date: str,
        memo: str,
        counterparty_id: int | None,
        amount: int | None = None,
    ) -> bool:
        """The line with another day, text, counterparty (None keeps the one it has) and
        amount (None keeps it; only of a line typed by hand, in one part). Whether
        anything changed."""
        try:
            date.fromisoformat(doc_date)
        except ValueError as e:
            raise ValidationError(tr("Неверная дата")) from e
        with transaction(self.conn):
            op = load_bank_operation(self.conn, company_id, operation_id)
            lines = self._with_amount(op, amount)
            party = op.counterparty_id if counterparty_id is None else counterparty_id
            if party is not None and party != op.counterparty_id:
                lines = self._with_party(company_id, op, lines, party)
            was = {
                "date": op.doc_date,
                "memo": op.memo,
                "counterparty": op.counterparty_id,
                "amount": op.total,
            }
            now = {
                "date": doc_date,
                "memo": memo.strip(),
                "counterparty": party,
                "amount": sum(x.amount for x in lines),
            }
            changed = {k: [was[k], now[k]] for k in was if was[k] != now[k]}
            if not changed:
                return False
            self._save_again(
                company_id,
                op,
                doc_date=doc_date,
                memo=memo.strip(),
                counterparty_id=party,
                lines=lines,
            )
            if op.status == "posted":  # a person corrected it: seen
                self._set_checked(company_id, op.id, True)
                self._set_note(company_id, op.id, "")
            self._audit(company_id, "bank_operation", op.id, "update", changed)
        return True

    def _with_amount(self, op: BankOperation, amount: int | None) -> tuple[BankLine, ...]:
        lines = tuple(op.lines)
        if amount is None or amount == op.total:
            return lines
        if op.bank_amount is not None:
            raise ValidationError(
                tr(
                    "По банку {bank} — сумма строки банка не меняется",
                    bank=format_minor(op.bank_amount),
                )
            )
        if amount <= 0:
            raise ValidationError(tr("Впишите сумму"))
        if len(lines) != 1:
            raise ValidationError(tr("Строка разделена на части — сумму меняйте в «Разделить»"))
        return (replace(lines[0], amount=amount),)

    def _with_party(
        self, company_id: int, op: BankOperation, lines: tuple[BankLine, ...], party: int
    ) -> tuple[BankLine, ...]:
        if op.kind not in WITH_COUNTERPARTY:
            raise ValidationError(
                tr(
                    "№{n}: у операции вида «{kind}» нет контрагента",
                    n=op.number,
                    kind=tr(KIND_NAMES[op.kind]),
                )
            )
        new = self._subconto_value(company_id, party)
        return tuple(
            replace(x, subconto=self._for_party(company_id, x, new["kind_id"], new)) for x in lines
        )
