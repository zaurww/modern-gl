"""A statement file in PAŞA Bank's forms, as the internet bank gives them — for the tests
of bank statement files."""

from __future__ import annotations

from decimal import Decimal

from openpyxl import Workbook

from tests.helpers.excel import active_sheet
from tests.helpers.kapital import OWN_TIN

HC_IBAN = "AZ85PAHA40090AZNHC0190000001"  # the current account in manat
CARD_IBAN = "AZ21PAHA40090AZNHK0290000001"  # the card account
USD_IBAN = "AZ76PAHA40190USDHC0190000001"
OWN = "NUMUNE MMC"
CARD = "471321******1727"
ACCOUNT_HEADERS = [
    "Əməliyyat tarixi",
    "İcra tarixi",
    "Ödəyən/Benefisiar",
    "Təyinat",
    "İstinad No",
    "VÖEN",
    "Mədaxil",
    "Məxaric",
]
CARD_HEADERS = [
    "Əməliyyat tarixi",
    "Təyinat",
    "Kart nömrəsi",
    "Mədaxil",
    "İstinad No",
    "Məxaric",
    "Balans",
]


def bank_day(day: str) -> str:
    y, m, d = day.split("-")
    return f"{d}.{m}.{y}"


def _head(iban: str, period: tuple[str, str], side: int) -> list[list[object]]:
    """The rows over the table: six empty, the title, the account, the period."""
    gap: list[object] = [""] * (side - 2)
    return [
        *([[]] * 6),
        ["HESAB ÜZRƏ ÇIXARIŞ", "", *gap, OWN],
        ["IBAN:", iban, *gap, "Ünvan: BAKU BAKU AZERBAIJAN"],
        ["Müddət:", f"{bank_day(period[0])} - {bank_day(period[1])}", *gap, f"VÖEN: {OWN_TIN}"],
        ["Tarix:", "03.10.2026 10:22", *gap, OWN_TIN],
        [],
        [],
    ]


def _foot() -> list[list[object]]:
    return [
        [],
        ['"PAŞA Bank" Açıq Səhmdar Cəmiyyəti', "", "", "Yusif Məmmədəliyev küçəsi, 13"],
        ["VÖEN: 1700767721 Bank kodu: 505141", "", "", "Bakı şəh., AZ1005"],
    ]


def _save(path, rows: list[list[object]]):
    book = Workbook()
    sheet = active_sheet(book)
    for row in rows:
        sheet.append(row or [None])
    book.save(path)
    return path


def pasha_file(
    path, iban, currency, opening, lines, period=("2026-09-01", "2026-09-30"), rate="1.7"
):
    """A current account's statement: `lines` — (day, the other side's cell, purpose,
    «İstinad No», VÖEN, amount), money out below zero; an account in a currency has «AZN
    ekvivalent» (at `rate`) and, at the end, its balance in manat."""
    foreign = currency != "AZN"
    headers = [*ACCOUNT_HEADERS, *(["AZN ekvivalent"] if foreign else []), "Balans"]
    pad: list[object] = [""] * (len(headers) - 4)
    first, last = bank_day(period[0]), bank_day(period[1])
    balance = Decimal(opening)
    rows = [
        *_head(iban, period, 5 if foreign else 4),
        headers,
        [first, "", f"DÖVRÜN ƏVVƏLİNƏ BALANS {currency}", *pad, balance],
        [first, "", f"MÖVCUD BALANS {currency}", *pad, balance],
    ]
    money_in = money_out = Decimal(0)
    for day, other, memo, number, tin, amount in lines:
        value = Decimal(amount)
        balance += value
        money_in += max(value, Decimal(0))
        money_out += max(-value, Decimal(0))
        row = [bank_day(day), bank_day(day), other, memo, number, tin]
        row += [value if value > 0 else None, -value if value < 0 else None]
        row += [abs(value) * Decimal(rate)] if foreign else []
        rows.append([*row, balance])
    turnover = [money_in, money_out, *([""] if foreign else [])]
    rows.append([last, "", f"DÖVRÜN SONUNA BALANS {currency}", "", "", "", *turnover, balance])
    rows.append([last, "", f"MÖVCUD BALANS {currency}", *pad, balance])
    if foreign:
        rows.append([last, "", "DÖVRÜN SONUNA BALANS AZN", *pad, balance * Decimal(rate)])
    return _save(path, rows + _foot())


def pasha_card_file(path, iban, opening, lines, period=("2026-09-01", "2026-09-30")):
    """A card account's statement: `lines` — (day, purpose, card, «İstinad No», amount);
    after the table — «Faiz», the bank's table of interest."""
    first, last = bank_day(period[0]), bank_day(period[1])
    balance = Decimal(opening)
    rows = [
        *_head(iban, period, 3),
        CARD_HEADERS,
        [first, "DÖVRÜN ƏVVƏLİNƏ BALANS AZN", "", "", "", "", balance],
        [first, "MÖVCUD BALANS AZN", "", "", "", "", balance],
    ]
    money_in = money_out = Decimal(0)
    for day, memo, card, number, amount in lines:
        value = Decimal(amount)
        balance += value
        money_in += max(value, Decimal(0))
        money_out += max(-value, Decimal(0))
        rows.append(
            [
                bank_day(day),
                memo,
                card,
                value if value > 0 else None,
                number,
                -value if value < 0 else None,
                balance,
            ]
        )
    rows.append([last, "DÖVRÜN SONUNA BALANS AZN", "", money_in, "", money_out, balance])
    rows.append([last, "MÖVCUD BALANS AZN", "", "", "", "", balance])
    rows += _foot()
    rows += [
        [],
        ["Faiz"],
        ["İcra tarixi", "Təyinat", "", "Mədaxil", "Məxaric", "Balans"],
        [first, "DÖVRÜN ƏVVƏLİNƏ BALANS AZN", "", "", "", Decimal("-0.01")],
        [last, "DÖVRÜN SONUNA BALANS AZN", "", Decimal("0.01"), 0, 0],
    ]
    return _save(path, rows)
