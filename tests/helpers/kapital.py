"""A statement file in Kapital Bank's form, as the internet bank gives it — for the tests
of bank statement files."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from openpyxl import Workbook

from tests.helpers.excel import active_sheet

OWN_TIN = "1400000001"
VIAL = "LLC 'VIAL-CAS-BEL' / NOVODVORSKIJ S"
AZN_IBAN = "AZ11AIIB40040000000000000001"
EUR_IBAN = "AZ22AIIB40140000000000000002"
OWN_NAME = "″ALFA-BETA TEST″ MƏHDUD MƏSULİYYƏTLİ CƏMİYYƏTİ"
HEADERS = [
    "№",
    "Tarix",
    "Sənədin nömrəsi",
    "Əks hesabın nömrəsi, adı və vöen-i",
    "Məbləğ",
    "Valyuta",
    "AZN dəyəri",
    "Balans",
    "Təyinat",
]


def kapital_file(path, iban, currency, opening, lines, tin=OWN_TIN):
    """A statement in Kapital Bank's form: `lines` — (day, number, other side, amount,
    base amount, purpose); the balances are counted as the bank shows them."""
    book = Workbook()
    sheet = active_sheet(book)
    sheet.title = "Hesabdan Çıxarış"
    sheet["A1"] = "Hesabdan çıxarış / Account statement"
    closing = Decimal(opening) + sum(Decimal(x[3]) for x in lines)
    header = [
        ("Müştərinin Adı / Client's name", OWN_NAME, "Çıxarışın tarixi / Statement date", "x"),
        ("Hesab nömrəsi / Account number", iban, "Hesabın valyutası / Account currency", currency),
        (
            "Hesabın tipi / Account type",
            "Cari hesab",
            "Dövr üçün / For period",
            "01/08/2026 - 05/08/2026",
        ),
        ("VÖEN / Tax id", tin, "Filial adı / Branch name", "Port Baku (290)"),
        ("Cəmi dövriyyələr kredit", "0 AZN", "Cəmi dövriyyələr debit", "0 AZN"),
        ("İlkin qalıq", f"{opening} {currency} (0 AZN)", "Son qalıq", f"{closing} {currency}"),
    ]
    for n, row in enumerate(header, 4):
        for column, value in zip("ABCD", row, strict=True):
            sheet[f"{column}{n}"] = value
    for column, value in zip("ABCDEFGHI", HEADERS, strict=True):
        sheet[f"{column}13"] = value
    balance = Decimal(opening)
    for n, (day, number, other, amount, base, memo) in enumerate(lines, 1):
        balance += Decimal(amount)
        values = [n, datetime.fromisoformat(day), number, other, Decimal(amount), currency]
        values += [Decimal(base), balance, memo]
        for column, value in zip("ABCDEFGHI", values, strict=True):
            sheet[f"{column}{13 + n}"] = value
    book.save(path)
    return path


CARD_NUMBER = "4169 **** **** 1234"
CARD_HEADERS = ["Tarix", "Məxaric", "Mədaxil", "Balans", "Təsvir"]


def kapital_card_file(
    path,
    opening,
    lines,
    card=CARD_NUMBER,
    period="01-01-2026 - 31-03-2026",
    taken="31-03-2026 13:16:10",
    balance=None,
):
    """A card's statement in Kapital Bank's form («Kartdan çıxarış»): every cell is text,
    a value stands some cells after its label (the cells between are merged); `lines` —
    (day «14-01-2026», amount, description), money out below zero; `balance` — the head's
    (None — after the last line). The table ends with «Toplam»."""
    book = Workbook()
    sheet = active_sheet(book)
    sheet.title = "Sheet0"
    after = Decimal(opening) + sum(Decimal(x[1]) for x in lines)
    head = {
        "A2": "Kartdan çıxarış / Card statement",
        "A3": "Çıxarışın tarixi / Statement date:",
        "F3": taken,
        "A5": "Müştərinin Adı / Client's Name",
        "F5": "ALFA-BETA TEST MMC",
        "A7": "Kartın növü / Card Type",
        "E7": "VSDC Business new",
        "F7": "Hesabın valyutası / Account Currency",
        "I7": "AZN",
        "A8": "Kartın nömrəsi / Card Number",
        "E8": card,
        "F8": "Dövr üçün / For Period",
        "I8": period,
        "A9": "Kartın bitmə tarixi / Card expiration date ",
        "E9": "31-05-2027",
        "F9": "Balans / Balance",
        "I9": str(after if balance is None else balance),
    }
    for cell, value in head.items():
        sheet[cell] = value
    for column, value in zip("ABCDE", CARD_HEADERS, strict=True):
        sheet[f"{column}11"] = value
    left, row = Decimal(opening), 11
    for row, (day, amount, memo) in enumerate(lines, 12):
        left += Decimal(amount)
        out = str(-Decimal(amount)) if Decimal(amount) < 0 else ""
        came = str(Decimal(amount)) if Decimal(amount) > 0 else ""
        for column, value in zip("ABCDE", [day, out, came, str(left), memo], strict=True):
            sheet[f"{column}{row}"] = value
    sheet[f"A{row + 1}"] = "Toplam"
    sheet[f"B{row + 1}"] = str(-sum(Decimal(x[1]) for x in lines if Decimal(x[1]) < 0))
    sheet[f"C{row + 1}"] = str(sum(Decimal(x[1]) for x in lines if Decimal(x[1]) > 0))
    book.save(path)
    return path
