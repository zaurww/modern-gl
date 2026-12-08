"""Deleting the lines of a statement and bringing them back (D243): no question — the
toast's «Undo» takes a deletion back (D106); a line of the bank stays in the statement
crossed out, and a right click restores it or marks it a duplicate. The marked posted
lines go back to drafts the same way: «Undo» posts them again."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox

from modern_gl.application.bank import BulkPosted, Removed, StatementLine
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


def reasons(result: BulkPosted) -> str:
    """«№163: строка 1: не указан счёт» — a line for each operation left as it was."""
    return "\n".join(f"№{number}: {why}" for number, why in result.failed)
