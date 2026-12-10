"""A new bank account of the company: which GL account a kind goes on, the name it gets
until one is typed — the program's form and the browser's ask here (D78)."""

from __future__ import annotations

from dataclasses import dataclass

from modern_gl.application.bank.accounts import CARD, CURRENCY, CURRENT, VAT_DEPOSIT
from modern_gl.application.bank.file_import import VAT_DEPOSITS
from modern_gl.application.bank.files import bank_of_iban
from modern_gl.application.default_accounts import (
    CARD_ACCOUNT,
    CURRENCY_ACCOUNT,
    CURRENT_ACCOUNT,
    VAT_DEPOSIT_ACCOUNT,
    default_account,
)
from modern_gl.application.ledger import Ledger
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import N_, tr, trd

# the GL account a new account of a kind goes on (by type, debt 11)
USUAL_ACCOUNTS = {CARD: CARD_ACCOUNT, CURRENCY: CURRENCY_ACCOUNT, VAT_DEPOSIT: VAT_DEPOSIT_ACCOUNT}
KINDS = (CURRENT, CURRENCY, VAT_DEPOSIT, CARD)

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


# ISO 4217 numeric codes some banks put in the IBAN after «M» (Kapital Bank:
# AZ79AIIB400600M944…, 944 — manat, 840 — dollar)
ISO_NUMERIC = {"944": "AZN", "840": "USD", "978": "EUR", "643": "RUB", "826": "GBP", "949": "TRY"}


def currency_of_iban(iban: str) -> str:
    """The currency an IBAN names, as some banks write it («…M840…» — USD); "" — not
    said: the user chooses."""
    text = "".join(iban.split()).upper()
    return ISO_NUMERIC.get(text[15:18], "") if text[14:15] == "M" else ""


def kind_of_iban(kind: str, iban: str) -> str:
    """The Treasury's account of the ƏDV deposits is the ƏDV deposit, whatever was chosen."""
    return VAT_DEPOSIT if "".join(iban.split()).upper()[4:] == VAT_DEPOSITS else kind


def usual_account(ledger: Ledger, company_id: int, kind: str) -> int | None:
    """The GL account a new account of the kind goes on; None — the chart has none."""
    return default_account(ledger, company_id, USUAL_ACCOUNTS.get(kind, CURRENT_ACCOUNT))


def auto_name(kind: str, iban: str, currency: str) -> str:
    """The name a new account gets until one is typed: «PAŞA Bank USD», «Kapital Bank
    kart», «ƏDV depozit»; "" — the bank is not known by the IBAN."""
    bank = bank_of_iban(iban)
    if kind == VAT_DEPOSIT:
        return trd("Депозит ƏDV")
    if not bank:
        return ""
    if kind == CARD:
        return trd("{bank} карта", bank=bank)
    return f"{bank} {currency}".strip()


@dataclass(frozen=True)
class NewAccount:
    """What the form of a new account says: `currency_id` None — manat."""

    kind: str
    name: str = ""
    iban: str = ""
    currency_id: int | None = None
    currency: str = ""  # its code, for the name
    card_digits: str = ""


def add_account(ledger: Ledger, company_id: int, new: NewAccount) -> int:
    """The new account on the GL account of its kind; its element's id. A manat kind keeps
    no currency, the ƏDV deposit no IBAN (the Treasury's is one for all)."""
    kind = kind_of_iban(new.kind, new.iban)
    if kind not in KINDS:
        raise ValidationError(tr("Неизвестный вид счёта"))
    account = usual_account(ledger, company_id, kind)
    if account is None:
        raise ValidationError(tr("В плане счетов нет счёта для такого вида — добавьте его"))
    foreign = kind in (CURRENCY, CARD)
    name = new.name.strip() or auto_name(kind, new.iban, new.currency if foreign else "AZN")
    if not name:
        raise ValidationError(tr("Укажите название счёта — банк по IBAN не узнан"))
    return ledger.bank.add_bank_account(
        company_id,
        name,
        account,
        kind,
        currency_id=new.currency_id if foreign else None,
        card_digits=new.card_digits.strip() if kind == CARD else "",
        iban="" if kind == VAT_DEPOSIT else new.iban,
    )
