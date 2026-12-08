"""The marked lines of the bank changed at once (D-new-bank-search): the search leaves the
lines of one name, «Отметить найденные» ticks them, and «⋯» gives them another
counterparty, kind of operation, expense item or contract — one scenario of the bank
(`BankModule`), all of them or none."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import QDialog

from modern_gl.application.bank import (
    KINDS,
    TRANSFER,
    load_bank_operations,
)
from modern_gl.desktop.bank_page.bulk_dialog import BulkChangeDialog, Items
from modern_gl.desktop.bank_page.removal_actions import RemovalActions
from modern_gl.desktop.widgets import MenuItem
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr

# directories a line's element is changed in here: not the counterparty (its own action)
# and not the bank account (the line is moved for that)
_OWN_ACTIONS = ("counterparty", "bank_account")


class BulkActions(RemovalActions):
    def bulk_items(self) -> list[MenuItem]:
        return [
            (tr("Сменить контрагента у отмеченных…"), self.change_counterparty_selected),
            (tr("Сменить вид операции у отмеченных…"), self.change_kind_selected),
            (tr("Статья, договор у отмеченных…"), self.change_value_selected),
        ]

    def change_counterparty_selected(self) -> None:
        catalog = self.s.catalog
        kind = next((k for k, c in catalog.kind_codes.items() if c == "counterparty"), None)
        operations = self._operations()
        if not operations or kind is None:
            return
        items = [(v.label, v.id) for v in catalog.values(kind)]
        dialog = BulkChangeDialog(
            tr("Сменить контрагента"), tr("Контрагент"), items, self._hint(operations), self
        )
        self._run(
            dialog,
            lambda chosen: self.s.ledger.bank.change_counterparty(
                self.s.company_id, operations, chosen
            ),
        )

    def change_kind_selected(self) -> None:
        operations = self._operations()
        if not operations:
            return
        items = [(tr(name), kind) for kind, name in KINDS if kind != TRANSFER]
        hint = (
            self._hint(operations)
            + " "
            + tr("Строки уйдут на счёт вида (60, 62, 70…), «Прочее» оставит их как есть.")
        )
        dialog = BulkChangeDialog(tr("Сменить вид операции"), tr("Вид операции"), items, hint, self)
        self._run(
            dialog,
            lambda chosen: self.s.ledger.bank.change_kind(self.s.company_id, operations, chosen),
        )

    def change_value_selected(self) -> None:
        """An element of a directory on the lines' accounts: an expense item, a contract
        (of the one counterparty of the marked lines, or common)."""
        operations = self._operations()
        if not operations:
            return
        catalog = self.s.catalog
        found = load_bank_operations(self.s.conn, self.s.company_id, operations)
        kinds: dict[int, None] = {}
        for op in found.values():
            for line in op.lines:
                account = catalog.accounts.get(line.account_id or 0)
                for kind in account.sc_kinds if account else ():
                    if kind is not None and catalog.kind_codes.get(kind) not in _OWN_ACTIONS:
                        kinds[kind] = None
        if not kinds:
            self.s.notify(tr("У счетов отмеченных строк нет справочников"))
            return
        parties = {op.counterparty_id for op in found.values()}
        owner = next(iter(parties)) if len(parties) == 1 else None

        def items_of(kind: object) -> Items:
            assert isinstance(kind, int)
            return [(v.label, v.id) for v in catalog.values(kind, owner)]

        dialog = BulkChangeDialog(
            tr("Статья, договор у отмеченных"),
            tr("Элемент"),
            [],
            self._hint(operations) + " " + tr("Строкам, у счёта которых нет справочника, — нет."),
            self,
            directories=[(catalog.kinds[k], k) for k in kinds],
            items_of=items_of,
        )
        self._run(
            dialog,
            lambda chosen: self.s.ledger.bank.change_line_value(
                self.s.company_id, operations, chosen
            ),
        )

    def _operations(self) -> list[int]:
        """The marked bank operations; none — says so."""
        if self.s.read_only or not self.lines_shown():
            return []
        operations, _others = self.marked()
        if not operations:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
        return operations

    @staticmethod
    def _hint(operations: list[int]) -> str:
        return tr(
            "Отмечено операций: {n}. Каждая сохранит номер и статус, проведённая будет "
            "проведена заново; прежний вид — в журнале действий.",
            n=len(operations),
        )

    def _run(self, dialog: BulkChangeDialog, change: Callable[[Any], int]) -> None:
        if dialog.exec() != QDialog.DialogCode.Accepted or (chosen := dialog.chosen()) is None:
            return
        try:
            n = change(chosen)
        except LedgerError as e:
            self.s.notify(tr("Ничего не изменено: {e}", e=str(e)))
            return
        self.s.notify(tr("Изменено операций: {n}", n=n))
        self.model.ticked.clear()
        self.refresh()
