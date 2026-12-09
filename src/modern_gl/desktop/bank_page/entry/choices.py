"""What the entry line offers (D78): the counterparties, the accounts with the company's
other bank accounts for a transfer, the account "as last time", the analytics the account
asks for, the unpaid e-qaimə of the counterparty."""

from __future__ import annotations

from modern_gl.application.bank import IN, OUT
from modern_gl.application.bank.entry_line import (
    as_last_time,
    entry_accounts,
    guessed_direction,
    line_positions,
)
from modern_gl.application.catalog import AccountInfo
from modern_gl.application.invoices import OpenInvoice
from modern_gl.application.invoices.free_money import unpaid_invoices
from modern_gl.desktop.bank_operation_page.common import (
    counterparty_kind,
    offer_invoices,
    select_data,
)
from modern_gl.desktop.bank_page.entry.fields import ONE, EntryFields
from modern_gl.desktop.widgets import edited_date
from modern_gl.domain.money import format_minor, to_minor


class EntryChoices(EntryFields):
    def fill_lists(self) -> None:
        """The counterparties and the accounts; called as the statement opens (the
        directories may have grown meanwhile)."""
        box = self.counterparty_box
        box.clear()
        kind = counterparty_kind(self.s)
        for v in self.s.catalog.values(kind) if kind is not None else []:
            box.addItem(v.label, v.id, v.name)
        self.account.clear()
        for a in entry_accounts(self.s.catalog, self.place):
            self.account.addItem(a.label, a.key)

    @property
    def account_info(self) -> AccountInfo | None:
        data = self.account.currentData()
        return self.s.catalog.accounts.get(data[0]) if data else None

    def guessed_direction(self) -> str:
        """Money in for a customer's account, out for the rest."""
        return guessed_direction(self.account_info)

    # ---- after a choice ------------------------------------------------------------------

    def counterparty_chosen(self, *_) -> None:
        value = self.counterparty_box.currentData()
        if value == self.counterparty:
            return
        self.counterparty = value
        if value is not None and (self.auto_account or self.account.currentData() is None):
            self._as_last_time(value)
        self.account_chosen()

    def _as_last_time(self, value: int) -> None:
        """The account (and analytics) the money of this counterparty went to last time."""
        found = as_last_time(self.s.catalog, value)
        if found is None or self.account.findData((found[0], None)) < 0:
            return
        select_data(self.account, (found[0], None))
        self.auto_account = True
        self.account_chosen(remembered=list(found[1]))

    def account_chosen(self, *_, remembered: list[int | None] | None = None) -> None:
        """The analytics the account asks for, its contract, the e-qaimə it can close."""
        info = self.account_info
        self.analytics_position = self.contract_position = None
        self.analytics.clear()
        if info is not None and self.account.currentData()[1] is None:
            self.analytics_position, self.contract_position = line_positions(self.s.catalog, info)
        if self.analytics_position is not None and info is not None:
            kind = info.sc_kinds[self.analytics_position]
            assert kind is not None
            for v in self.s.catalog.values(kind):
                self.analytics.addItem(v.label, v.id, v.name)
            self.analytics.setPlaceholderText(self.s.catalog.kinds[kind])
            if remembered and remembered[self.analytics_position] is not None:
                select_data(self.analytics, remembered[self.analytics_position])
        self.analytics.setVisible(self.analytics_position is not None)
        self.refresh_invoices()
        self.account_hook()

    def invoices_apply(self) -> bool:
        info = self.account_info
        return (
            bool(self.counterparty) and info is not None and self.s.catalog.takes_invoice(info.id)
        )

    def refresh_invoices(self) -> None:
        """The unpaid e-qaimə of the counterparty on the day: owed to it, or by it."""
        if self.invoices_apply():
            assert self.counterparty is not None
            self.invoices = unpaid_invoices(
                self.s.conn,
                self.s.company_id,
                self.counterparty,
                payable=self.guessed_direction() == OUT,
                on_date=edited_date(self.date),
            )
        else:
            self.invoices = []
        offer_invoices(self.invoice, self.invoices)
        self.chosen_invoices = []
        self.invoice.setEnabled(self.invoices_apply())

    def invoice_chosen(self, *_) -> None:
        """One e-qaimə: what it still owes goes into the amount, unless one is typed."""
        target = self.amount_target()
        chosen = next((i for i in self.invoices if i.invoice == self.invoice.text()), None)
        self.chosen_invoices = [chosen] if chosen is not None else []
        if chosen is not None and not target.text().strip():
            target.setText(format_minor(chosen.amount))

    def invoices_picked(self, chosen: list[OpenInvoice]) -> None:
        """Several e-qaimə ticked: with no amount typed — what they still owe together."""
        self.chosen_invoices = list(chosen)
        target = self.amount_target()
        if not target.text().strip():
            target.setText(format_minor(sum(i.amount for i in chosen)))

    def amount_target(self):
        if self.mode == ONE:
            return self.amount
        return self.money_in if self.guessed_direction() == IN else self.money_out

    def typed_payment(self) -> tuple[int | None, str]:
        """The amount typed so far and the purpose: what the e-qaimə are checked against."""
        text = self.amount_target().text().strip().lstrip("+-−")
        try:
            amount = to_minor(text) if text else None
        except ValueError:
            amount = None
        return amount, self.memo.text()

    def account_hook(self) -> None:  # the line: the sign of the amount, the purpose
        pass
