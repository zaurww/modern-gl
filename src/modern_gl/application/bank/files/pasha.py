"""PAŞA Bank's statement («HESAB ÜZRƏ ÇIXARIŞ», Excel of the internet bank). One title,
three tables — the columns are found by their headers:
- a manat account: «Ödəyən/Benefisiar», «Təyinat», «İstinad No», «VÖEN», «Mədaxil»,
  «Məxaric», «Balans»;
- an account in a currency: the same and «AZN ekvivalent»;
- a card account: «Təyinat», «Kart nömrəsi», «Mədaxil», «İstinad No», «Məxaric», «Balans» —
  nobody is named on the other side.

What the form holds that is not plain:
- the balances are rows of the table: «DÖVRÜN ƏVVƏLİNƏ BALANS USD» before the lines,
  «DÖVRÜN SONUNA BALANS USD» after them (then the same in manat, and on a card account a
  second table, «Faiz» — nothing of them is read); the currency is the row's last word;
- «Əməliyyat tarixi» is the day the balance moves, «İcra tarixi» may be earlier;
- «İstinad No» is the operation's number: both accounts' lines of a transfer or a
  conversion share it — and so do a payment and the bank's charge for it: the charge's
  reference gets «/K»;
- «Ödəyən/Benefisiar» is lines in a cell: the account (with «/» before it or not), the
  name, an address. Money from abroad comes through the bank's own account: the sender's
  account is the next line («/KZ03…»), and «VÖEN» beside it is no VÖEN of theirs;
- the bank itself is «Pasha Bank» with no account: its charge («Charge for…», «Fee for…»)
  is marked a fee, a loan and its interest are the bank's, for the user to say what;
- a card account's line with a card is a purchase («… CBAR Purchase Pulz*other 20,00 AZN»:
  the shop is the name) or its fee («Conversion fee», «Purchase fee»); without a card —
  money between the company's own accounts (the form does not say which: the other
  account's line has the same «İstinad No») or the bank's interest («… liquidation»)."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from modern_gl.application.bank.files import BankFile, BankFileError, BankFormat, FileLine
from modern_gl.domain.money import to_minor
from modern_gl.i18n import fold, tr

BANK = "PAŞA Bank"
BANK_TIN = "1700767721"
TITLE = "HESAB ÜZRƏ ÇIXARIŞ"
BANK_CODE = "PAHA"  # in the account's IBAN: AZ85PAHA4009…
HEADERS = {  # every table has them
    "Əməliyyat tarixi": "day",
    "Təyinat": "memo",
    "İstinad No": "number",
    "Mədaxil": "in",
    "Məxaric": "out",
    "Balans": "balance",
}
OTHER_HEADERS = {  # a table has some of them
    "Ödəyən/Benefisiar": "other",
    "VÖEN": "tin",
    "AZN ekvivalent": "base",
    "Kart nömrəsi": "card",
}
# the rows of balances, folded (`i18n.fold`)
OPENING, CLOSING, AVAILABLE = "dovrun evveline balans", "dovrun sonuna balans", "movcud balans"
FEE_MARK = "/K"  # after the reference of the bank's charge
DATE = re.compile(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})")
TIN = re.compile(r"\d{10}")
ACCOUNT = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{6,}")
PARTY_NUMBER = re.compile(r"^\d/")  # «1/VISA INC»: a line of a SWIFT message
STAMP = re.compile(r"^\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2} ")  # when the card was used
# a purpose of the bank's charge, folded, without the stamp: «charge for internal payment»,
# «fee for loan disbursement», «conversion fee 0,16 azn», «purchase fee 0,30 azn»
FEE = re.compile(r"^charge for\b|^(?:\w+ )?fee\b")
INTEREST = "liquidation"  # «Interest liquidation», «Penalty interest liquidation»
SHOP = re.compile(r"Purchase (.+?) [\d ]+,\d\d [A-Z]{3}$")


def recognises(rows: Sequence[Sequence[str]]) -> bool:
    head = [c.strip() for row in rows[:16] for c in row if c]
    return TITLE in head and any(
        c.replace(" ", "")[4:8] == BANK_CODE for c in head if c.startswith("AZ")
    )


def read(rows: Sequence[Sequence[str]], file_name: str) -> BankFile:
    start, columns = _table(rows, file_name)
    head = rows[: start - 1]
    iban = "".join(_value(head, "IBAN:", file_name).split()).upper()
    days = DATE.findall(_value(head, "Müddət:", file_name))
    if len(days) != 2:
        raise BankFileError(tr("{file}: в шапке нет «{label}»", file=file_name, label="Müddət:"))
    owner_tin = next(
        (found.group() for row in head for c in row if (found := TIN.search(c)) and "VÖEN" in c),
        "",
    )
    balances: dict[str, int] = {}
    currency = ""
    lines: list[FileLine] = []
    for n, row in enumerate(rows[start:], start + 1):
        cells = {key: (row[i].strip() if i < len(row) else "") for key, i in columns.items()}
        label = fold(cells.get("other") or cells["memo"])
        if label.startswith(OPENING):
            balances[OPENING] = _amount(cells["balance"], file_name, n)
            currency = label.rpartition(" ")[2].upper()
        elif label.startswith(CLOSING):  # the table ends: the same in manat, «Faiz» follow
            balances[CLOSING] = _amount(cells["balance"], file_name, n)
            break
        elif any(cells.values()) and not label.startswith(AVAILABLE):
            lines.append(_line(cells, owner_tin, file_name, n))
    for label, text in ((OPENING, "DÖVRÜN ƏVVƏLİNƏ BALANS"), (CLOSING, "DÖVRÜN SONUNA BALANS")):
        if label not in balances:
            raise BankFileError(
                tr("{file}: в таблице нет строки «{label}»", file=file_name, label=text)
            )
    return BankFile(
        bank=BANK,
        bank_tin=BANK_TIN,
        file_name=file_name,
        iban=iban,
        currency=currency,
        owner_tin=owner_tin,
        date_from=_iso(days[0]),
        date_to=_iso(days[1]),
        opening=balances[OPENING],
        closing=balances[CLOSING],
        lines=tuple(_referenced(lines)),
        card="card" in columns,
    )


def _table(rows: Sequence[Sequence[str]], file_name: str) -> tuple[int, dict[str, int]]:
    """The row after the headers and the column of each header the table has."""
    known = HEADERS | OTHER_HEADERS
    for n, row in enumerate(rows):
        columns = {known[c.strip()]: i for i, c in enumerate(row) if c.strip() in known}
        if all(key in columns for key in HEADERS.values()):
            return n + 1, columns
    raise BankFileError(tr("{file}: не найдена строка заголовков таблицы", file=file_name))


def _value(head: Sequence[Sequence[str]], label: str, file_name: str) -> str:
    """The header's value: the cell after its label."""
    for row in head:
        for i, cell in enumerate(row[:-1]):
            if cell.strip() == label:
                return row[i + 1].strip()
    raise BankFileError(tr("{file}: в шапке нет «{label}»", file=file_name, label=label))


def _line(cells: dict[str, str], owner_tin: str, file_name: str, n: int) -> FileLine:
    day = DATE.search(cells["day"])
    if day is None:
        raise BankFileError(_where(file_name, n, tr("не понята дата «{text}»", text=cells["day"])))
    credit = _amount(cells["in"], file_name, n)
    debit = _amount(cells["out"], file_name, n)
    if (credit != 0) == (debit != 0) or credit < 0 or debit < 0:
        raise BankFileError(
            tr(
                "{file}, строка {n}: сумма должна быть в одной из колонок — "
                "«Mədaxil» или «Məxaric»",
                file=file_name,
                n=n,
            )
        )
    amount = credit - debit
    memo = " ".join(cells["memo"].split())
    charge = FEE.search(fold(STAMP.sub("", memo))) is not None  # by its words
    if "other" in cells:
        iban, name, tin = other_side(cells["other"], cells.get("tin", ""))
        fee = charge and tin == BANK_TIN and not iban
    else:
        iban, fee = "", charge
        name, tin = _card_side(cells.get("card", ""), memo, amount, charge, owner_tin)
    base = abs(_amount(cells.get("base", ""), file_name, n))
    balance = _amount(cells["balance"], file_name, n)
    # no number (the form always has one): what never changes, as a form without them
    number = cells["number"] or f"PB{_iso(day.groups()).replace('-', '')}/{amount}/{balance}"
    return FileLine(
        reference=number,
        group=number,
        day=_iso(day.groups()),
        amount=amount,
        iban=iban,
        name=name,
        tin=tin,
        memo=memo,
        balance=balance,
        base_amount=base if amount > 0 else -base,
        fee=fee and amount < 0,
    )


def other_side(text: str, tin: str) -> tuple[str, str, str]:
    """«/AZ27PAHA…⏎KASPIAN INVESTMENT COMPANI LLC» and the «VÖEN» cell -> (account, name,
    VÖEN); «Pasha Bank» alone is the bank; behind the bank's own account («AZ53PAHA15025USDBF
    ⏎/KZ0383…⏎VIALTO…») is a sender abroad: its account, its name, no VÖEN."""
    parts = [part.strip() for part in re.split(r"[\r\n]+", text) if part.strip()]
    tin = tin if TIN.fullmatch(tin) else ""
    if not parts:
        return "", "", tin
    first = "".join(parts[0].lstrip("/").split()).upper()
    if len(parts) == 1 and not ACCOUNT.fullmatch(first):
        name = " ".join(parts[0].split())
        return "", name, BANK_TIN if fold(name) == fold("Pasha Bank") else tin
    iban, rest = first, parts[1:]
    if rest and rest[0].startswith("/"):
        iban, rest, tin = "".join(rest[0][1:].split()).upper(), rest[1:], ""
    name = " ".join(PARTY_NUMBER.sub("", rest[0]).split()) if rest else ""
    return iban, name, tin


def _card_side(card: str, memo: str, amount: int, charge: bool, owner_tin: str) -> tuple[str, str]:
    """Who a card account's line is of -> (name, VÖEN): a line with a card — the shop of a
    purchase (the bank's `charge` names none); without one — the bank (its charge, its
    interest) or, anything else, the company itself: money between its own accounts."""
    if card.strip("- "):
        shop = None if charge else SHOP.search(memo)
        return (shop.group(1) if shop else ""), ""
    if amount < 0 and (charge or INTEREST in fold(memo)):
        return "Pasha Bank", BANK_TIN
    return "", owner_tin


def _referenced(lines: Sequence[FileLine]) -> list[FileLine]:
    """Every line with a reference of its own: the bank's charge shares the number of what
    it is charged for — the charge gets «/K»; lines that still share one are counted (a
    payment and its charge are lines of one day: the same in every file)."""
    marked = [
        replace(line, reference=line.reference + FEE_MARK) if line.fee else line for line in lines
    ]
    seen: Counter[str] = Counter()
    found = []
    for line in marked:
        seen[line.reference] += 1
        again = seen[line.reference]
        found.append(replace(line, reference=f"{line.reference}/{again}") if again > 1 else line)
    return found


def _amount(text: str, file_name: str, n: int) -> int:
    try:
        return to_minor(text.strip() or "0")
    except ValueError as e:
        raise BankFileError(_where(file_name, n, str(e))) from e


def _iso(day: Sequence[str]) -> str:
    d, m, y = day
    return f"{y}-{int(m):02d}-{int(d):02d}"


def _where(file_name: str, n: int, error: str) -> str:
    return tr("{file}, строка {n}: {error}", file=file_name, n=n, error=error)


FORMAT = BankFormat(BANK, recognises, read, BANK_CODE)
