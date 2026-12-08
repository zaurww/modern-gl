"""Windows of the page «Банк» (D78): a new bank account or business card and its details,
a statement for a period (a weekend, a card's month)."""

from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from modern_gl.application.bank import (
    BANK_TYPES,
    CARD,
    CHOSEN_KINDS,
    CURRENCY,
    CURRENT,
    VAT_DEPOSIT,
    BankAccount,
)
from modern_gl.application.bank.file_import import VAT_DEPOSITS
from modern_gl.application.bank.files import bank_of_iban
from modern_gl.application.default_accounts import (
    CARD_ACCOUNT,
    CURRENCY_ACCOUNT,
    CURRENT_ACCOUNT,
    VAT_DEPOSIT_ACCOUNT,
    default_account,
)
from modern_gl.desktop.session import Session
from modern_gl.desktop.theme import fonts
from modern_gl.desktop.widgets import button, caption, date_edit, edited_date, segments
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import N_, tr, trd

# the GL account a new account of a kind goes on (by type, debt 11)
USUAL_ACCOUNTS = {CARD: CARD_ACCOUNT, CURRENCY: CURRENCY_ACCOUNT, VAT_DEPOSIT: VAT_DEPOSIT_ACCOUNT}


# the kinds as the form offers them: a short title and what it is
KIND_TITLES = {
    CURRENT: N_("Расчётный счёт"),
    CURRENCY: N_("Валютный счёт"),
    CARD: N_("Бизнес-карта"),
    VAT_DEPOSIT: N_("Депозит ƏDV"),
}
KIND_HINTS = {
    CURRENT: N_("Счёт фирмы в банке в манатах."),
    CURRENCY: N_("Счёт фирмы в банке в долларах, евро… — суммы и в валюте."),
    CARD: N_("Карта фирмы: последние 4 цифры и у кого она."),
    VAT_DEPOSIT: N_("Депозитный счёт ƏDV на портале e-taxes — операции загружаются с портала."),
}


class BankAccountDialog(QDialog):
    """New: what it is (four buttons, each with a word of what it means), then only that
    kind's fields — the IBAN names the bank, the name fills itself (bank and currency)
    until typed, the GL account follows the kind. Existing: the same, the GL account and
    currency fixed (old postings carry them)."""

    def __init__(self, session: Session, account: BankAccount | None, parent=None) -> None:
        super().__init__(parent)
        self.s, self.account = session, account
        self.setWindowTitle(tr("Банковский счёт") if account else tr("Новый банковский счёт"))
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        title = QLabel(self.windowTitle())
        title.setFont(fonts().heading)
        root.addWidget(title)
        row, self.kinds = segments(
            [(kind, KIND_TITLES[kind]) for kind, _ in CHOSEN_KINDS], self._kind_changed
        )
        root.addWidget(row)
        self.hint = caption("")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        self._build_fields(account)
        root.addLayout(self.form)
        self.error = QLabel()
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        root.addWidget(self.error)
        root.addLayout(self._buttons())
        self.auto_name = ""  # the name the form gave: one typed is not replaced
        if account:
            self._load(account)
        else:
            self.closed.hide()
            self.currency.currentIndexChanged.connect(self._currency_changed)
            self.iban.textEdited.connect(self._iban_edited)
            self.set_kind(CURRENT)

    def _build_fields(self, account: BankAccount | None) -> None:
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        self.iban = QLineEdit(account.iban if account else "")
        self.iban.setPlaceholderText("AZ00 XXXX 0000 0000 0000 0000 0000")
        self.iban.textChanged.connect(lambda *_: self._show_bank())
        self.bank = caption("")  # the bank the IBAN is in
        iban_row = QHBoxLayout()
        iban_row.addWidget(self.iban, 1)
        iban_row.addWidget(self.bank)
        self.iban_box = QWidget()
        self.iban_box.setLayout(iban_row)
        iban_row.setContentsMargins(0, 0, 0, 0)
        self.currency = QComboBox()
        self.currency.addItem("AZN", None)
        for c in self.s.catalog.active_currencies:
            self.currency.addItem(c.code, c.id)
        self.digits = QLineEdit(account.card_digits if account else "")
        self.digits.setMaxLength(4)
        self.digits.setPlaceholderText("4417")
        self.digits.setFixedWidth(90)
        self.holder = QComboBox()
        self.holder.addItem(tr("— не указан —"), None)
        for v in self._employees():
            self.holder.addItem(v.name, v.id)
        self.name = QLineEdit(account.place.name if account else "")
        self.name.setPlaceholderText(tr("ABB, Kapital Bank USD, ABB Visa…"))
        self.ledger_account = QComboBox()
        for a in self._bank_ledger_accounts():
            self.ledger_account.addItem(a.label, a.id)
        self.closed = QCheckBox(tr("Счёт закрыт — в конце списка"))
        form.addRow("IBAN", self.iban_box)
        form.addRow(tr("Валюта"), self.currency)
        form.addRow(tr("Последние 4 цифры"), self.digits)
        form.addRow(tr("Держатель"), self.holder)
        form.addRow(tr("Название"), self.name)
        form.addRow(tr("Счёт учёта"), self.ledger_account)
        form.addRow("", self.closed)
        self.form = form

    def _buttons(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addStretch(1)
        cancel, save = button(tr("Отмена")), button(tr("Сохранить"), "primary")
        save.setDefault(True)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.save)
        row.addWidget(cancel)
        row.addWidget(save)
        return row

    def _bank_ledger_accounts(self):
        cat = self.s.catalog
        return [
            a
            for a in cat.leaf_accounts
            if a.account_type in BANK_TYPES
            or any(k is not None and cat.kind_codes.get(k) == "bank_account" for k in a.sc_kinds)
        ]

    def _employees(self):
        cat = self.s.catalog
        kind = next((k for k, code in cat.kind_codes.items() if code == "employee"), None)
        return cat.values(kind) if kind is not None else []

    def kind(self) -> str:
        return next((k for k, b in self.kinds.items() if b.isChecked()), CURRENT)

    def set_kind(self, kind: str) -> None:
        self.kinds[kind].setChecked(True)
        self._kind_changed()

    def _load(self, a: BankAccount) -> None:
        self.kinds[a.kind if a.kind in self.kinds else CURRENT].setChecked(True)
        self.ledger_account.setCurrentIndex(
            max(self.ledger_account.findData(a.place.account_id), 0)
        )
        self.currency.setCurrentIndex(max(self.currency.findData(a.place.currency_id), 0))
        holder = next(
            (i for i in range(self.holder.count()) if self.holder.itemText(i) == a.holder), 0
        )
        self.holder.setCurrentIndex(holder)
        self.closed.setChecked(a.closed)
        self.ledger_account.setEnabled(False)  # old postings are on it
        self.currency.setEnabled(False)
        self._kind_changed()

    def _kind_changed(self) -> None:
        """The hint, the fields of the kind; a new account: its GL account, its currency
        (a currency account in a currency, a manat one in manat), its name."""
        kind = self.kind()
        self.hint.setText(tr(KIND_HINTS[kind]))
        if self.account is None:
            purpose = USUAL_ACCOUNTS.get(kind, CURRENT_ACCOUNT)
            usual = default_account(self.s.ledger, self.s.company_id, purpose)
            if usual is not None and self.ledger_account.findData(usual) >= 0:
                self.ledger_account.setCurrentIndex(self.ledger_account.findData(usual))
            foreign = self.currency.currentData() is not None
            if kind == CURRENCY and not foreign and self.currency.count() > 1:
                self.currency.setCurrentIndex(1)
            elif kind in (CURRENT, VAT_DEPOSIT) and foreign:
                self.currency.setCurrentIndex(0)
        shown = {
            self.iban_box: kind != VAT_DEPOSIT,
            self.currency: kind in (CURRENCY, CARD),
            self.digits: kind == CARD,
            self.holder: kind == CARD,
        }
        for widget, visible in shown.items():
            self.form.setRowVisible(widget, visible)
        self._fill_name()

    def _currency_changed(self, *_) -> None:
        """Manat chosen for a currency account makes it a manat one; a currency chosen for
        a manat account — a currency one (52): the kind is never forgotten."""
        kind, foreign = self.kind(), self.currency.currentData() is not None
        if kind == CURRENT and foreign:
            self.set_kind(CURRENCY)
        elif kind == CURRENCY and not foreign:
            self.set_kind(CURRENT)
        else:
            self._fill_name()

    def _iban_edited(self, text: str) -> None:
        """The Treasury's account of the ƏDV deposits: the account is the ƏDV deposit; a
        currency the account number spells («…40190USDHC…», as PAŞA Bank's) is its."""
        iban = text.replace(" ", "").upper()
        if iban[4:] == VAT_DEPOSITS:
            self.set_kind(VAT_DEPOSIT)
        codes = [self.currency.itemText(i) for i in range(self.currency.count())]
        spelt = [n for n, code in enumerate(codes) if code in iban[8:]]
        if len(spelt) == 1 and self.kind() != VAT_DEPOSIT:
            self.currency.setCurrentIndex(spelt[0])  # its kind follows
        self._fill_name()

    def _show_bank(self) -> None:
        self.bank.setText(bank_of_iban(self.iban.text()))

    def _fill_name(self) -> None:
        """The name a new account gets until one is typed: «PAŞA Bank USD», «Kapital Bank
        kart», «ƏDV depozit»."""
        if self.account is not None or self.name.text() not in ("", self.auto_name):
            return
        kind, bank = self.kind(), bank_of_iban(self.iban.text())
        if kind == VAT_DEPOSIT:
            name = trd("Депозит ƏDV")
        elif not bank:
            name = ""
        elif kind == CARD:
            name = trd("{bank} карта", bank=bank)
        else:
            name = f"{bank} {self.currency.currentText()}"
        self.name.setText(name)
        self.auto_name = name

    def save(self) -> None:
        led, cid = self.s.ledger, self.s.company_id
        kind = self.kind()
        card = kind == CARD
        digits = self.digits.text().strip() if card else ""
        holder = self.holder.currentData() if card else None
        iban = self.iban.text() if kind != VAT_DEPOSIT else ""
        try:
            if self.account is None:
                led.bank.add_bank_account(
                    cid,
                    self.name.text(),
                    self.ledger_account.currentData(),
                    kind,
                    currency_id=self.currency.currentData(),
                    card_digits=digits,
                    holder_id=holder,
                    iban=iban,
                )
            else:
                place = self.account.place
                led.bank.set_bank_account(
                    cid,
                    place.account_id,
                    place.value_id,
                    kind=kind,
                    card_digits=digits,
                    holder_id=holder,
                    iban=iban,
                    closed=self.closed.isChecked(),
                    name=self.name.text(),
                )
        except LedgerError as e:
            self.error.setText(str(e))
            self.error.show()
            return
        self.s.catalog.reload()
        self.accept()


class PeriodDialog(QDialog):
    """A statement for several days: a weekend, a card's month; or the days to load the
    Central Bank's rates of (`title`, `action`, `end`)."""

    def __init__(
        self,
        start: date,
        parent: QWidget | None = None,
        title: str = "",
        action: str = "",
        end: date | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title or tr("Выписка за период"))
        root = QVBoxLayout(self)
        row = QHBoxLayout()
        self.date_from, self.date_to = date_edit(start), date_edit(end or start)
        for text, edit in ((tr("Период с"), self.date_from), (tr("по"), self.date_to)):
            label = caption(text)
            edit.setFixedWidth(130)
            row.addWidget(label)
            row.addWidget(edit)
        root.addLayout(row)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel, ok = button(tr("Отмена")), button(action or tr("Создать"), "primary")
        ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        root.addLayout(buttons)

    def period(self) -> tuple[str, str]:
        return edited_date(self.date_from).isoformat(), edited_date(self.date_to).isoformat()
