"""Bank statements from files: every bank has a form of its own — a module per bank
(`kapital`, `yapikredi`, `pasha`), each recognises its form and reads it into the same `BankFile`.
A new bank — a new module and its line in `_formats`; nothing else changes. A bank's second
form is a module too (`kapital_card` — a card's statement).

A file is read whole and checked against itself: the balance after every line, the
opening and closing balances — a file read wrong never reaches the books."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import fold, tr
from modern_gl.infrastructure.table_files import read_rows

# the portal's list of the ƏDV deposit account, folded: «ƏDV SUB-UÇOT HESABINDAN köçürmələrin…»
VAT_DEPOSIT_TITLE = "edv sub-ucot hesabindan"
# a card's statement with no IBAN names its account by the card's last digits: «*6273»
CARD_MARK = "*"


class BankFileError(LedgerError):
    pass


@dataclass(frozen=True)
class FileLine:
    """One movement of money as the bank's file shows it, in minor units."""

    reference: str  # the bank's number of the line: one per line, the same in every file
    group: str  # the bank's operation: a payment and its fee share it
    day: str  # ISO date
    amount: int  # in the account's currency: money in > 0, out < 0
    iban: str  # the other side's account (abroad — any number)
    name: str  # the other side's name
    tin: str  # its VÖEN ("" abroad or unknown)
    memo: str  # the purpose of payment
    balance: int  # the account's balance after the line
    fee: bool = False  # the form says it is the bank's fee (a form without the bank's VÖEN)


@dataclass(frozen=True)
class BankFile:
    """A statement read from a file: whose account, what period, the lines in order."""

    bank: str  # the form's name: "Kapital Bank"
    bank_tin: str  # the bank's VÖEN: lines from it are its fees (and its services)
    file_name: str
    iban: str  # the account: its IBAN; a card's statement without one — «*6273» (`card_key`)
    currency: str  # "AZN", "USD"…
    owner_tin: str  # the VÖEN of the account's owner
    date_from: str
    date_to: str
    opening: int
    closing: int
    lines: tuple[FileLine, ...]
    card: bool = False  # a card account's statement: its account is a business card


@dataclass(frozen=True)
class BankFormat:
    """A bank's form: `recognises` the rows of a file, `read` makes a `BankFile` of them."""

    bank: str
    recognises: Callable[[Sequence[Sequence[str]]], bool]
    read: Callable[[Sequence[Sequence[str]], str], BankFile]
    code: str = ""  # the bank's code in an IBAN: AZ85PAHA4009… — «PAHA»


def card_key(digits: str) -> str:
    """How a file without an IBAN names the account of the card with the last `digits`."""
    return CARD_MARK + digits


def card_digits(key: str) -> str:
    """The card's last digits when a file names its account by them; "" — by an IBAN."""
    return key[len(CARD_MARK) :] if key.startswith(CARD_MARK) else ""


def _formats() -> tuple[BankFormat, ...]:
    from modern_gl.application.bank.files import kapital, kapital_card, pasha, yapikredi

    return (kapital.FORMAT, kapital_card.FORMAT, yapikredi.FORMAT, pasha.FORMAT)


def bank_names() -> tuple[str, ...]:
    """The banks whose forms are known: «Kapital Bank», «PAŞA Bank»… — each once."""
    return tuple(dict.fromkeys(f.bank for f in _formats()))


def bank_of_iban(iban: str) -> str:
    """The bank an IBAN is in, of the banks whose statements are read ("" — another)."""
    code = "".join(iban.split()).upper()[4:8]
    return next((f.bank for f in _formats() if f.code and f.code == code), "")


def read_bank_file(path: str | Path) -> BankFile:
    """The statement in the file, by the first form that recognises it; checked."""
    path = Path(path)
    rows = read_rows(path)
    formats = _formats()
    for form in formats:
        if form.recognises(rows):
            return check_balances(form.read(rows, path.name))
    if any(VAT_DEPOSIT_TITLE in fold(c) for row in rows[:16] for c in row if c):
        raise BankFileError(
            tr(
                "{file}: это выписка депозитного счёта ƏDV с портала — она загружается на "
                "счёте ƏDV: «⋯ → Загрузить с портала…»",
                file=path.name,
            )
        )
    raise BankFileError(
        tr(
            "{file}: форма выписки не распознана. Понятны выписки: {banks}",
            file=path.name,
            banks=", ".join(bank_names()),
        )
    )


def check_balances(found: BankFile) -> BankFile:
    """The opening balance and the lines give every balance the file shows: else the file
    was read wrong (or is not whole) — nothing of it is loaded. A statement taken while
    its last day goes on may give the balance of the day before as its closing (Kapital
    Bank): the lines of the last day follow it — the file's closing is then the last
    line's."""
    balance = found.opening
    day_ends: dict[str, int] = {}  # the balance before each day's lines
    for n, line in enumerate(found.lines, 1):
        day_ends.setdefault(line.day, balance)
        balance += line.amount
        if balance != line.balance:
            raise BankFileError(
                tr(
                    "{file}, строка {n}: остаток {shown} в файле, а по строкам {counted} — "
                    "файл прочитан неверно",
                    file=found.file_name,
                    n=n,
                    shown=format_minor(line.balance),
                    counted=format_minor(balance),
                )
            )
    if balance == found.closing:
        return found
    last = found.lines[-1].day if found.lines else ""
    if last == found.date_to and day_ends[last] == found.closing:
        return replace(found, closing=balance)
    raise BankFileError(
        tr(
            "{file}: остаток на конец {shown} в файле, а по строкам {counted} — файл "
            "прочитан неверно",
            file=found.file_name,
            shown=format_minor(found.closing),
            counted=format_minor(balance),
        )
    )


__all__ = [
    "BankFile",
    "BankFileError",
    "BankFormat",
    "FileLine",
    "bank_names",
    "bank_of_iban",
    "card_digits",
    "card_key",
    "read_bank_file",
]
