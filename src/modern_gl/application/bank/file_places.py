"""The bank account each statement file goes to (D146, D245): the accounts it may go
to, the new one it brings, and the one chosen at first — known by its IBAN, the account the
window was opened from, or the new one when no account of its currency is free."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from modern_gl.application.bank.file_accounts import NewFileAccount, file_account_offers
from modern_gl.application.bank.file_fit import file_choices
from modern_gl.application.bank.file_import import account_choices, iban_places
from modern_gl.application.bank.files import BankFile
from modern_gl.application.bank.places import BankPlace

if TYPE_CHECKING:
    from modern_gl.application.ledger import Ledger


@dataclass(frozen=True)
class FilePlaces:
    """A file's accounts: `choices` — the company's it may go to, `offer` — a new one
    to make (None — none), `chosen` — the one at first (None — the user chooses)."""

    file: BankFile
    choices: list[BankPlace]
    offer: NewFileAccount | None
    chosen: BankPlace | NewFileAccount | None


def file_places(
    ledger: Ledger, company_id: int, files: Sequence[BankFile], place: BankPlace | None = None
) -> list[FilePlaces]:
    """For each file, in order; `place` — the account the loading started from."""
    conn = ledger.conn
    known = iban_places(conn, company_id)
    offers = file_account_offers(ledger, company_id, files)
    found = []
    for file in files:
        choices = file_choices(
            conn, company_id, file, account_choices(conn, company_id, file.currency)
        )
        offer = offers.get(file.iban)
        fits = known.get(file.iban)
        if fits is None and place is not None and place in choices:
            fits = place  # opened from that account: the file is likely its
        free = [c for c in choices if not c.is_cash and c not in known.values()]
        chosen: BankPlace | NewFileAccount | None = None
        if fits is not None and fits in choices:
            chosen = fits
        elif offer is not None and not free:  # nothing to choose from: the new one
            chosen = offer
        found.append(FilePlaces(file, choices, offer, chosen))
    return found
