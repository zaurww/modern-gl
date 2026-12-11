"""The company's own bank accounts a statement file brings (D245):
the head of every file says whose account it is — the IBAN, the currency, a card account.
A file of an account the company lacks is offered one of its own, made when the file is
loaded: a new user loads the whole bank before entering any account, and the money
between the accounts (a transfer, a conversion) is known by their IBANs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from modern_gl.application.bank.accounts import CARD, CURRENCY, CURRENT
from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.bank.files import BankFile, card_digits
from modern_gl.application.default_accounts import (
    CARD_ACCOUNT,
    CURRENCY_ACCOUNT,
    CURRENT_ACCOUNT,
    default_account,
)
from modern_gl.i18n import fold, trd

if TYPE_CHECKING:
    from modern_gl.application.ledger import Ledger

# the GL account a new account of a kind goes on, as the form of a new account has it
PURPOSES = {CURRENT: CURRENT_ACCOUNT, CURRENCY: CURRENCY_ACCOUNT, CARD: CARD_ACCOUNT}


@dataclass(frozen=True)
class NewFileAccount:
    """A bank account to make for a file: the element `name` of the bank account
    directory on the GL account, its kind, currency ("" — manat) and IBAN — or, of a
    card's statement without an IBAN, the card's last digits."""

    iban: str
    name: str
    kind: str
    account_id: int
    currency: str
    card_digits: str = ""


def file_account_offers(
    ledger: Ledger, company_id: int, files: Sequence[BankFile]
) -> dict[str, NewFileAccount]:
    """IBAN -> the account to make, for each file whose IBAN no bank account has; none
    when the company has no GL account for its kind."""
    known = iban_places(ledger.conn, company_id)
    manat = ledger.conn.execute(
        "SELECT base_currency FROM companies WHERE id = ?", (company_id,)
    ).fetchone()["base_currency"]
    taken = {fold(name) for name in _bank_value_names(ledger, company_id)}
    offers: dict[str, NewFileAccount] = {}
    for file in files:
        if file.iban in known or file.iban in offers:
            continue
        currency = "" if file.currency == manat else file.currency
        kind = CARD if file.card else CURRENCY if currency else CURRENT
        account_id = default_account(ledger, company_id, PURPOSES[kind])
        if account_id is None:
            continue
        name = trd("{bank} карта", bank=file.bank) if file.card else f"{file.bank} {file.currency}"
        if fold(name) in taken:
            name = f"{name} {file.iban[-4:]}"
        taken.add(fold(name))
        digits = card_digits(file.iban)
        offers[file.iban] = NewFileAccount(
            "" if digits else file.iban, name, kind, account_id, currency, digits
        )
    return offers


def _bank_value_names(ledger: Ledger, company_id: int) -> list[str]:
    rows = ledger.conn.execute(
        "SELECT v.name FROM subconto_values v "
        "JOIN subconto_kinds k ON k.company_id = v.company_id AND k.id = v.kind_id "
        "AND k.code = 'bank_account' WHERE v.company_id = ?",
        (company_id,),
    )
    return [r["name"] for r in rows]
