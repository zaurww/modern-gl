"""The entry line becomes a posted bank operation (D78): one line on the account typed,
its kind by that account, the direction by the column the amount is in (or its sign)."""

from __future__ import annotations

from modern_gl.application.bank import IN, OTHER, OUT, BankLine, BankOperationInput
from modern_gl.application.bank.entry_line import (
    TypedLine,
    line_kind,
    line_lines,
    line_subconto,
    typed_operation,
)
from modern_gl.desktop.bank_page.entry.choices import EntryChoices
from modern_gl.desktop.bank_page.entry.fields import ONE
from modern_gl.desktop.widgets import edited_date
from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import to_minor
from modern_gl.i18n import tr


class EntrySaving(EntryChoices):
    def read_amount(self) -> tuple[int, str]:
        """(amount, direction); raises ValueError with what to fix."""
        if self.mode == ONE:
            text = self.amount.text().strip().replace("−", "-")
            if not text.lstrip("+-"):
                raise ValueError(tr("Впишите сумму"))
            sign = text[0] if text[0] in "+-" else ""
            amount = to_minor(text.lstrip("+-"))
            direction = {"+": IN, "-": OUT}.get(sign, self.guessed_direction())
            return amount, direction
        money_in, money_out = self.money_in.text().strip(), self.money_out.text().strip()
        if money_in and money_out:
            raise ValueError(tr("Сумма — либо в приходе, либо в расходе, не в обоих"))
        if not money_in and not money_out:
            raise ValueError(tr("Впишите сумму"))
        return (to_minor(money_in), IN) if money_in else (to_minor(money_out), OUT)

    def typed(self, amount: int, direction: str) -> TypedLine:
        """What the line says, with the amount read."""
        return TypedLine(
            day=self.day(),
            counterparty_id=self.counterparty,
            account=self.account.currentData(),
            analytics=self.analytics.currentData() if self.analytics_position is not None else None,
            invoice=self.invoice.text().strip(),
            invoices=tuple(self.chosen_invoices),
            amount=amount,
            direction=direction,
            memo=self.memo.text(),
        )

    def operation(self) -> BankOperationInput:
        """What the line says; raises ValueError with what to fix."""
        if self.place is None:
            raise ValueError(tr("Не выбран банковский счёт"))
        amount, direction = self.read_amount()
        return typed_operation(
            self.s.ledger, self.s.catalog, self.place, self.typed(amount, direction), self.invoices
        )

    def draft(self) -> BankOperationInput:
        """What is typed so far, for the full form (F2): the ƏDV deposit, lines of several
        accounts, a payment in parts."""
        place, info = self.place, self.account_info
        try:
            amount, direction = self.read_amount()
        except ValueError:
            amount, direction = 0, self.guessed_direction()
        line = self.typed(amount, direction)
        if info is not None and amount and place is not None:
            found = line_lines(self.s.ledger, self.s.catalog, place, info, line, self.invoices)
            lines = tuple(found)
        else:
            account = info.id if info is not None else None
            sc = line_subconto(self.s.catalog, info, line) if info is not None else ()
            lines = (BankLine(account, amount, sc, self.invoice.text().strip()),)
        kind = (
            line_kind(self.s.ledger, self.s.company_id, info.id, info.account_type)
            if info is not None
            else OTHER
        )
        return BankOperationInput(
            doc_date=self.day(),
            direction=direction,
            account_id=place.account_id if place else None,
            subconto=place.subconto if place else (),
            currency_id=place.currency_id if place else None,
            kind=kind,
            counterparty_id=self.counterparty,
            lines=lines,
            memo=self.memo.text().strip(),
        )

    def day(self) -> str:
        start, end = self.period
        return start if start == end else edited_date(self.date).isoformat()

    def save(self) -> bool:
        """Post what the line says; the line is cleared for the next one."""
        try:
            data = self.operation()
            start, end = self.period
            if not start <= data.doc_date <= end:
                raise ValueError(tr("Дата — в пределах выписки"))
            self.s.ledger.bank.save_bank_operation(self.s.company_id, data, post=True, checked=True)
        except (ValueError, LedgerError) as e:
            self.show_error(str(e))
            return False
        self.show_error("")
        self.clear(keep_date=True)
        return True

    def clear(self, keep_date: bool = False) -> None:
        for box in (self.counterparty_box, self.account, self.analytics):
            box.setCurrentIndex(-1)
        self.invoice.setText("")  # its list stays: the counterparty's e-qaimə
        self.chosen_invoices = []
        for edit in (self.money_in, self.money_out, self.amount, self.memo):
            edit.clear()
        self.counterparty, self.auto_account = None, False
        self.account_chosen()
        if not keep_date:
            self.show_error("")
