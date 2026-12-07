"""PAŞA Bank's statement files (D146): the three forms read, their lines loaded into the bank.

The company (VÖEN 1400000001) has in PAŞA Bank a current account and a card account in
manat (51) and an account in dollars (52; 1 USD = 1.7000 ₼), and a manat account in
Kapital. September 2026, hand-calculated:

The current account, opening 1 000.00:
  02.09  +1 697.50  from the USD account, N…CNV0001                 2 697.50  a conversion
  02.09  −1 475.10  SAFI KARE MMC, N…XOBC0002                       1 222.40  a supplier
  02.09      −2.95  Pasha Bank «Charge for…», the same N…XOBC0002   1 219.45  the bank's fee
  03.09    −200.00  to the card account, N…INT10003                 1 019.45  a transfer
  12.09     −51.99  Pasha Bank «Interest Payment of the Loan»         967.46  the bank's: what?

The USD account, opening 5 000.00 USD:
  02.09  −1 000.00  to the current account, N…CNV0001               4 000.00  the conversion
  03.09     −50.00  to the card account, N…CNV0005                  3 950.00  a conversion
  09.09     −30.00  Pasha Bank «CHARGE FOR VISA B2B PAYMENT»        3 920.00  the bank's fee
  09.09    −350.00  PrimeGlobal abroad, the same N…VS020006         3 570.00  a supplier
  28.09  +1 700.00  VIALTO through the bank's own account           5 270.00  a customer

The card account, opening 10.00 — the form names nobody:
  03.09    +200.00  «HESABIN MOHKEMLENDIRILMESI», N…INT10003          210.00  the transfer
  03.09     +84.88  the same words, N…CNV0005                         294.88  the conversion
  03.09     −40.12  a purchase, ANTHROPIC* CLAUDE SUB                 254.76  a supplier
  03.09      −0.20  «Conversion fee»                                  254.56  the bank's fee
  04.09      −0.30  «Purchase fee»                                    254.26  the bank's fee
  04.09     −20.00  a purchase, Pulz*government                       234.26  a supplier
  09.09     +40.00  «Diger bank hesabinin mohkemlen dirilmesi»        274.26  own money: whose?
  15.09      −4.25  «Interest liquidation»                            270.01  the bank's: what?

The transfer is one operation and each conversion one conversion, in whatever order the
three files come: the card account's line is known by the number it shares with the
other account's line. The 40.00 came from Kapital: Kapital's file has it as −40.00 to the
card account's IBAN."""

from __future__ import annotations

import pytest

from modern_gl.application.bank import CUSTOMER, FEE, OTHER, SUPPLIER, TRANSFER
from modern_gl.application.bank.file_import import CONVERSION, file_operations, iban_places
from modern_gl.application.bank.files import BankFileError, read_bank_file
from modern_gl.application.bank.files.pasha import BANK_TIN, other_side
from modern_gl.application.bank.imported import DRAFT, KNOWN, POSTED
from modern_gl.application.chart_csv import apply_chart_template
from modern_gl.application.conversion.calc import load_conversion
from modern_gl.domain.currency import parse_rate
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file
from tests.helpers.pasha import (
    CARD,
    CARD_IBAN,
    HC_IBAN,
    OWN,
    USD_IBAN,
    pasha_card_file,
    pasha_file,
)

BANK = "Pasha Bank"
TRANSFER_REF, TO_HC, TO_CARD = "002INT10003", "002CNV0001", "002CNV0005"
NOT_NAMED = "перевод между своими счетами: банк не назвал счёт — выберите"
HC_LINES = [
    (
        "2026-09-02",
        f"{USD_IBAN}\r{OWN}\rBAKU\rAZERBAIJAN",
        "Currency exchange (SPOT) AZN/USD 1.6975 HESABIN MOHKEMLENDIRILMESI",
        TO_HC,
        "",
        "1697.5",
    ),
    (
        "2026-09-02",
        "AZ86AIIB40060019440295085102\rSAFI KARE MMC",
        "Outgoing XOHKS payment  23.02.2026 TARIXLI MUQAVILE VE MT260211804811 QAIMEYE ESASEN",
        "002XOBC0002",
        "1400698021",
        "-1475.1",
    ),
    ("2026-09-02", BANK, "Charge for Outgoing XOHKS Payment", "002XOBC0002", "", "-2.95"),
    (
        "2026-09-03",
        f"/{CARD_IBAN}\r{OWN}",
        "Internal payment  HESABIN MOHKEMLENDIRILMESI",
        TRANSFER_REF,
        OWN_TIN,
        "-200",
    ),
    (
        "2026-09-12",
        BANK,
        "Interest Payment of the Loan DCL90000001-22 17.00%",
        "002ZTRF0004",
        "",
        "-51.99",
    ),
]
EXCHANGE = "Currency exchange (SPOT) AZN/USD 1.6975 HESABIN MOHKEMLENDIRILMESI"
VIALTO = (
    "AZ53PAHA15025USDBF\r/KZ0383201D0200622002\rVIALTO PARTNERS KAZAKHSTAN LLP\r"
    "77/7,NP 8A,AL-FARABI AVENUE"
)
USD_LINES = [
    ("2026-09-02", f"/{HC_IBAN}\r{OWN}\rBAKU", EXCHANGE, TO_HC, "", "-1000"),
    ("2026-09-03", f"/{CARD_IBAN}\r{OWN}\rBAKU", EXCHANGE, TO_CARD, "", "-50"),
    ("2026-09-09", BANK, "CHARGE FOR VISA B2B PAYMENT", "002VS020006", "", "-30"),
    (
        "2026-09-09",
        "/GB66NWBK60730128017560\rPrimeGlobal EMEA Limited\rSUITE 21 HILTON HALL",
        "ANNUAL MEMBERSHIP FEE INV NO INV 27142",
        "002VS020006",
        "",
        "-350",
    ),
    (
        "2026-09-28",
        VIALTO,
        "Incoming SWIFT payment  INVOICE V007/2026",
        "000SWI10007",
        "0200622002",
        "1700",
    ),
]
TOP_UP = "HESABIN MOHKEMLENDIRILMESI"
FROM_KAPITAL = "000AZI10012"
CARD_LINES = [
    ("2026-09-03", TOP_UP, "-", TRANSFER_REF, "200"),
    ("2026-09-03", TOP_UP, "-", TO_CARD, "84.88"),
    (
        "2026-09-03",
        "03.09.2026 00:00:00 FRGN_V Purchase ANTHROPIC* CLAUDE SUB 23,60 USD",
        CARD,
        "005EXFV0008",
        "-40.12",
    ),
    ("2026-09-03", "03.09.2026 00:00:00 Conversion fee 0,20 AZN", CARD, "005EXD10009", "-0.2"),
    ("2026-09-04", "02.09.2026 23:01:10 Purchase fee 0,30 AZN", CARD, "005EXD10010", "-0.3"),
    (
        "2026-09-04",
        "02.09.2026 23:01:10 CBAR Purchase Pulz*government 20,00 AZN",
        CARD,
        "005EXDK0011",
        "-20",
    ),
    ("2026-09-09", "Diger bank hesabinin mohkemlen dirilmesi", "-", FROM_KAPITAL, "40"),
    ("2026-09-15", "Interest liquidation", "-", "002ZTRF0013", "-4.25"),
]
KAPITAL_LINE = (
    "2026-09-09",
    "3100 / 900",
    f"{CARD_IBAN} / {OWN} / {OWN_TIN}",
    "-40",
    "-40",
    "DIGER BANK HESABININ MOHKEMLENDIRILMESI",
)


@pytest.fixture
def hc(tmp_path):
    return read_bank_file(pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", HC_LINES))


@pytest.fixture
def usd(tmp_path):
    return read_bank_file(pasha_file(tmp_path / "usd.xlsx", USD_IBAN, "USD", "5000", USD_LINES))


@pytest.fixture
def card(tmp_path):
    return read_bank_file(pasha_card_file(tmp_path / "card.xlsx", CARD_IBAN, "10", CARD_LINES))


@pytest.fixture
def kapital(tmp_path):
    path = kapital_file(tmp_path / "k.xlsx", AZN_IBAN, "AZN", "100", [KAPITAL_LINE])
    return read_bank_file(path)


@pytest.fixture
def firm(ledger):
    cid = ledger.create_company("ООО Три счёта")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    bank, foreign = ledger.account_id(cid, "51"), ledger.account_id(cid, "52")
    dollar = ledger.currency_id(cid, "USD")
    ledger.bank.add_bank_account(cid, "PAŞA AZN", bank, "current", iban=HC_IBAN)
    ledger.bank.add_bank_account(cid, "PAŞA kart", bank, "current", iban=CARD_IBAN)
    ledger.bank.add_bank_account(cid, "Kapital AZN", bank, "current", iban=AZN_IBAN)
    ledger.bank.add_bank_account(
        cid, "PAŞA USD", foreign, "currency", currency_id=dollar, iban=USD_IBAN
    )
    for day in ("2026-09-02", "2026-09-03", "2026-09-09", "2026-09-28"):
        ledger.set_rate(cid, "USD", day, parse_rate("1.7"))
    return {"cid": cid, "places": iban_places(ledger.conn, cid)}


def operations(ledger, cid, kind) -> list[tuple[str, str, int]]:
    """(reference, the document's status, the amount) of the bank operations of a kind."""
    rows = ledger.conn.execute(
        "SELECT o.reference, d.status, (SELECT SUM(l.amount) FROM bank_operation_lines l "
        "WHERE l.operation_id = o.id) AS amount FROM bank_operations o "
        "JOIN documents d ON d.id = o.document_id "
        "WHERE o.company_id = ? AND o.kind = ? ORDER BY o.reference",
        (cid, kind),
    )
    return [(r["reference"], r["status"], r["amount"]) for r in rows]


def conversions(ledger, cid) -> list[tuple[str, int, int]]:
    """(status, the dollars out, the manat in) of every conversion, by its day."""
    ids = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions ORDER BY id")]
    found = [load_conversion(ledger.conn, cid, i) for i in ids]
    return sorted(
        (c.status, c.source.amount if c.source else 0, c.target.amount if c.target else 0)
        for c in found
    )


BOTH = [("posted", 5000, 8488), ("posted", 100000, 169750)]


def states(done) -> dict[str, str]:
    return {row.op.reference: row.state for row in done.rows}


# ---- the forms ------------------------------------------------------------------------


def test_the_current_account_is_read_as_the_bank_shows_it(hc):
    assert (hc.bank, hc.bank_tin, hc.iban, hc.currency, hc.owner_tin) == (
        "PAŞA Bank",
        "1700767721",
        HC_IBAN,
        "AZN",
        OWN_TIN,
    )
    assert (hc.date_from, hc.date_to, hc.opening, hc.closing) == (
        "2026-09-01",
        "2026-09-30",
        100000,
        96746,
    )
    assert [(x.day, x.amount, x.balance, x.fee) for x in hc.lines] == [
        ("2026-09-02", 169750, 269750, False),
        ("2026-09-02", -147510, 122240, False),
        ("2026-09-02", -295, 121945, True),
        ("2026-09-03", -20000, 101945, False),
        ("2026-09-12", -5199, 96746, False),  # the bank's, and no charge: its words do not say
    ]
    payment, charge = hc.lines[1], hc.lines[2]
    assert (payment.iban, payment.name, payment.tin) == (
        "AZ86AIIB40060019440295085102",
        "SAFI KARE MMC",
        "1400698021",
    )
    # the charge shares the payment's «İstinad No»: its reference is marked
    assert (payment.reference, charge.reference) == ("002XOBC0002", "002XOBC0002/K")
    assert payment.group == charge.group == "002XOBC0002"
    assert (charge.iban, charge.name, charge.tin) == ("", "Pasha Bank", BANK_TIN)
    assert (hc.lines[3].iban, hc.lines[3].tin) == (CARD_IBAN, OWN_TIN)
    assert len({x.reference for x in hc.lines}) == 5


def test_an_account_in_a_currency_has_its_value_in_manat(usd):
    assert (usd.iban, usd.currency, usd.opening, usd.closing) == (USD_IBAN, "USD", 500000, 527000)
    assert [(x.amount, x.base_amount, x.balance, x.fee) for x in usd.lines] == [
        (-100000, -170000, 400000, False),
        (-5000, -8500, 395000, False),
        (-3000, -5100, 392000, True),  # before the payment it is charged for
        (-35000, -59500, 357000, False),
        (170000, 289000, 527000, False),
    ]
    assert [x.reference for x in usd.lines[2:4]] == ["002VS020006/K", "002VS020006"]
    abroad = usd.lines[4]  # behind the bank's own account: «VÖEN» is no VÖEN of theirs
    assert (abroad.iban, abroad.name, abroad.tin) == (
        "KZ0383201D0200622002",
        "VIALTO PARTNERS KAZAKHSTAN LLP",
        "",
    )


def test_a_card_account_names_the_shop_the_bank_and_the_company(card):
    assert (card.iban, card.currency, card.opening, card.closing) == (CARD_IBAN, "AZN", 1000, 27001)
    assert [(x.amount, x.balance, x.name, x.tin, x.fee) for x in card.lines] == [
        (20000, 21000, "", OWN_TIN, False),
        (8488, 29488, "", OWN_TIN, False),
        (-4012, 25476, "ANTHROPIC* CLAUDE SUB", "", False),
        (-20, 25456, "", "", True),
        (-30, 25426, "", "", True),
        (-2000, 23426, "Pulz*government", "", False),
        (4000, 27426, "", OWN_TIN, False),
        (-425, 27001, "Pasha Bank", BANK_TIN, False),
    ]
    assert all(x.iban == "" for x in card.lines)  # «Faiz» after the table is not read
    assert card.lines[0].reference == TRANSFER_REF  # the other account's line has it too
    assert card.lines[3].reference == "005EXD10009/K"


def test_the_other_side_is_lines_in_a_cell():
    assert other_side("/AZ27PAHA40060AZNHC0190005366\rKASPIAN LLC", "1300177201") == (
        "AZ27PAHA40060AZNHC0190005366",
        "KASPIAN LLC",
        "1300177201",
    )
    assert other_side("AZ30PAHA40060AZNHC0100735727  \rNEFES LLC\rAPT 4", "1305756471") == (
        "AZ30PAHA40060AZNHC0100735727",
        "NEFES LLC",
        "1305756471",
    )
    # a person: the last line is no part of the name; no VÖEN
    assert other_side("/AZ17PAHA41010AZNFK0490064768\rRAMIN RAMAZANOV\r157EH84", "") == (
        "AZ17PAHA41010AZNFK0490064768",
        "RAMIN RAMAZANOV",
        "",
    )
    # through the bank's own account, the bank's VÖEN beside it: the payer is abroad
    assert other_side("AZ74PAHA45080USDBL  \r/352610001\r1/VISA INC\r1700767721", BANK_TIN) == (
        "352610001",
        "VISA INC",
        "",
    )
    assert other_side("Pasha Bank", "") == ("", "Pasha Bank", BANK_TIN)


def test_a_file_whose_balances_do_not_agree_is_not_loaded(tmp_path):
    from openpyxl import load_workbook

    from tests.helpers.excel import active_sheet

    path = pasha_card_file(tmp_path / "bad.xlsx", CARD_IBAN, "10", CARD_LINES[:2])
    book = load_workbook(path)
    active_sheet(book)["G17"] = 295  # the balance after the second line: 294.88
    book.save(path)
    with pytest.raises(BankFileError, match=r"строка 2: остаток 295\.00.*по строкам 294\.88"):
        read_bank_file(path)


# ---- what the lines are ---------------------------------------------------------------


def test_what_each_line_is(firm, hc, usd, card):
    """The card account's file first: its lines of the transfer and of the conversion
    name no account — the other accounts' lines of the same numbers name the card's."""
    places = firm["places"]
    ops = file_operations([card, hc, usd], places, OWN_TIN)
    assert [(op.kind, op.direction, op.amount) for op in ops] == [
        (TRANSFER, "in", 20000),
        (CONVERSION, "in", 8488),
        (SUPPLIER, "out", 4012),
        (FEE, "out", 20),
        (FEE, "out", 30),
        (SUPPLIER, "out", 2000),
        (TRANSFER, "in", 4000),  # from another bank: no file here names it
        (OTHER, "out", 425),
        (CONVERSION, "in", 169750),
        (SUPPLIER, "out", 147510),
        (FEE, "out", 295),
        (TRANSFER, "out", 20000),
        (OTHER, "out", 5199),
        (CONVERSION, "out", 100000),
        (CONVERSION, "out", 5000),
        (FEE, "out", 3000),
        (SUPPLIER, "out", 35000),
        (CUSTOMER, "in", 170000),
    ]
    assert [ops[i].target for i in (0, 1, 6)] == [places[HC_IBAN], places[USD_IBAN], None]


@pytest.mark.parametrize("order", ["card first", "card last"])
def test_the_three_files_together_make_one_transfer_and_two_conversions(
    ledger, firm, hc, usd, card, order
):
    """Whatever the order: one transfer of 200.00, the conversions 1 000.00 USD →
    1 697.50 and 50.00 USD → 84.88, the four fees — 2.95, 30.00 USD, 0.20 and 0.30; the
    40.00 nobody names waits as a draft that says so."""
    cid = firm["cid"]
    files = [card, hc, usd] if order == "card first" else [hc, usd, card]
    done = ledger.bank.import_bank_files(cid, files, firm["places"])
    assert operations(ledger, cid, TRANSFER) == [
        (FROM_KAPITAL, "draft", 4000),
        (TRANSFER_REF, "posted", 20000),
    ]
    assert conversions(ledger, cid) == BOTH
    assert operations(ledger, cid, FEE) == [
        ("002VS020006/K", "posted", 3000),
        ("002XOBC0002/K", "posted", 295),
        ("005EXD10009/K", "posted", 20),
        ("005EXD10010/K", "posted", 30),
    ]
    [waits] = [row for row in done.rows if row.op.reference == FROM_KAPITAL]
    assert (waits.state, waits.reason) == (DRAFT, NOT_NAMED)

    again = ledger.bank.import_bank_files(cid, files, firm["places"])
    assert {row.state for row in again.rows} == {KNOWN}
    assert operations(ledger, cid, TRANSFER)[1] == (TRANSFER_REF, "posted", 20000)
    assert conversions(ledger, cid) == BOTH


def test_the_card_account_alone_after_the_others(ledger, firm, hc, usd, card):
    """The current and the USD accounts first: the transfer is posted, the conversion to
    the card account waits for its other side. The card account's file brings it — its
    line names no account, the conversion in the books has its number."""
    cid = firm["cid"]
    first = ledger.bank.import_bank_files(cid, [hc, usd], firm["places"])
    assert (states(first)[TRANSFER_REF], states(first)[TO_CARD]) == (POSTED, DRAFT)
    assert conversions(ledger, cid) == [("draft", 5000, 0), ("posted", 100000, 169750)]

    second = ledger.bank.import_bank_files(cid, [card], firm["places"])
    assert (states(second)[TRANSFER_REF], states(second)[TO_CARD]) == (KNOWN, POSTED)
    assert conversions(ledger, cid) == BOTH
    assert operations(ledger, cid, TRANSFER) == [
        (FROM_KAPITAL, "draft", 4000),
        (TRANSFER_REF, "posted", 20000),
    ]


def test_the_card_account_alone_before_the_others(ledger, firm, hc, usd, card):
    """The card account's file alone: nothing says where its three top-ups came from —
    drafts. The other files name the card account: the drafts become the transfer and
    the conversion's side, not seconds of them."""
    cid = firm["cid"]
    first = ledger.bank.import_bank_files(cid, [card], firm["places"])
    waiting = [(r.op.reference, r.state, r.reason) for r in first.rows if r.op.kind == TRANSFER]
    assert waiting == [
        (TRANSFER_REF, DRAFT, NOT_NAMED),
        (TO_CARD, DRAFT, NOT_NAMED),
        (FROM_KAPITAL, DRAFT, NOT_NAMED),
    ]

    ledger.bank.import_bank_files(cid, [hc, usd], firm["places"])
    assert operations(ledger, cid, TRANSFER) == [
        (FROM_KAPITAL, "draft", 4000),
        (TRANSFER_REF, "posted", 20000),
    ]
    assert conversions(ledger, cid) == BOTH


def test_money_from_another_bank_is_the_transfer_its_file_brought(ledger, firm, card, kapital):
    """Kapital's file first: Dt 51 card / Kt 51 Kapital 40.00 under Kapital's number. The
    card account's +40.00 of that day names nobody — it is that transfer, not a second.
    The +200.00 is not: no account's operation onto the card account is in the books."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [kapital], firm["places"])
    done = ledger.bank.import_bank_files(cid, [card], firm["places"])
    assert (states(done)[FROM_KAPITAL], states(done)[TRANSFER_REF]) == (KNOWN, DRAFT)
    assert operations(ledger, cid, TRANSFER) == [
        (TO_CARD, "draft", 8488),  # the USD account's file is not loaded either
        (TRANSFER_REF, "draft", 20000),
        ("3100", "posted", 4000),
    ]


@pytest.mark.parametrize("order", ["card first", "kapital first"])
def test_both_banks_files_loaded_together_make_one_transfer(ledger, firm, card, kapital, order):
    """Neither file is in the books: Kapital's −40.00 to the card account's IBAN and the
    card account's +40.00 of 09.09 that names nobody are one transfer of 40.00."""
    cid = firm["cid"]
    files = [card, kapital] if order == "card first" else [kapital, card]
    done = ledger.bank.import_bank_files(cid, files, firm["places"])
    assert sorted([states(done)[FROM_KAPITAL], states(done)["3100"]]) == [KNOWN, POSTED]
    posted = [x for x in operations(ledger, cid, TRANSFER) if x[1] == "posted"]
    assert [x[2] for x in posted] == [4000]
    again = ledger.bank.import_bank_files(cid, files, firm["places"])
    assert {row.state for row in again.rows} == {KNOWN}
    assert len(operations(ledger, cid, TRANSFER)) == 3  # and the two top-ups that wait


def test_a_line_of_the_file_is_not_another_lines_transfer(ledger, firm, hc, tmp_path):
    """The current account's file brought 200.00 onto the card account on 03.09. The card
    account's file has two +200.00 that day: one is that transfer's line (the same
    number), the other came from elsewhere — it is not known by the first one's
    operation."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [hc], firm["places"])
    twice = [CARD_LINES[0], ("2026-09-03", TOP_UP, "-", "000AZI10099", "200")]
    file = read_bank_file(pasha_card_file(tmp_path / "two.xlsx", CARD_IBAN, "10", twice))
    done = ledger.bank.import_bank_files(cid, [file], firm["places"])
    assert [row.state for row in done.rows] == [KNOWN, DRAFT]
