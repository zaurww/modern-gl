"""Kapital Bank's statement of a card («Kartdan çıxarış / Card statement», Excel of the
internet bank): pairs of label and value over the table — a value some cells after its
label, the cells between are merged — then «Tarix», «Məxaric», «Mədaxil», «Balans»,
«Təsvir» and a line per movement, «Toplam» after the last. Every cell is text.

What the form holds that is not plain:
- no IBAN and no VÖEN: the account is the card — «4172 **** **** 6273»; the file names it
  by the last digits (`card_key`), the company's card account with those digits is its;
- no opening balance: it is the first line's balance without the line; «Balans / Balance»
  of the head is the balance when the statement was taken, not the period's — it is read
  only when the table has no line and the period reaches that day;
- no number of a line: the reference is made of what never changes — the card, the day,
  the amount, the balance after the line (lines alike in all of it are counted);
- nobody is named on the other side: only «Təsvir». The bank's own charge says «Fee»
  («SMS SERVICE FEE 851|Fee/SMS_sign-on Fee 13-01-2026 21:09:55»)."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence

from modern_gl.application.bank.files import (
    BankFile,
    BankFileError,
    BankFormat,
    FileLine,
    card_key,
)
from modern_gl.application.bank.files.common import DATE, header_row, iso, label_values, where
from modern_gl.application.bank.files.kapital import BANK, BANK_TIN
from modern_gl.domain.money import to_minor
from modern_gl.i18n import fold, tr

TITLE = "Kartdan çıxarış"
HEADERS = {
    "Tarix": "day",
    "Məxaric": "out",
    "Mədaxil": "in",
    "Balans": "balance",
    "Təsvir": "memo",
}
LABELS = {  # the beginning of a label over the table -> what its value is
    "Kartın nömrəsi": "card",
    "Hesabın valyutası": "currency",
    "Dövr üçün": "period",
    "Balans": "balance",
}
TAKEN = "Çıxarışın tarixi"  # when the statement was taken
LAST_DIGITS = re.compile(r"(\d{4})\s*$")
FEE = re.compile(r"\bfee\b|\bkomissiya")  # the bank's charge, by its words (folded)


def recognises(rows: Sequence[Sequence[str]]) -> bool:
    head = [c for row in rows[:12] for c in row if c]
    return any(c.startswith(TITLE) for c in head) and any(
        c.startswith("Kartın nömrəsi") for c in head
    )


def read(rows: Sequence[Sequence[str]], file_name: str) -> BankFile:
    start, columns = header_row(rows, file_name, HEADERS)
    head = rows[: start - 1]
    values = label_values(head, {**LABELS, TAKEN: "taken"}, prefix=True, skip_empty=True)
    missing = [label for label, key in LABELS.items() if key not in values]
    if missing:
        raise BankFileError(tr("{file}: в шапке нет «{label}»", file=file_name, label=missing[0]))
    digits = LAST_DIGITS.search(values["card"])
    if digits is None:
        raise BankFileError(
            tr("{file}: не понят номер карты «{text}»", file=file_name, text=values["card"])
        )
    days = DATE.findall(values["period"])
    if len(days) != 2:
        raise BankFileError(
            tr("{file}: не понят период «{text}»", file=file_name, text=values["period"])
        )
    lines: list[FileLine] = []
    seen: Counter[str] = Counter()
    for n, row in enumerate(rows[start:], start + 1):
        cells = {key: (row[i].strip() if i < len(row) else "") for key, i in columns.items()}
        day = DATE.search(cells["day"])
        if day is None:  # «Toplam», or the table is over
            break
        lines.append(_line(cells, iso(day.groups()), digits.group(1), seen, file_name, n))
    date_to = iso(days[1])
    if lines:
        opening, closing = lines[0].balance - lines[0].amount, lines[-1].balance
    else:
        opening = closing = _balance_of_the_head(values, date_to, file_name)
    return BankFile(
        bank=BANK,
        bank_tin=BANK_TIN,
        file_name=file_name,
        iban=card_key(digits.group(1)),
        currency=values["currency"].strip().upper(),
        owner_tin="",
        date_from=iso(days[0]),
        date_to=date_to,
        opening=opening,
        closing=closing,
        lines=tuple(lines),
        card=True,
    )


def _line(
    cells: dict[str, str], day: str, digits: str, seen: Counter[str], file_name: str, n: int
) -> FileLine:
    out, came = _amount(cells["out"], file_name, n), _amount(cells["in"], file_name, n)
    if (out != 0) == (came != 0) or out < 0 or came < 0:
        raise BankFileError(
            tr(
                "{file}, строка {n}: сумма должна быть в одной из колонок — "
                "«Mədaxil» или «Məxaric»",
                file=file_name,
                n=n,
            )
        )
    amount, balance = came - out, _amount(cells["balance"], file_name, n)
    memo = " ".join(cells["memo"].split())
    number = f"K{digits}/{day.replace('-', '')}/{amount}/{balance}"
    seen[number] += 1
    if seen[number] > 1:
        number = f"{number}/{seen[number]}"
    return FileLine(
        reference=number,
        group=number,
        day=day,
        amount=amount,
        iban="",
        name="",
        tin="",
        memo=memo,
        balance=balance,
        fee=amount < 0 and FEE.search(fold(memo)) is not None,
    )


def _balance_of_the_head(values: dict[str, str], date_to: str, file_name: str) -> int:
    """The balance of a statement without lines: the head's, when the statement was taken
    within the period — taken later, the head's balance is of another day."""
    taken = DATE.search(values.get("taken", ""))
    if taken is None or iso(taken.groups()) > date_to:
        raise BankFileError(
            tr(
                "{file}: в выписке карты нет строк, а остаток в шапке — на день, когда её "
                "взяли, не на конец периода: загружать нечего",
                file=file_name,
            )
        )
    return _amount(values["balance"], file_name, 0)


def _amount(text: str, file_name: str, n: int) -> int:
    try:
        return to_minor(text.strip() or "0")
    except ValueError as e:
        raise BankFileError(where(file_name, n, str(e))) from e


FORMAT = BankFormat(BANK, recognises, read)
