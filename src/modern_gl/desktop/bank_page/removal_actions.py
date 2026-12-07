"""Deleting the lines of a statement and bringing them back (D-new): no question — the
toast's «Undo» takes a deletion back (D106); a line of the bank stays in the statement
crossed out, and a right click restores it or marks it a duplicate."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from modern_gl.application.bank import Removed, StatementLine
from modern_gl.desktop.reports_page import MenuAction, ReportPage
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr


class RemovalActions(ReportPage):
    """The hooks below are `BankActions`'."""

    def lines_shown(self) -> bool:
        raise NotImplementedError

    def marked(self) -> tuple[list[int], int]:
        raise NotImplementedError

    def delete_selected(self) -> None:
        """The marked lines deleted at once — loaded twice or by mistake: all of them or
        none (one in the closed period keeps them all). Other documents among them stay."""
        if self.s.read_only or not self.lines_shown():
            return
        operations, others = self.marked()
        if not operations:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
            return
        try:
            done = self.s.ledger.bank.remove_bank_operations(self.s.company_id, operations)
        except LedgerError as e:
            QMessageBox.warning(self, tr("Удалить"), tr("Ничего не удалено: {e}", e=str(e)))
            return
        self.model.ticked.clear()
        self.refresh()
        self.s.notify_undoable(removed_text(done, others), lambda: self._undo_removal(done))

    def _undo_removal(self, done: Removed) -> None:
        try:
            saved = self.s.ledger.bank.undo_removal(self.s.company_id, done)
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.refresh()
        self.s.notify(tr("Возвращено операций: {n}", n=len(saved)))

    def removed_actions(self, row: StatementLine) -> list[MenuAction | None]:
        """A right click on a removed line of the bank."""
        if self.s.read_only or row.removal_id is None:
            return []
        ids, duplicate = [row.removal_id], row.duplicate
        mark = tr("Не дубль: вернуть в недостающие") if duplicate else tr("Это дубль — не нужна")
        return [
            (tr("Восстановить"), lambda: self.restore_removed(ids)),
            (mark, lambda: self.mark_duplicates(ids, not duplicate)),
        ]

    def restore_removed(self, removal_ids: list[int]) -> None:
        try:
            saved = self.s.ledger.bank.restore_bank_operations(self.s.company_id, removal_ids)
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.refresh()
        self.s.notify(tr("Восстановлено операций: {n}", n=len(saved)))

    def mark_duplicates(self, removal_ids: list[int], duplicate: bool) -> None:
        try:
            self.s.ledger.bank.mark_removed_duplicates(self.s.company_id, removal_ids, duplicate)
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.refresh()


def removed_text(done: Removed, others: int = 0) -> str:
    """«Удалено операций: 3 · строк банка 2 — остались в выписке»."""
    text = tr("Удалено операций: {n}", n=len(done.kept) + len(done.gone))
    if done.kept:
        text += "  ·  " + tr("строк банка {n} — остались в выписке", n=len(done.kept))
    if others:
        text += "  ·  " + tr("других документов {n} — не тронуты", n=others)
    return text
