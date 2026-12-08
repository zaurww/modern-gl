"""Deleting the lines of a statement and bringing them back (D243): no question — the
toast's «Undo» takes a deletion back (D106); a line of the bank stays among the statement's
«Удалённые» crossed out, and a right click restores it or marks it a duplicate; deleted
«as duplicates» it is quiet from the start. What can be done with the marked lines — one
menu: «Отмечено: N», a right click on a line, «⋯» (D255). The marked posted
lines go back to drafts the same way: «Undo» posts them again. Lines of a file loaded into
the wrong account go without a trace (D248), «Undo» writes them back."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QMessageBox

from modern_gl.application.bank import BulkPosted, NotThisAccount, Removed, StatementLine
from modern_gl.desktop.reports_page import MenuAction, ReportPage
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr


class RemovalActions(ReportPage):
    """The hooks below are `BankActions`'."""

    def lines_shown(self) -> bool:
        raise NotImplementedError

    def marked(self) -> tuple[list[int], int]:
        raise NotImplementedError

    def marked_lines(self) -> list[StatementLine]:
        raise NotImplementedError

    def post_selected(self) -> None:
        raise NotImplementedError

    def move_selected(self) -> None:
        raise NotImplementedError

    def change_account_selected(self) -> None:
        raise NotImplementedError

    def bulk_items(self) -> list[tuple[str, Callable[[], None]]]:  # BulkActions (D256)
        raise NotImplementedError

    def marked_items(self) -> list[tuple[str, Callable[[], None]] | None]:
        """What is done with the marked lines (without ticks — the line under the cursor):
        the button «Отмечено: N», a right click on a line and «⋯» show the same."""
        return [
            (tr("Провести отмеченные"), self.post_selected),
            (tr("Вернуть отмеченные в черновики"), self.unpost_selected),
            (tr("Перенести отмеченные на другой счёт…"), self.move_selected),
            (tr("Сменить счёт у отмеченных…"), self.change_account_selected),
            *self.bulk_items(),
            None,
            (tr("Удалить отмеченные  Del"), self.delete_selected),
            (tr("Удалить как дубли — загружены дважды"), self.delete_duplicates),
            (tr("Не этот счёт — убрать отмеченные"), self.not_this_marked),
        ]

    def delete_duplicates(self) -> None:
        self.delete_selected(duplicate=True)

    def delete_selected(self, duplicate: bool = False) -> None:
        """The marked lines deleted at once — loaded twice or by mistake: all of them or
        none (one in the closed period keeps them all). Other documents among them stay.
        `duplicate` — the bank's lines are kept as duplicates: no money missing, no red."""
        if self.s.read_only or not self.lines_shown():
            return
        operations, others = self.marked()
        if not operations:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
            return
        try:
            done = self.s.ledger.bank.remove_bank_operations(
                self.s.company_id, operations, duplicate
            )
        except LedgerError as e:
            QMessageBox.warning(self, tr("Удалить"), tr("Ничего не удалено: {e}", e=str(e)))
            return
        self.model.ticked.clear()
        self.refresh()
        text = removed_text(done, others, duplicate)
        self.s.notify_undoable(text, lambda: self._undo_removal(done))

    def not_this_marked(self) -> None:
        self.not_this_account()

    def not_this_account(self, removal_ids: list[int] | None = None) -> None:
        """The marked lines of a bank's file — loaded into this account by mistake — go
        with no trace, crossed-out ones too; the bank's balances and the IBAN their file
        wrote go with them. All or none."""
        if self.s.read_only or not self.lines_shown():
            return
        operations: list[int] = []
        if removal_ids is None:  # the marked lines; else one crossed out, by its right click
            operations = self.marked()[0]
            removal_ids = [x.removal_id for x in self.marked_lines() if x.removal_id is not None]
        if not operations and not removal_ids:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
            return
        try:
            done = self.s.ledger.bank.remove_not_this_account(
                self.s.company_id, operations, removal_ids
            )
        except LedgerError as e:
            QMessageBox.warning(self, tr("Не этот счёт"), tr("Ничего не убрано: {e}", e=str(e)))
            return
        self.model.ticked.clear()
        self.refresh()
        self.s.notify_undoable(not_this_text(done), lambda: self._undo_not_this(done))

    def _undo_not_this(self, done: NotThisAccount) -> None:
        try:
            saved = self.s.ledger.bank.undo_not_this_account(self.s.company_id, done)
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.refresh()
        self.s.notify(tr("Возвращено операций: {n}", n=len(saved)))

    def unpost_selected(self) -> None:
        """The marked posted bank operations are drafts again, the latest first; one in
        the closed period stays posted and says why."""
        if self.s.read_only or not self.lines_shown():
            return
        operations, _others = self.marked()
        done = self.s.ledger.bank.unpost_bank_operations(self.s.company_id, operations)
        if not done.posted and not done.failed:
            self.s.notify(tr("Отметьте проведённые банковские операции галочкой"))
            return
        self.model.ticked.clear()
        self.refresh()
        text = tr("Возвращено в черновики: {n}", n=len(done.posted))
        if done.posted:
            self.s.notify_undoable(text, lambda: self._post_again(done))
        else:
            self.s.notify(text)
        if done.failed:
            QMessageBox.warning(
                self,
                tr("Вернуть в черновики"),
                tr(
                    "Остались проведёнными: {n}\n\n{reasons}",
                    n=len(done.failed),
                    reasons=reasons(done),
                ),
            )

    def _post_again(self, done: BulkPosted) -> None:
        """«Undo»: what went back to drafts is posted again."""
        again = self.s.ledger.bank.post_bank_operations(self.s.company_id, done.posted)
        self.refresh()
        self.s.notify(tr("Проведено: {n}", n=len(again.posted)))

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
            (tr("Не этот счёт — убрать"), lambda: self.not_this_account(ids)),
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


def removed_text(done: Removed, others: int = 0, duplicate: bool = False) -> str:
    """«Удалено операций: 3 · строк банка 2 — в «Удалённых» выписки»."""
    text = tr("Удалено операций: {n}", n=len(done.kept) + len(done.gone))
    if done.kept and duplicate:
        text += "  ·  " + tr("строк банка {n} — дубли", n=len(done.kept))
    elif done.kept:
        text += "  ·  " + tr("строк банка {n} — в «Удалённых» выписки", n=len(done.kept))
    if others:
        text += "  ·  " + tr("других документов {n} — не тронуты", n=others)
    return text


def not_this_text(done: NotThisAccount) -> str:
    """«Убрано строк банка: 2 · остаток банка снят за 2 дн. · IBAN счёта снят»."""
    text = tr("Убрано строк банка: {n}", n=len(done.operations) + len(done.removals))
    if done.closings:
        text += "  ·  " + tr("остаток банка снят за {n} дн.", n=len(done.closings))
    if done.ibans:
        text += "  ·  " + tr("IBAN счёта снят")
    return text


def reasons(result: BulkPosted) -> str:
    """«№163: строка 1: не указан счёт» — a line for each operation left as it was."""
    return "\n".join(f"№{number}: {why}" for number, why in result.failed)
