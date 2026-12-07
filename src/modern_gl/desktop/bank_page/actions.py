"""The bank page's actions (D47, D78): its one «⋯» (D86), a new statement or account, the
ƏDV deposit from the portal and against it (D112, D118), statements from the bank's files
(D146), a new operation, the marked lines moved to another account or deleted. `BankPage`
builds the levels and shows them."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, timedelta

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QFileDialog, QMenu, QMessageBox, QPushButton, QWidget

from modern_gl.application.bank import (
    BankAccount,
    BankOperationInput,
    BankPlace,
    BankStatement,
    BulkPosted,
    StatementLine,
    transfer_targets,
)
from modern_gl.application.bank.operations import load_bank_operation
from modern_gl.application.queries import document_owner
from modern_gl.desktop.bank_page.cash_papers import save_cash_book, save_cash_order
from modern_gl.desktop.bank_page.change_account import ChangeAccountDialog
from modern_gl.desktop.bank_page.customs_payment import CustomsPaymentDialog
from modern_gl.desktop.bank_page.deposit_reconcile import DepositReconcileDialog
from modern_gl.desktop.bank_page.dialogs import BankAccountDialog, PeriodDialog
from modern_gl.desktop.bank_page.entry import ONE, TWO
from modern_gl.desktop.bank_page.file_dialog import BankFileDialog
from modern_gl.desktop.bank_page.offset_dialog import AdvanceOffsetDialog
from modern_gl.desktop.bank_page.portal import DepositDialog
from modern_gl.desktop.bank_page.settings import BankSettingsDialog
from modern_gl.desktop.cbar_rates import MAX_DAYS, days_to_load, load_rates
from modern_gl.desktop.preferences import BANK_AMOUNTS, prefs
from modern_gl.desktop.reports_page import MenuAction, ReportPage
from modern_gl.desktop.session import Session
from modern_gl.desktop.widgets import MenuItem
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr

ACCOUNTS, JOURNAL, STATEMENT = "accounts", "journal", "statement"
DAYS, LINES = "days", "lines"  # an account's statements by day, or all its lines


def next_workday(day: str) -> str:
    d = date.fromisoformat(day) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def reasons(result: BulkPosted) -> str:
    """«№163: строка 1: не указан счёт» — a line for each operation left as it was."""
    return "\n".join(f"№{number}: {why}" for number, why in result.failed)


def edit_bank_account(session: Session, account: BankAccount, parent: QWidget) -> bool:
    """The window of an account's details; True — saved."""
    return BankAccountDialog(session, account, parent).exec() == QDialog.DialogCode.Accepted


class BankActions(ReportPage):
    """What the bank page does; the page's state and hooks below are `BankPage`'s."""

    new_bank_operation = Signal(object)  # BankOperationInput: what is known already
    new_conversion = Signal()
    level: str
    view: str  # DAYS or LINES, at the account's level
    statements: list[BankStatement]
    portal_sign_in: Callable[..., str | None] | None  # tests: a token
    _amount_mode: str | None
    post_button: QPushButton  # «Провести: N» of the marked drafts
    _start_entry: bool  # the cursor to the entry line once the statement is shown

    @property
    def account(self) -> BankAccount | None:  # BankPage
        raise NotImplementedError

    @property
    def place(self) -> BankPlace | None:  # BankPage
        raise NotImplementedError

    @property
    def current(self) -> BankStatement | None:  # BankPage
        raise NotImplementedError

    def open_statement(self, date_from: str, date_to: str) -> None:  # BankPage
        raise NotImplementedError

    def more_items(self) -> list[MenuItem]:
        """The one «⋯» of the page (D86): the bank's actions, then the report's (to Excel);
        a company open for viewing gets only the report's."""
        papers = self._cash_items()  # reading only: for viewing too
        if self.s.read_only:
            return [*papers, *super().more_items()]
        return [*papers, *self._bank_items(), None, *super().more_items()]

    def _cash_items(self) -> list[MenuItem]:
        """A cash desk's papers: the cash book of the days shown, the order of a line."""
        place = self.place
        if self.level == ACCOUNTS or place is None or not place.is_cash:
            return []
        if self.level == STATEMENT and self.current is not None:
            first, last = self.current.date_from, self.current.date_to
        else:
            first, last = self.period_dates()
        items: list[MenuItem] = [
            (
                tr("Кассовая книга в Excel…"),
                lambda: save_cash_book(self, self.s, place, first, last),
            )
        ]
        row = self.current_row()
        if isinstance(row, StatementLine) and row.status == "posted":
            items.append(
                (
                    tr("Кассовый ордер в Excel…"),
                    lambda: save_cash_order(self, self.s, place, row.document_id),
                )
            )
        return [*items, None]

    def period_dates(self) -> tuple[str, str]:  # BankPage
        raise NotImplementedError

    def _bank_items(self) -> list[MenuItem]:
        items: list[MenuItem] = []
        if self.level == JOURNAL:
            items.append((tr("Выписка за период…"), self.new_period))
        if self.lines_shown():
            items.append((tr("Провести отмеченные"), self.post_selected))
            items.append((tr("Перенести отмеченные на другой счёт…"), self.move_selected))
            items.append((tr("Сменить счёт у отмеченных…"), self.change_account_selected))
            items.append((tr("Удалить отмеченные…  Del"), self.delete_selected))
        if self.level == STATEMENT:
            one = self.amount_mode() == ONE
            items.append(
                (
                    tr("Сумма в двух колонках") if one else tr("Сумма одной колонкой ±"),
                    lambda: self.set_amount_mode(TWO if one else ONE),
                )
            )
        place = self.place  # at the list of accounts: the one under the cursor
        if place is not None and place.is_cash:
            pass  # no bank: no statement files, no customs, no bank's details
        elif place is not None and place.account_type == "vat_deposit":
            items.append((tr("Загрузить с портала…"), self.load_from_portal))
            items.append((tr("Сверить с порталом…"), self.reconcile_with_portal))
        else:
            if self.level != ACCOUNTS and place is not None and place.currency_id is None:
                items.append((tr("Таможенный платёж…"), self.customs_payment))
            items.append((tr("Загрузить выписку из файла…"), self.load_bank_files))
        if place is not None and not place.is_cash:  # of the list: the one under the cursor
            items.append((tr("Реквизиты счёта…"), self.edit_account))
        if self.level == ACCOUNTS or (place is not None and place.is_cash):
            items.append((tr("Новый счёт или карта…"), self.new_account))
        return [
            *items,
            (tr("Зачесть авансы…"), self.offset_advances),
            None,
            (tr("Конвертация валюты…"), self.new_conversion.emit),
            (tr("Курсы ЦБА…"), self.load_cbar_rates),
            (tr("Настройки банка…"), self.settings),
        ]

    def _next_day(self) -> str:
        if self.statements:
            return next_workday(self.statements[-1].date_to)
        return self.s.working_date.isoformat()

    def new_statement(self) -> None:
        """The next working day, opened: nothing is written until a line or the bank's
        balance is entered — a day left empty leaves no row behind."""
        day = self._next_day()
        self.open_statement(day, day)

    def new_period(self) -> None:
        dialog = PeriodDialog(date.fromisoformat(self._next_day()), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._add_statement(*dialog.period())

    def load_cbar_rates(self) -> None:
        """The Central Bank's rates from the bank too: most often a statement in a
        currency needs them (the year so far by default; the days loaded are skipped)."""
        today = self.s.working_date
        dialog = PeriodDialog(
            today.replace(month=1, day=1), self, tr("Курсы ЦБА"), tr("Загрузить"), today
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        first, last = (date.fromisoformat(d) for d in dialog.period())
        if first > last:
            first, last = last, first
        if (last - first).days >= MAX_DAYS:
            self.s.notify(tr("Слишком длинный период: не больше {n} дней", n=MAX_DAYS))
            return
        days = days_to_load(self.s, first, last)
        if not days:
            self.s.notify(tr("Курсы ЦБА за этот период уже загружены"))
            return
        load_rates(
            self.s,
            self,
            days,
            lambda _text: None,  # the toast at the end says it
            lambda n: self.s.notify(tr("Загружены курсы ЦБА за {n} дн.", n=n)),
            self._rates_failed,
        )
        self.s.notify(tr("Курсы ЦБА загружаются: дней {n}", n=len(days)))

    def _rates_failed(self, message: str) -> None:
        QMessageBox.warning(self, tr("Курсы ЦБА"), message)

    def _add_statement(self, date_from: str, date_to: str) -> None:
        place = self.place
        if place is None:
            return
        try:
            self.s.ledger.bank.add_bank_statement(
                self.s.company_id, place.account_id, place.value_id, date_from, date_to
            )
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.open_statement(date_from, date_to)

    def _bank_closing_entered(self, amount: int | None) -> None:
        place, s = self.place, self.current
        if place is None or s is None:
            return
        try:
            self.s.ledger.bank.set_bank_closing(
                self.s.company_id, place.account_id, place.value_id, s.date_from, s.date_to, amount
            )
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.refresh()

    def load_from_portal(self) -> None:
        """The ƏDV deposit account from the portal (D112) for a period chosen (D115): what
        became of the operations — in the window, a double click opens a document."""
        place = self.place
        if place is None:
            return
        dialog = DepositDialog(self.s, place, self, self.portal_sign_in)
        dialog.exec()
        if dialog.imported is not None:
            self.refresh()
        if dialog.chosen_document is not None:
            self.open_document.emit(dialog.chosen_document)

    def load_bank_files(self, paths: Sequence[str] | None = None) -> None:
        """The bank's statement files (several at once — each finds its account by the
        IBAN): what became of the lines — in the window, a double click opens a document."""
        if paths is None:
            paths, _ = QFileDialog.getOpenFileNames(
                self, tr("Выписка из файла"), "", tr("Выписки банка (*.xlsx *.xls)")
            )
        if not paths:
            return
        dialog = BankFileDialog(self.s, paths, self.place, self)
        dialog.exec()
        if dialog.imported is not None:
            self.refresh()
        if dialog.chosen_document is not None:
            self.open_document.emit(dialog.chosen_document)

    def reconcile_with_portal(self) -> None:
        """The ƏDV deposit account against the portal for a period (D118)."""
        place = self.place
        if place is None:
            return
        dialog = DepositReconcileDialog(self.s, place, self, self.portal_sign_in)
        dialog.exec()
        if dialog.changed:
            self.refresh()
        if dialog.chosen_document is not None:
            self.open_document.emit(dialog.chosen_document)

    def new_account(self) -> None:
        if BankAccountDialog(self.s, None, self).exec() == QDialog.DialogCode.Accepted:
            self.refresh()

    def edit_account(self) -> None:
        """«⋯ → Реквизиты счёта…»: of the account open, in the list — under the cursor."""
        row = self.current_row()
        account = row if self.level == ACCOUNTS else self.account
        if isinstance(account, BankAccount):
            self.edit_details(account)

    def edit_details(self, account: BankAccount) -> None:
        if edit_bank_account(self.s, account, self):
            self.refresh()

    def menu_actions(self, row: object) -> list[MenuAction | None]:
        """A right click on an account of the list: its details — the kind (the group),
        the name, IBAN — are fixed where the mistake is seen; a cash desk has none."""
        if self.s.read_only or not isinstance(row, BankAccount) or row.place.is_cash:
            return []
        return [(tr("Реквизиты счёта…"), lambda: self.edit_details(row))]

    def offset_advances(self) -> None:
        day = self.current.date_to if self.current else self.s.working_date.isoformat()
        if AdvanceOffsetDialog(self.s, day, self).exec() == QDialog.DialogCode.Accepted:
            self.s.notify(tr("Авансы зачтены"))
            self.refresh()

    def settings(self) -> None:
        dialog = BankSettingsDialog(self.s, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.moved:
            self.s.notify(tr("Комиссий перенесено: {n}", n=dialog.moved))
            self.refresh()
        else:
            self.s.notify(tr("Настройки банка сохранены"))

    def customs_payment(self) -> None:
        """One payment to the customs, split by what it pays (D212): the marked line of the
        statement, a new payment if none is marked."""
        place = self.place
        if place is None:
            return
        day = self.current.date_to if self.current else self.s.working_date.isoformat()
        operations, _others = self.marked() if self.lines_shown() else ([], 0)
        loaded = (
            load_bank_operation(self.s.conn, self.s.company_id, operations[0])
            if len(operations) == 1
            else None
        )
        dialog = CustomsPaymentDialog(
            self.s, place.account_id, place.subconto, day, self, loaded=loaded
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.activated()

    def new_operation(self, direction: str) -> None:
        """A new operation on this account, dated by the statement (its last day) or the
        working date."""
        place = self.place
        day = self.current.date_to if self.current else self.s.working_date.isoformat()
        self.new_bank_operation.emit(
            BankOperationInput(
                doc_date=day,
                direction=direction,
                account_id=place.account_id if place else None,
                subconto=place.subconto if place else (),
                currency_id=place.currency_id if place else None,
            )
        )

    # ---- the statement's lines ---------------------------------------------------------

    def amount_mode(self) -> str:
        if self._amount_mode is None:  # remembered between sessions
            self._amount_mode = ONE if prefs().view(BANK_AMOUNTS, TWO) == ONE else TWO
        return self._amount_mode

    def set_amount_mode(self, mode: str) -> None:
        self._amount_mode = mode
        prefs().set_view(BANK_AMOUNTS, mode)
        self._start_entry = True
        self.refresh()

    def lines_shown(self) -> bool:
        """A statement, or all the lines of the account's period: lines to mark."""
        return self.level == STATEMENT or (self.level == JOURNAL and self.view == LINES)

    def marked_lines(self) -> list[StatementLine]:
        """The ticked lines; without ticks, the one under the cursor."""
        if not self.lines_shown():
            return []
        row = self.current_row()
        return self.model.ticked_rows() or ([row] if isinstance(row, StatementLine) else [])

    def marked(self) -> tuple[list[int], int]:
        """The bank operations of the marked lines, and how many marked lines are other
        documents (a conversion, a journal entry)."""
        docs = list(dict.fromkeys(line.document_id for line in self.marked_lines()))
        owners = [document_owner(self.s.conn, self.s.company_id, d) for d in docs]
        operations = [o.id for o in owners if o is not None and o.module == "bank"]
        return operations, len(docs) - len(operations)

    def move_selected(self) -> None:
        """The marked lines entered on the wrong account go to another one of its currency,
        into the statement of the same day there."""
        place = self.place
        operations, _others = self.marked()
        conn, cid = self.s.conn, self.s.company_id
        if place is None or not operations:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
            return
        target = self.choose_place(transfer_targets(conn, cid, place.key, place.currency_id))
        if target is None:
            return
        try:
            self.s.ledger.bank.move_bank_operations(
                cid, operations, target.account_id, target.subconto
            )
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.s.notify(tr("Перенесено на {name}: {n}", name=target.name, n=len(operations)))
        self.model.ticked.clear()
        self.refresh()

    def change_account_selected(self) -> None:
        """The marked lines' account (a fee on 80) changed to another one (26)."""
        operations, _others = self.marked()
        if not operations:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
            return
        dialog = ChangeAccountDialog(self.s, operations, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or (chosen := dialog.chosen()) is None:
            return
        try:
            n = self.s.ledger.bank.change_line_account(self.s.company_id, operations, *chosen)
        except LedgerError as e:
            self.s.notify(str(e))
            return
        self.s.notify(tr("Счёт сменён у операций: {n}", n=n))
        self.model.ticked.clear()
        self.refresh()

    def check_selected(self) -> None:
        """Space: the marked lines checked by a person — or, all of them checked already,
        not checked again (a slip of the key is undone with the same key)."""
        if self.s.read_only or not self.lines_shown():
            return
        operations, _others = self.marked()
        if not operations:
            return
        checked = all(x.checked for x in self.marked_lines() if x.status != "draft")
        n = self.s.ledger.bank.mark_checked(self.s.company_id, operations, not checked)
        if n:
            self.s.notify(tr("Не проверено: {n}", n=n) if checked else tr("Проверено: {n}", n=n))
        self.refresh()

    def marked_drafts(self) -> int:
        """How many of the ticked lines are draft bank operations."""
        lines = self.model.ticked_rows() if self.lines_shown() else []
        return sum(
            isinstance(x, StatementLine) and x.status == "draft" and x.kind != "conversion"
            for x in lines
        )

    def show_post_button(self) -> None:
        """«Провести: N» — the drafts among the ticked lines (without ticks a line is
        only the cursor: it opens and is posted there, or from «⋯»)."""
        n = self.marked_drafts()
        self.post_button.setText(tr("Провести: {n}", n=n))
        self.post_button.setVisible(n > 0 and not self.s.read_only)

    def post_selected(self) -> None:
        """The marked drafts posted at once as they are, each on its own: one that cannot
        post stays a draft and says why; «Undo» makes them drafts again."""
        if self.s.read_only or not self.lines_shown():
            return
        operations, _others = self.marked()
        result = self.s.ledger.bank.post_bank_operations(self.s.company_id, operations)
        self.model.ticked.clear()
        self.refresh()
        if not result.posted and not result.failed:
            self.s.notify(tr("Отметьте черновики банковских операций галочкой"))
            return
        text = tr("Проведено: {n}", n=len(result.posted))
        if result.posted:
            self.s.notify_undoable(text, lambda: self._unpost_posted(result))
        else:
            self.s.notify(text)
        if result.failed:
            QMessageBox.warning(
                self,
                tr("Провести"),
                tr(
                    "Остались черновиками: {n}\n\n{reasons}",
                    n=len(result.failed),
                    reasons=reasons(result),
                ),
            )

    def _unpost_posted(self, done: BulkPosted) -> None:
        """«Undo» of the batch: what it posted is drafts again, with the notes it had."""
        back = self.s.ledger.bank.unpost_bank_operations(self.s.company_id, done.posted, done.notes)
        self.refresh()
        self.s.notify(tr("Возвращено в черновики: {n}", n=len(back.posted)))
        if back.failed:
            QMessageBox.warning(
                self,
                tr("Вернуть в черновики"),
                tr(
                    "Остались проведёнными: {n}\n\n{reasons}",
                    n=len(back.failed),
                    reasons=reasons(back),
                ),
            )

    def delete_selected(self) -> None:
        """The marked lines deleted at once — loaded twice or by mistake: all of them or
        none (one in the closed period keeps them all). Other documents among them stay."""
        if self.s.read_only or not self.lines_shown():
            return
        operations, others = self.marked()
        if not operations:
            self.s.notify(tr("Отметьте строки банковских операций галочкой"))
            return
        question = tr("Удалить отмеченные операции: {n}?", n=len(operations))
        if others:
            question += "\n\n" + tr(
                "Других документов среди отмеченных: {n} — они останутся, их удаляют там, "
                "где они сделаны.",
                n=others,
            )
        if QMessageBox.question(self, tr("Удалить"), question) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.s.ledger.bank.delete_bank_operations(self.s.company_id, operations)
        except LedgerError as e:
            QMessageBox.warning(self, tr("Удалить"), tr("Ничего не удалено: {e}", e=str(e)))
            return
        self.s.notify(tr("Удалено операций: {n}", n=len(operations)))
        self.model.ticked.clear()
        self.refresh()

    def choose_place(self, places: list[BankPlace]) -> BankPlace | None:
        """The account to move the lines to, from a menu by the table."""
        menu = QMenu(self)
        for place in places:
            menu.addAction(f"{place.account_code}  {place.name}").setData(place)
        chosen = menu.exec(self.table.mapToGlobal(self.table.rect().center()))
        return chosen.data() if chosen is not None else None
