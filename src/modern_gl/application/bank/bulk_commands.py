"""Many bank operations changed at once — the lines a search of the bank page left and
the user ticked (D256): another counterparty, another kind of operation,
another element of a directory on the lines (an expense item, a contract). All of them
or none, in one transaction: a posted operation is posted again in place and keeps its
number (D32) — one in the closed period keeps them all, and the message names it; the
audit trail keeps what each one had."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields, replace

from modern_gl.application.bank.account_rules import kind_rule
from modern_gl.application.bank.commands import BankCommands
from modern_gl.application.bank.operation_types import operation_type, typed_operations
from modern_gl.application.bank.operations import (
    CASH_KINDS,
    FEE,
    KIND_NAMES,
    KIND_TYPES,
    OTHER,
    TAX,
    TRANSFER,
    VAT_DEPOSIT_KINDS,
    WITH_COUNTERPARTY,
    BankLine,
    BankOperation,
    BankOperationInput,
    load_bank_operations,
)
from modern_gl.application.common import account_kinds, moved_subconto, pad_subconto
from modern_gl.domain.accounts import BANK_FEE
from modern_gl.domain.errors import NotFoundError, ValidationError
from modern_gl.i18n import tr, trd
from modern_gl.infrastructure.db import transaction


class BankBulkCommands(BankCommands):
    def change_counterparty(
        self, company_id: int, operation_ids: Sequence[int], counterparty_id: int
    ) -> int:
        """The marked operations are with `counterparty_id`: on every line its place of
        the counterparty, a contract of the former one cleared (a common one stays).
        How many operations changed."""
        new = self._subconto_value(company_id, counterparty_id)
        changed = 0
        with transaction(self.conn):
            for op in self._operations(company_id, operation_ids):
                if op.counterparty_id == counterparty_id:
                    continue
                if op.kind not in WITH_COUNTERPARTY:
                    raise ValidationError(
                        tr(
                            "№{n}: у операции вида «{kind}» нет контрагента",
                            n=op.number,
                            kind=tr(KIND_NAMES[op.kind]),
                        )
                    )
                lines = tuple(
                    replace(line, subconto=self._for_party(company_id, line, new["kind_id"], new))
                    for line in op.lines
                )
                self._save_again(company_id, op, lines=lines, counterparty_id=counterparty_id)
                self._audit(
                    company_id,
                    "bank_operation",
                    op.id,
                    "update",
                    {"counterparty": [op.counterparty_id, counterparty_id]},
                )
                changed += 1
        return changed

    def change_kind(
        self,
        company_id: int,
        operation_ids: Sequence[int],
        kind: str,
        type_id: int | None = None,
    ) -> int:
        """The marked operations are of `kind` («Прочее» → «Поставщик»): a line whose
        account is not of the kind's type goes to the kind's account (60, 62, 70, the
        only tax account, the fee account of the settings) with what of its subconto
        fits there; «Прочее» keeps the lines. A kind without a counterparty drops it.
        `type_id` — the company's own kind under it (D282): its account, when it has one,
        takes the lines. How many operations changed."""
        if kind not in KIND_NAMES:
            raise ValidationError(tr("неизвестный вид операции: {kind}", kind=kind))
        if kind == TRANSFER:
            raise ValidationError(
                tr("перевод между своими счетами — по одной операции: у каждой свой счёт")
            )
        own = None if type_id is None else operation_type(self.conn, company_id, type_id)
        if own is not None and own.nature != kind:
            raise ValidationError(tr("Неверный тип операции"))
        changed = 0
        with transaction(self.conn):
            exact = own is not None and own.account_id is not None
            target = own.account_id if own and exact else self._kind_account(company_id, kind)
            typed = typed_operations(self.conn, company_id, operation_ids)
            for op in self._operations(company_id, operation_ids):
                if op.kind == kind and typed.get(op.id) == type_id:
                    continue
                self._require_place_kind(company_id, op, kind)
                lines = op.lines
                if target is not None:
                    lines = tuple(
                        self._to_kind(company_id, line, target, kind, exact) for line in lines
                    )
                party = op.counterparty_id if kind in WITH_COUNTERPARTY else None
                self._save_again(company_id, op, lines=lines, kind=kind, counterparty_id=party)
                self._set_type(company_id, op.id, type_id)
                self._audit(
                    company_id, "bank_operation", op.id, "update", {"kind": [op.kind, kind]}
                )
                changed += 1
        return changed

    def set_line_account(
        self, company_id: int, operation_ids: Sequence[int], account_id: int
    ) -> int:
        """The lines of the operations go to `account_id` — the answer to «счёт не выбран»
        on a draft's own line: what of a line's subconto fits the account stays. An
        operation in several parts is refused: each part has its account («Разделить»).
        How many operations changed."""
        new = self._account(company_id, account_id)
        changed = 0
        with transaction(self.conn):
            for op in self._operations(company_id, operation_ids):
                if len(op.lines) > 1:
                    raise ValidationError(
                        tr("№{n} — в нескольких частях: счёт части — в «Разделить»", n=op.number)
                    )
                if all(line.account_id == account_id for line in op.lines):
                    continue
                lines = tuple(self._to_account(company_id, line, new) for line in op.lines)
                self._save_again(company_id, op, lines=lines)
                before = [line.account_id for line in op.lines]
                self._audit(
                    company_id, "bank_operation", op.id, "update", {"account": [before, account_id]}
                )
                changed += 1
        return changed

    def change_line_value(
        self, company_id: int, operation_ids: Sequence[int], value_id: int
    ) -> int:
        """Every line of the marked operations whose account keeps the directory of
        `value_id` (an expense item on 26, a contract on 60.1) takes it; a contract of
        another counterparty is refused. How many operations changed."""
        value = self._subconto_value(company_id, value_id)
        changed = 0
        with transaction(self.conn):
            for op in self._operations(company_id, operation_ids):
                owner = value["owner_id"]
                if owner is not None and op.counterparty_id not in (None, owner):
                    raise ValidationError(
                        tr(
                            "№{n}: «{name}» — другого контрагента",
                            n=op.number,
                            name=value["name"],
                        )
                    )
                lines = tuple(self._with_value(company_id, line, value) for line in op.lines)
                if lines == tuple(op.lines):
                    continue
                self._save_again(company_id, op, lines=lines)
                before = sorted({v for x in op.lines for v in pad_subconto(x.subconto) if v})
                self._audit(
                    company_id,
                    "bank_operation",
                    op.id,
                    "update",
                    {"subconto": [before, value_id]},
                )
                changed += 1
        return changed

    # ---- internals --------------------------------------------------------------------

    def _operations(self, company_id: int, operation_ids: Sequence[int]) -> list[BankOperation]:
        found = load_bank_operations(self.conn, company_id, operation_ids)
        missing = [i for i in operation_ids if i not in found]
        if missing:
            raise NotFoundError(tr("документ {id} не найден", id=missing[0]))
        return [found[i] for i in dict.fromkeys(operation_ids)]

    def _save_again(self, company_id: int, op: BankOperation, **changes: object) -> None:
        """The operation saved with `changes`, as it was otherwise: a posted one posted
        again (its number and «checked» stay), a draft a draft."""
        data = BankOperationInput(
            **{f.name: getattr(op, f.name) for f in fields(BankOperationInput)}
        )
        data = replace(data, **changes)  # type: ignore[arg-type]
        self.save_bank_operation(company_id, data, op.id, post=op.status == "posted")

    def _for_party(self, company_id: int, line: BankLine, kind_id: int, new) -> tuple:
        """The line's subconto without the former counterparty and its contracts: the
        place of a counterparty is filled with the new one when saved."""
        if line.account_id is None:
            return tuple(line.subconto)
        kinds = account_kinds(self._account(company_id, line.account_id))
        result: list[int | None] = []
        for kind, value_id in zip(kinds, pad_subconto(line.subconto), strict=True):
            if value_id is None or kind == kind_id:
                result.append(None)
                continue
            owner = self._subconto_value(company_id, value_id)["owner_id"]
            result.append(None if owner is not None and owner != new["id"] else value_id)
        return tuple(result)

    def _kind_account(self, company_id: int, kind: str) -> int | None:
        """The account a line of `kind` goes to; None — «Прочее», the lines stay."""
        if kind == OTHER:
            return None
        if kind == FEE:
            found = self.ledger.account_role(company_id, BANK_FEE)
            if found is None:
                raise ValidationError(tr("в настройках банка не указан счёт комиссии"))
            return found
        account_type = KIND_TYPES[kind]
        if kind == TAX:
            found = kind_rule(self.conn, company_id, TAX)
            found = found or self._only_account_of_type(company_id, account_type)
            if found is None:
                raise ValidationError(
                    tr("налоговых счетов несколько — счёт выберите: «Сменить счёт у отмеченных»")
                )
            return found
        found = self._account_of_kind(company_id, kind)
        if found is None:
            raise ValidationError(
                tr("на плане счетов нет счёта для вида «{kind}»", kind=tr(KIND_NAMES[kind]))
            )
        return found

    def _set_type(self, company_id: int, operation_id: int, type_id: int | None) -> None:
        """The company's own kind of the operation (D282); None — it has none."""
        self.conn.execute(
            "DELETE FROM bank_operation_typed WHERE company_id = ? AND operation_id = ?",
            (company_id, operation_id),
        )
        if type_id is not None:
            self.conn.execute(
                "INSERT INTO bank_operation_typed (company_id, operation_id, type_id) "
                "VALUES (?, ?, ?)",
                (company_id, operation_id, type_id),
            )

    def _to_account(self, company_id: int, line: BankLine, new) -> BankLine:
        subconto: tuple[int | None, ...] = (None, None, None)
        if line.account_id is not None:
            old = self._account(company_id, line.account_id)
            subconto = moved_subconto(old, new, line.subconto)
        return replace(line, account_id=new["id"], subconto=subconto)

    def _to_kind(
        self, company_id: int, line: BankLine, target: int, kind: str, exact: bool = False
    ) -> BankLine:
        """`exact` — the account of the company's own kind: the line goes there whatever
        account of the type it was on."""
        new = self._account(company_id, target)
        if line.account_id is not None:
            old = self._account(company_id, line.account_id)
            same_type = kind != FEE and old["account_type"] == new["account_type"]
            if old["id"] == target or (same_type and not exact):
                return line  # 60.2 for a supplier stays 60.2
            subconto = moved_subconto(old, new, line.subconto)
        else:
            subconto = (None, None, None)
        if kind == FEE and not any(subconto):
            subconto = self.named_subconto(company_id, target, trd("Комиссия банка"))
        return replace(line, account_id=target, subconto=subconto)

    def _require_place_kind(self, company_id: int, op: BankOperation, kind: str) -> None:
        if op.account_id is None:
            return
        place_type = self._account(company_id, op.account_id)["account_type"]
        if place_type == "vat_deposit" and kind not in VAT_DEPOSIT_KINDS:
            raise ValidationError(
                tr("№{n}: с депозитного счёта ƏDV платится только ƏDV", n=op.number)
            )
        if place_type == "cash" and kind not in CASH_KINDS:
            raise ValidationError(tr("№{n}: в кассе нет комиссии банка", n=op.number))

    def _with_value(self, company_id: int, line: BankLine, value) -> BankLine:
        if line.account_id is None:
            return line
        kinds = account_kinds(self._account(company_id, line.account_id))
        if value["kind_id"] not in kinds:
            return line
        subconto = tuple(
            value["id"] if kind == value["kind_id"] else v
            for kind, v in zip(kinds, pad_subconto(line.subconto), strict=True)
        )
        if subconto == pad_subconto(line.subconto):
            return line
        return replace(line, subconto=subconto)
