"""Bank statement files (D146): Kapital Bank's form read, its lines loaded into the bank.

Two files of one company (VÖEN 1400000001), as the internet bank gives them. Hand-calculated:

AZN account (51, Kapital AZN), 01.08–05.08.2026, opening 5 000.00:
  03.08  −1 000.00  Alfa, «MT2608 00000001» (unpaid 1 180.00)   → posted: 60.1 1 000.00
  03.08      −1.00  the bank's fee                               → posted: 91.2
  03.08    −300.00  Beta, not in the directory, no e-qaimə       → draft, nobody added
  03.08    −100.00  Alfa, «MT260899999999» — not unpaid          → draft
  04.08     −52.00  DSMF (Treasury), budget code 4121211         → draft: no tax account yet
  04.08  +1 925.00  from the EUR account                         → conversion, posted
  05.08    −180.00  Alfa, «MT260800000001» (still 180.00)        → posted: 60.1 180.00
  balances: 03.08 3 599.00, 04.08 5 472.00, 05.08 5 292.00

EUR account (52, Kapital EUR), opening 2 000.00 EUR:
  04.08  −1 000.00  to the AZN account (the same reference)      → the conversion's source
  04.08      −6.00  «Konvertasiya üzrə xidmət haqqı»             → the conversion's fee
  05.08    +500.00  VIAL-CAS-BEL abroad, no VÖEN                 → draft: not in the directory
  balances: 04.08 994.00, 05.08 1 494.00

The conversion: 1 000.00 EUR (at 2.0000 — 2 000.00 ₼) → 1 925.00 ₼, fee 6.00 EUR.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import Workbook

from modern_gl.application.bank import (
    CUSTOMER,
    FEE,
    OTHER,
    SALARY,
    SUPPLIER,
    TAX,
    TRANSFER,
    BankPlace,
    load_bank_operation,
)
from modern_gl.application.bank.file_import import (
    CONVERSION,
    budget_code,
    file_operations,
    iban_places,
    lines_in_books,
    tax_lines_as_before,
)
from modern_gl.application.bank.files import BankFileError, read_bank_file
from modern_gl.application.bank.files.kapital import other_side
from modern_gl.application.bank.imported import DRAFT, KNOWN, LINKED, POSTED, SKIPPED
from modern_gl.application.bank.operations import OUT, BankLine, BankOperationInput
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.conversion.calc import load_conversion
from modern_gl.application.currencies import days_without_rate
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.accounts import BANK_FEE
from modern_gl.domain.currency import parse_rate
from modern_gl.i18n import tr
from tests.helpers.excel import active_sheet
from tests.helpers.kapital import (
    AZN_IBAN,
    EUR_IBAN,
    OWN_NAME,
    OWN_TIN,
    VIAL,
    kapital_file,
)
from tests.helpers.qt import tree_item

PERIOD = "01/08/2026 - 05/08/2026"
BANK = "KAPITAL / 9900003611"
# Beta, new: added under the bank's name (its VÖEN known), its payment an advance?
BETA_WAITS = "в назначении нет e-qaimə и долга нет — аванс?"


AZN_LINES = [
    (
        "2026-08-03",
        "1001 / 501",
        "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
        "-1000",
        "-1000",
        "MT2608 00000001 e-qaimeye esasen",
    ),
    (
        "2026-08-03",
        "1002 / 501",
        f"AZ96AIIB00000670130001944290 / {BANK}",
        "-1",
        "-1",
        "501 saylı əməliyyat üzrə xidmət haqqı",
    ),
    (
        "2026-08-03",
        "1003 / 502",
        "AZ44AIIB00000000000000000002 / BETA MMC / 2200000002",
        "-300",
        "-300",
        "muqavileye esasen avans",
    ),
    (
        "2026-08-03",
        "1004 / 503",
        "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
        "-100",
        "-100",
        "MT260899999999 e-qaimeye esasen",
    ),
    (
        "2026-08-04",
        "1005 / 504",
        "AZ36CTRE00000000000007017617 / DSMF MERKEZI SOSIAL SIGORTA FUI / 1300115511",
        "-52",
        "-52",
        "41212112026 IYUL DSMF 3 FAIZ SOSIAL AYIRMALAR",
    ),
    (
        "2026-08-04",
        "2001 / 600",
        f"{EUR_IBAN} / {OWN_NAME} / {OWN_TIN}",
        "1925",
        "1925",
        "Hesabin mohkemlendirilmesi-Valyuta mubadilesi",
    ),
    (
        "2026-08-05",
        "1006 / 505",
        "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
        "-180",
        "-180",
        "MT260800000001",
    ),
]
EUR_LINES = [
    (
        "2026-08-04",
        "2001 / 600",
        f"{AZN_IBAN} / {OWN_NAME} / {OWN_TIN}",
        "-1000",
        "-2000",
        "Hesabin mohkemlendirilmesi-Valyuta mubadilesi",
    ),
    (
        "2026-08-04",
        "2002 / 600",
        f"AZ41AIIB00000680200001978290 / {BANK}",
        "-6",
        "-12",
        "Konvertasiya üzrə xidmət haqqı 6.00(EUR)",
    ),
    (
        "2026-08-05",
        "2003 / 601",
        f"BY35PJCB30120763801000000978 / {VIAL}",
        "500",
        "1000",
        "PAYMENT FOR ETIKET CONTRACT 2407",
    ),
]


@pytest.fixture
def files(tmp_path):
    azn = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES)
    eur = kapital_file(tmp_path / "eur.xlsx", EUR_IBAN, "EUR", "2000", EUR_LINES)
    return read_bank_file(azn), read_bank_file(eur)


@pytest.fixture
def firm(ledger):
    cid = ledger.create_company("ООО Тест выписок")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "52", "60.1", "80", "91.2")}
    eur = ledger.currency_id(cid, "EUR")
    azn_bank = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    eur_bank = ledger.bank.add_bank_account(
        cid, "Kapital EUR", acc["52"], "currency", currency_id=eur, iban=EUR_IBAN
    )
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    for day in ("2026-08-01", "2026-08-04", "2026-08-05"):
        ledger.set_rate(cid, "EUR", day, parse_rate("2"))
    ledger.post_new(
        cid,
        "2026-08-01",
        [
            PostingInput(acc["51"], acc["80"], "5000", [azn_bank], [owner]),
            PostingInput(acc["52"], acc["80"], "4000", [eur_bank], [owner], "", eur, "2000"),
            PostingInput(acc["26"], acc["60.1"], "1180", [cost], [alfa], invoice="MT260800000001"),
        ],
    )
    places = iban_places(ledger.conn, cid)
    return {"cid": cid, "acc": acc, "eur": eur, "alfa": alfa, "places": places}


def by_reference(ledger, cid):
    return {
        r["reference"]: r["id"]
        for r in ledger.conn.execute(
            "SELECT id, reference FROM bank_operations WHERE company_id = ?", (cid,)
        )
    }


def lines(ledger, cid, operation_id):
    op = load_bank_operation(ledger.conn, cid, operation_id)
    codes = {r["id"]: r["code"] for r in ledger.conn.execute("SELECT id, code FROM accounts")}
    return op, [(codes.get(x.account_id), x.amount, x.invoice) for x in op.lines]


# ---- the form -------------------------------------------------------------------------


def test_the_file_is_read_as_the_bank_shows_it(files):
    azn, eur = files
    assert (azn.bank, azn.iban, azn.currency, azn.owner_tin) == (
        "Kapital Bank",
        AZN_IBAN,
        "AZN",
        OWN_TIN,
    )
    assert (azn.date_from, azn.date_to, azn.opening, azn.closing) == (
        "2026-08-01",
        "2026-08-05",
        500000,
        529200,
    )
    first = azn.lines[0]
    assert (first.reference, first.group, first.day, first.amount, first.balance) == (
        "1001",
        "501",
        "2026-08-03",
        -100000,
        400000,
    )
    assert (first.iban, first.name, first.tin) == (
        "AZ33UBAZ00000000000000000001",
        "ALFA MMC",
        "1100000001",
    )
    # the amount is the account's currency, whatever the «Valyuta» column says
    assert (eur.currency, eur.lines[0].amount) == ("EUR", -100000)
    assert eur.closing == 149400


def test_an_account_in_another_bank_may_come_with_a_slash():
    assert other_side(f"/AZ21PAHA40090AZNHK0290065279 / {OWN_NAME} / {OWN_TIN}") == (
        "AZ21PAHA40090AZNHK0290065279",
        OWN_NAME,
        OWN_TIN,
    )


def test_the_other_side_abroad_keeps_its_name():
    assert other_side("BY35PJCB3012 / LLC 'VIAL-CAS-BEL' / NOVODVORSKIJ S") == (
        "BY35PJCB3012",
        "LLC 'VIAL-CAS-BEL' / NOVODVORSKIJ S",
        "",
    )
    assert other_side("769273913707 / SHENZHEN JASSWAY INFOTECH CO., LTD. /") == (
        "769273913707",
        "SHENZHEN JASSWAY INFOTECH CO., LTD.",
        "",
    )
    assert other_side("AZ31AIIB450190N9446485926290 / POS terminal /") == (
        "AZ31AIIB450190N9446485926290",
        "POS terminal",
        "",
    )


def test_a_file_whose_balances_do_not_agree_is_not_loaded(tmp_path):
    path = kapital_file(tmp_path / "bad.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES[:2])
    from openpyxl import load_workbook

    book = load_workbook(path)
    active_sheet(book)["H15"] = Decimal("3998")  # the bank's balance after the second line
    book.save(path)
    with pytest.raises(BankFileError, match=r"строка 2: остаток 3 998\.00"):
        read_bank_file(path)


def test_a_form_of_another_bank_is_said_so(tmp_path):
    book = Workbook()
    active_sheet(book)["A1"] = "Çıxarış"
    book.save(tmp_path / "other.xlsx")
    with pytest.raises(BankFileError, match=r"форма выписки не распознана.*Kapital Bank"):
        read_bank_file(tmp_path / "other.xlsx")


# ---- what a line is -------------------------------------------------------------------


def test_what_each_line_is(firm, files):
    ops = file_operations(files, firm["places"], OWN_TIN)
    assert [(op.reference, op.kind, op.direction, op.amount) for op in ops] == [
        ("1001", SUPPLIER, "out", 100000),
        ("1002", FEE, "out", 100),
        ("1003", SUPPLIER, "out", 30000),
        ("1004", SUPPLIER, "out", 10000),
        ("1005", TAX, "out", 5200),
        ("2001", CONVERSION, "in", 192500),
        ("1006", SUPPLIER, "out", 18000),
        ("2001", CONVERSION, "out", 100000),  # its fee 2002 is taken into the conversion
        ("2003", CUSTOMER, "in", 50000),
    ]
    assert [f.reference for f in ops[7].fees] == ["2002"]
    assert ops[0].invoices == (("MT260800000001", None),)


def test_the_bank_the_treasury_and_own_accounts(firm, files, tmp_path):
    other = [
        (
            "2026-08-03",
            "3001 / 701",
            f"AZ19AIIB00000450190086944290 / {BANK}",
            "-577.72",
            "-577.72",
            "38810944014592560199 AGAYEV ROVSAN Amak haqqi",
        ),
        (
            "2026-08-03",
            "3002 / 701",
            f"AZ63AIIB00000450190089944290 / {BANK}",
            "-4.62",
            "-4.62",
            "AGAYEV ROVSAN Amak haqqi - XIDMƏT HAQQI",
        ),
        (
            "2026-08-03",
            "3003 / 702",
            "AZ48CTRE00000000000000014001 / ALFA MMC / 1100000001",
            "-180",
            "-180",
            "EDV odenisi MT2608 00000001",
        ),
        (
            "2026-08-03",
            "3004 / 703",
            "AZ24AIIB45019019440048941000 / KAPITAL BANK ASC / 9900003611",
            "-26.31",
            "-26.31",
            "VID=497;İcbari Sığorta Bürosu",
        ),
        (
            "2026-08-03",
            "3005 / 704",
            "AZ31AIIB450190N9446485926290 / POS terminal /",
            "0.09",
            "0.09",
            "Pos-Terminal üzrə əməliyyatlar",
        ),
        (
            "2026-08-03",
            "3006 / 705",
            f"AZ99AIIB40040000000000000099 / {OWN_NAME} / {OWN_TIN}",
            "100",
            "100",
            "Hesabin mohkemlendirilmesi",
        ),
    ]
    found = read_bank_file(kapital_file(tmp_path / "x.xlsx", AZN_IBAN, "AZN", "1000", other))
    ops = file_operations([found], firm["places"], OWN_TIN)
    assert [(op.kind, op.pays_vat) for op in ops] == [
        (SALARY, False),
        (FEE, False),
        (SUPPLIER, True),  # to the supplier's ƏDV deposit: the ƏDV of the e-qaimə
        (OTHER, False),  # paid through the bank: the user says what it is
        (OTHER, False),  # cards' takings by the POS
        (TRANSFER, False),  # the company's account the books do not know
    ]
    assert ops[5].target is None
    assert budget_code("41212112026 IYUL DSMF") == "4121211"
    assert budget_code("IYUL DSMF") == ""
    assert budget_code("4121211DSMF isci terefinden") == "4121211"  # no year after it
    assert budget_code("38810944014592560199 AGAYEV") == ""  # an account, not a code


# ---- the import -----------------------------------------------------------------------


def test_the_import_posts_what_is_sure_and_drafts_the_rest(ledger, firm, files):
    cid = firm["cid"]
    done = ledger.bank.import_bank_files(cid, files, firm["places"])
    states = {(row.op.reference, row.op.direction): (row.state, row.reason) for row in done.rows}
    assert {k: s for k, (s, _) in states.items()} == {
        ("1001", "out"): POSTED,
        ("1002", "out"): POSTED,
        ("1003", "out"): DRAFT,
        ("1004", "out"): DRAFT,
        ("1005", "out"): DRAFT,
        ("2001", "in"): POSTED,
        ("2001", "out"): POSTED,
        ("2002", "out"): POSTED,  # the conversion's fee
        ("1006", "out"): POSTED,
        ("2003", "in"): DRAFT,
    }
    assert states[("1003", "out")][1] == BETA_WAITS
    assert (
        states[("1004", "out")][1] == "e-qaimə MT260899999999 нет среди неоплаченных у контрагента"
    )
    assert states[("1005", "out")][1] == "налог: выберите счёт (код бюджета 4121211)"
    assert states[("2003", "in")][1] == f"контрагента нет в справочнике: {VIAL}"
    assert (done.posted, done.drafts, done.known, done.unknown_parties) == (6, 4, 0, 1)

    ids = by_reference(ledger, cid)
    alfa, alfa_lines = lines(ledger, cid, ids["1001"])
    assert (alfa.status, alfa.counterparty_id) == ("posted", firm["alfa"])
    assert alfa_lines == [("60.1", 100000, "MT260800000001")]
    assert lines(ledger, cid, ids["1006"])[1] == [("60.1", 18000, "MT260800000001")]
    fee, fee_lines = lines(ledger, cid, ids["1002"])
    assert (fee.kind, fee.status, fee_lines) == (FEE, "posted", [("91.2", 100, "")])
    assert "2001" not in ids  # a conversion, not a bank operation

    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    conversion = load_conversion(ledger.conn, cid, conversion_id)
    assert conversion.status == "posted"
    assert conversion.source is not None and conversion.target is not None
    assert (conversion.source.amount, conversion.source.currency_id) == (100000, firm["eur"])
    assert (conversion.target.amount, conversion.target.reference) == (192500, "2001")
    assert [f.amount for f in conversion.fees] == [600]


def test_every_day_gets_the_banks_balance(ledger, firm, files):
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, files, firm["places"])
    closings = {
        (r["account_id"], r["date_from"]): (r["bank_closing"], r["source"])
        for r in ledger.conn.execute("SELECT * FROM bank_statements WHERE company_id = ?", (cid,))
    }
    acc = firm["acc"]
    assert closings == {
        (acc["51"], "2026-08-03"): (359900, "file"),
        (acc["51"], "2026-08-04"): (547200, "file"),
        (acc["51"], "2026-08-05"): (529200, "file"),
        (acc["52"], "2026-08-04"): (99400, "file"),
        (acc["52"], "2026-08-05"): (149400, "file"),
    }


def test_loading_again_adds_nothing(ledger, firm, files):
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, files, firm["places"])
    count = ledger.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    again = ledger.bank.import_bank_files(cid, files, firm["places"])
    assert {row.state for row in again.rows} == {KNOWN}
    assert (again.posted, again.drafts, again.unknown_parties) == (0, 0, 0)
    assert ledger.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == count


def test_the_preview_writes_nothing(ledger, firm, files):
    cid = firm["cid"]
    count = ledger.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    seen = ledger.bank.preview_bank_files(cid, files, firm["places"])
    assert (seen.posted, seen.drafts) == (6, 4)
    assert all(row.document_id is None for row in seen.rows)
    assert ledger.conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == count
    assert ledger.conn.execute("SELECT COUNT(*) FROM bank_statements").fetchone()[0] == 0


def test_only_the_lines_taken_are_loaded(ledger, firm, files):
    cid = firm["cid"]
    done = ledger.bank.import_bank_files(cid, files, firm["places"], take={"1001", "2001"})
    assert done.unknown_parties == 0  # Beta and VIAL-CAS-BEL were left out
    loaded = [row for row in done.rows if row.state != SKIPPED]
    assert sorted((row.op.reference, row.state) for row in loaded) == [
        ("1001", POSTED),
        ("2001", POSTED),
        ("2001", POSTED),
        ("2002", POSTED),
    ]
    # the six lines not ticked are said so, none goes unsaid: 10 lines in the files
    left = [row for row in done.rows if row.state == SKIPPED]
    assert sorted(row.op.reference for row in left) == [
        "1002",
        "1003",
        "1004",
        "1005",
        "1006",
        "2003",
    ]
    assert {row.reason for row in left} == {"галочка снята"} and done.skipped == 6
    every_line_is_said(ledger, cid, files, done)


def test_a_conversion_waits_for_the_other_file(ledger, firm, files):
    """The AZN file alone: the conversion is a draft with its side; the EUR file finishes
    it and posts it."""
    cid = firm["cid"]
    azn, eur = files
    first = ledger.bank.import_bank_files(cid, [azn], firm["places"])
    [row] = [r for r in first.rows if r.op.reference == "2001"]
    assert (row.state, row.reason) == (DRAFT, "вторая сторона — в выписке другого счёта")
    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    draft = load_conversion(ledger.conn, cid, conversion_id)
    assert (draft.status, draft.source, draft.target is not None) == ("draft", None, True)

    second = ledger.bank.import_bank_files(cid, [eur], firm["places"])
    states = sorted((r.op.reference, r.state) for r in second.rows)
    assert states == [("2001", POSTED), ("2002", POSTED), ("2003", DRAFT)]
    done = load_conversion(ledger.conn, cid, conversion_id)
    assert done.status == "posted"
    assert done.source is not None and done.source.amount == 100000
    assert [f.amount for f in done.fees] == [600]
    assert ledger.conn.execute("SELECT COUNT(*) FROM currency_conversions").fetchone()[0] == 1


def iban_of_eur(ledger, cid, iban):
    """The EUR account's IBAN as the books keep it ("" — not known yet)."""
    ledger.conn.execute(
        "UPDATE bank_account_details SET iban = ? WHERE company_id = ? AND kind = 'currency'",
        (iban, cid),
    )


def every_line_is_said(ledger, cid, files, done):
    """The rule of every bank and form: a line of a file loaded has a row — and, unless
    the row says it was left out (or is held, with why), is in the books on its own bank
    account. (A conversion's fee is in the conversion: checked by its line.)"""
    rows = {(r.op.reference, r.op.place.key): r for r in done.rows}
    there = lines_in_books(ledger.conn, cid)
    places = iban_places(ledger.conn, cid)
    in_conversions = {
        f.reference for op in file_operations(files, places, OWN_TIN) for f in op.fees
    }
    for file in files:
        place = places[file.iban]
        for line in file.lines:
            row = rows.get((line.reference, place.key))
            assert row is not None, f"{file.file_name}: {line.reference} goes unsaid"
            if row.state == SKIPPED or (row.state == KNOWN and row.reason):
                continue
            if line.reference in in_conversions:
                continue
            key = (line.reference, place.account_id, place.value_id)
            assert key in there, f"{line.reference} is not in the books"


def test_a_side_loaded_as_a_transfer_becomes_the_conversion(ledger, firm, files):
    """The AZN file loaded while the EUR account's IBAN was not known: its conversion line
    is a transfer draft. Both files loaded again: the draft gives way to the conversion —
    1 000.00 EUR → 1 925.00 ₼, fee 6.00 EUR, posted; one conversion, no transfer left."""
    cid = firm["cid"]
    azn, eur = files
    alone = {AZN_IBAN: firm["places"][AZN_IBAN]}
    iban_of_eur(ledger, cid, "")
    first = ledger.bank.import_bank_files(cid, [azn], alone)
    iban_of_eur(ledger, cid, EUR_IBAN)
    [row] = [r for r in first.rows if r.op.reference == "2001"]
    assert (row.op.kind, row.state) == (TRANSFER, DRAFT)

    again = ledger.bank.import_bank_files(cid, [azn, eur], firm["places"])
    states = {(r.op.reference, r.op.direction): r.state for r in again.rows}
    assert states[("2001", "in")] == states[("2001", "out")] == POSTED
    assert "2001" not in by_reference(ledger, cid)
    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    done = load_conversion(ledger.conn, cid, conversion_id)
    assert done.status == "posted"
    assert done.source is not None and done.target is not None
    assert (done.source.amount, done.target.amount) == (100000, 192500)
    assert [f.amount for f in done.fees] == [600]


def post_side_by_hand(ledger, firm, azn):
    """The AZN file loaded alone, its conversion line a transfer draft — posted by hand
    onto 57 (Dt 51 / Kt 57 1 925.00). -> the transfer's operation."""
    cid = firm["cid"]
    iban_of_eur(ledger, cid, "")
    ledger.bank.import_bank_files(cid, [azn], {AZN_IBAN: firm["places"][AZN_IBAN]})
    iban_of_eur(ledger, cid, EUR_IBAN)
    transfer_id = by_reference(ledger, cid)["2001"]
    op = load_bank_operation(ledger.conn, cid, transfer_id)
    line = replace(op.lines[0], account_id=ledger.account_id(cid, "57"))
    ledger.bank.save_bank_operation(cid, replace(op, lines=(line,)), transfer_id, post=True)
    return load_bank_operation(ledger.conn, cid, transfer_id)


def test_a_side_posted_by_hand_gives_way_to_the_conversion(ledger, firm, files):
    """The transfer posted by hand is the same line of the bank (its reference): both
    files loaded, the conversion takes its place — 1 000.00 EUR → 1 925.00 ₼, fee 6.00
    EUR, posted; the transfer is gone (the audit trail keeps it), 57 is at zero, and the
    rows say which operation the conversion replaced."""
    cid = firm["cid"]
    azn, eur = files
    op = post_side_by_hand(ledger, firm, azn)

    again = ledger.bank.import_bank_files(cid, [azn, eur], firm["places"])
    rows = [r for r in again.rows if r.op.reference in ("2001", "2002")]
    assert [r.state for r in rows] == [POSTED] * 3
    assert {r.reason for r in rows} == {
        tr("вместо проведённых вручную операций №{numbers}", numbers=str(op.number))
    }
    assert "2001" not in by_reference(ledger, cid)
    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    done = load_conversion(ledger.conn, cid, conversion_id)
    assert done.status == "posted"
    assert done.source is not None and done.target is not None
    assert (done.source.amount, done.target.amount) == (100000, 192500)
    assert [f.amount for f in done.fees] == [600]
    transit = ledger.account_id(cid, "57")
    balance = ledger.conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN debit_account_id = ? THEN amount ELSE -amount END), 0) "
        "FROM postings WHERE debit_account_id = ? OR credit_account_id = ?",
        (transit, transit, transit),
    ).fetchone()[0]
    assert balance == 0
    deleted = ledger.conn.execute(
        "SELECT COUNT(*) FROM audit_events WHERE entity = 'bank_operation' "
        "AND entity_id = ? AND action = 'delete'",
        (op.id,),
    ).fetchone()[0]
    assert deleted == 1


def test_the_other_file_alone_finishes_a_side_posted_by_hand(ledger, firm, files):
    """As it went in the parallel run: the AZN file was loaded first, its line of the
    conversion (+1 925.00, reference 2001) posted by hand onto 57. Then the EUR file is
    loaded alone, the window giving only its own IBAN. The bank gives the EUR line the
    same reference — it is not «уже есть»: the EUR account has no line of it. The
    conversion is made of both: 1 000.00 EUR out (the file) → 1 925.00 ₼ in (the operation
    posted by hand, which it replaces), fee 6.00 EUR, posted. EUR ends at
    2 000.00 − 1 000.00 − 6.00 = 994.00; the AZN account keeps its 1 925.00; 57 is at zero."""
    cid = firm["cid"]
    azn, eur = files
    op = post_side_by_hand(ledger, firm, azn)
    place = firm["places"][EUR_IBAN]

    done = ledger.bank.import_bank_files(cid, [eur], {EUR_IBAN: place})
    states = sorted((r.op.reference, r.op.kind, r.state) for r in done.rows)
    assert states == [
        ("2001", CONVERSION, POSTED),
        ("2002", FEE, POSTED),
        ("2003", CUSTOMER, DRAFT),
    ]
    assert done.skipped == 0
    [row] = [r for r in done.rows if r.op.reference == "2001"]
    assert row.reason == tr(
        "вместо проведённых вручную операций №{numbers}", numbers=str(op.number)
    )
    assert "2001" not in by_reference(ledger, cid)
    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    conversion = load_conversion(ledger.conn, cid, conversion_id)
    assert conversion.status == "posted"
    assert conversion.source is not None and conversion.target is not None
    assert (conversion.source.amount, conversion.target.amount) == (100000, 192500)
    assert [f.amount for f in conversion.fees] == [600]
    assert place_balance(ledger.conn, cid, place, "2026-08-05") == 99400
    transit = ledger.account_id(cid, "57")
    balance = ledger.conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN debit_account_id = ? THEN amount ELSE -amount END), 0) "
        "FROM postings WHERE debit_account_id = ? OR credit_account_id = ?",
        (transit, transit, transit),
    ).fetchone()[0]
    assert balance == 0
    every_line_is_said(ledger, cid, [eur], done)
    again = ledger.bank.import_bank_files(cid, [eur], {EUR_IBAN: place})
    assert (again.posted, again.drafts, again.skipped) == (0, 0, 0)


def test_every_line_of_a_file_is_said(ledger, firm, files):
    """Both files, one file, the same again: whatever is loaded, every line of it has a
    row, and what the row calls loaded is in the books on its own account."""
    cid = firm["cid"]
    azn, eur = files
    for loaded in ([azn], [eur], [azn, eur], [eur]):
        done = ledger.bank.import_bank_files(cid, loaded, firm["places"])
        assert done.skipped == 0
        every_line_is_said(ledger, cid, loaded, done)


def test_a_side_posted_in_a_closed_period_keeps_the_conversion_out(ledger, firm, files):
    """The transfer posted by hand lies in a closed period: nothing is replaced, no
    conversion is made over it — nothing doubled — and both lines say what to do."""
    cid = firm["cid"]
    azn, eur = files
    op = post_side_by_hand(ledger, firm, azn)
    ledger.set_closed_through(cid, "2026-08-31")
    try:
        again = ledger.bank.import_bank_files(cid, [azn, eur], firm["places"])
    finally:
        ledger.set_closed_through(cid, None)
    held = [r for r in again.rows if r.op.reference == "2001"]
    assert [r.state for r in held] == [KNOWN, KNOWN]
    assert all("№" + str(op.number) in r.reason and "закрытом" in r.reason for r in held)
    assert ledger.conn.execute("SELECT COUNT(*) FROM currency_conversions").fetchone()[0] == 0
    assert load_bank_operation(ledger.conn, cid, op.id).status == "posted"


def test_the_statement_says_why_a_line_waits(ledger, firm, files):
    """The import's reason outlives its window: the draft of 03.08 (Beta, a new
    sender the directory lacks) carries why in the statement; a person who
    saves the line has seen it — the note goes. The statements' journal names the drafts
    next to the difference: 03.08 by the bank 3 599.00, entered 3 999.00 — −400.00 and
    two drafts (Beta −300.00, Alfa −100.00)."""
    from modern_gl.application.bank.statement import statement
    from modern_gl.application.bank.statements import WAITS, bank_statements
    from modern_gl.application.bank.words import status_text

    cid = firm["cid"]
    place = firm["places"][AZN_IBAN]
    ledger.bank.import_bank_files(cid, files, firm["places"])
    day = statement(ledger.conn, cid, place, "2026-08-03", "2026-08-03")
    notes = {line.number: (line.status, line.note) for line in day.lines}
    ids = by_reference(ledger, cid)
    beta = load_bank_operation(ledger.conn, cid, ids["1003"])
    alfa = load_bank_operation(ledger.conn, cid, ids["1001"])
    assert notes[beta.number] == ("draft", BETA_WAITS)
    assert notes[alfa.number] == ("posted", "")

    [third] = [s for s in bank_statements(ledger.conn, cid, place) if s.date_from == "2026-08-03"]
    assert (third.difference, third.drafts) == (-40000, 2)
    # in words (2026-12-10): the bank's balance is 400.00 less than the program's
    # the two drafts are all of it (D299): the day waits for them, it does not differ
    assert (third.status, third.after_drafts) == (WAITS, 0)
    assert status_text(third) == tr("ждёт черновиков")

    who = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "counterparty"), "Бета")
    beta = replace(beta, counterparty_id=who)  # a person says who it is, then posts
    ledger.bank.save_bank_operation(cid, beta, beta.id, post=True, checked=True)
    day = statement(ledger.conn, cid, place, "2026-08-03", "2026-08-03")
    [seen] = [line for line in day.lines if line.number == beta.number]
    assert (seen.status, seen.note) == ("posted", "")


def typed_payment(ledger, firm, amount: int, invoice: str = "MT260800000001") -> int:
    """A payment to Alfa typed by hand on 03.08 — no statement reference — and posted,
    checked by the person who typed it. -> the operation."""
    cid = firm["cid"]
    place = firm["places"][AZN_IBAN]
    data = BankOperationInput(
        doc_date="2026-08-03",
        direction=OUT,
        account_id=place.account_id,
        subconto=place.subconto,
        kind=SUPPLIER,
        counterparty_id=firm["alfa"],
        lines=(BankLine(firm["acc"]["60.1"], amount, (), invoice),),
        memo="Оплата Альфа",
    )
    return ledger.bank.save_bank_operation(cid, data, post=True, checked=True)


def test_a_line_typed_by_hand_gets_the_reference(ledger, firm, files):
    """Alfa's 1 000.00 of 03.08 typed before the file came: the file's line «1001» —
    same account, day, direction and amount — is that operation. It gets the reference,
    stays posted and checked; no second operation, no new counterparty; the preview
    only says so. The statement of 03.08 stays: 5 000.00 − 1 000.00 − 1.00 = 3 999.00."""
    cid = firm["cid"]
    azn, _ = files
    typed = typed_payment(ledger, firm, 100000)

    preview = ledger.bank.preview_bank_files(cid, [azn], firm["places"])
    [row] = [r for r in preview.rows if r.op.reference == "1001"]
    assert (row.state, preview.linked) == (LINKED, 1)
    assert load_bank_operation(ledger.conn, cid, typed).reference == ""

    done = ledger.bank.import_bank_files(cid, [azn], firm["places"])
    [row] = [r for r in done.rows if r.op.reference == "1001"]
    assert row.state == LINKED and row.document_id is not None
    assert (done.posted, done.drafts, done.linked) == (2, 4, 1)
    linked = load_bank_operation(ledger.conn, cid, typed)
    assert (linked.reference, linked.status, linked.checked) == ("1001", "posted", True)
    assert [
        r["id"]
        for r in ledger.conn.execute("SELECT id FROM bank_operations WHERE reference = '1001'")
    ] == [typed]
    from modern_gl.application.bank.statement import statement

    day = statement(ledger.conn, cid, firm["places"][AZN_IBAN], "2026-08-03", "2026-08-03")
    assert (day.opening, day.closing) == (500000, 399900)


def test_several_lines_typed_by_hand_hold_the_files_line(ledger, firm, files):
    """Two payments of 1 000.00 typed on 03.08 and one such line in the file: which one
    it is nobody knows — the file's line waits as a draft that says so, both typed ones
    keep no reference, nothing is doubled by the import itself."""
    cid = firm["cid"]
    azn, _ = files
    first, second = typed_payment(ledger, firm, 100000), typed_payment(ledger, firm, 100000)
    done = ledger.bank.import_bank_files(cid, [azn], firm["places"])
    [row] = [r for r in done.rows if r.op.reference == "1001"]
    why = tr("за этот день введено вручную строк на эту сумму: {n} — проверьте дубли", n=2)
    assert (row.state, row.reason, done.linked) == (DRAFT, why, 0)
    held = ledger.conn.execute(
        "SELECT note FROM bank_operations WHERE document_id = ?", (row.document_id,)
    ).fetchone()["note"]
    assert held == why
    for typed in (first, second):
        assert load_bank_operation(ledger.conn, cid, typed).reference == ""


def test_a_draft_conversion_is_posted_once_the_rate_is_there(ledger, firm, files):
    """Loaded before the EUR rate of 04.08 was there: a draft. The rate set, the files
    loaded again: the same conversion is posted, 1 000.00 EUR → 1 925.00 ₼ with its fee
    6.00 EUR — not a second one."""
    cid = firm["cid"]
    ledger.delete_rate(cid, "EUR", "2026-08-04")
    ledger.delete_rate(cid, "EUR", "2026-08-01")
    ledger.bank.import_bank_files(cid, files, firm["places"])
    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    assert load_conversion(ledger.conn, cid, conversion_id).status == "draft"

    ledger.set_rate(cid, "EUR", "2026-08-04", parse_rate("2"))
    again = ledger.bank.import_bank_files(cid, files, firm["places"])
    assert {r.state for r in again.rows if r.op.reference in ("2001", "2002")} == {POSTED}
    assert [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")] == [
        conversion_id
    ]
    done = load_conversion(ledger.conn, cid, conversion_id)
    assert done.status == "posted" and [f.amount for f in done.fees] == [600]


def test_a_fee_loaded_again_joins_its_draft_conversion(ledger, firm, files):
    """The conversion's fee posted apart (then deleted) and the conversion a draft: loaded
    again, the fee 6.00 EUR goes into the conversion, not into a bank operation."""
    cid = firm["cid"]
    ledger.delete_rate(cid, "EUR", "2026-08-04")
    ledger.delete_rate(cid, "EUR", "2026-08-01")
    ledger.bank.import_bank_files(cid, files, firm["places"])
    [conversion_id] = [r[0] for r in ledger.conn.execute("SELECT id FROM currency_conversions")]
    draft = load_conversion(ledger.conn, cid, conversion_id)
    ledger.conversion.save_conversion(cid, replace(draft, fees=()), conversion_id, post=False)

    ledger.set_rate(cid, "EUR", "2026-08-04", parse_rate("2"))
    ledger.bank.import_bank_files(cid, files, firm["places"])
    assert "2002" not in by_reference(ledger, cid)
    done = load_conversion(ledger.conn, cid, conversion_id)
    assert done.status == "posted" and [f.amount for f in done.fees] == [600]


def test_what_the_import_posts_waits_to_be_checked(ledger, firm, files):
    """Posted by the import — not checked: the next to check after Alfa's payment is the
    fee; marked checked, it is skipped; unposted, it waits again."""
    from modern_gl.application.bank import next_to_check

    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, files[:1], firm["places"])
    ids = by_reference(ledger, cid)
    payment, fee = ids["1001"], ids["1002"]
    assert not load_bank_operation(ledger.conn, cid, fee).checked
    assert next_to_check(ledger.conn, cid, payment) == fee
    assert ledger.bank.mark_checked(cid, [fee, ids["1003"]], True) == 1  # 1003 is a draft
    assert load_bank_operation(ledger.conn, cid, fee).checked
    assert next_to_check(ledger.conn, cid, payment) != fee
    ledger.bank.unpost_bank_operation(cid, fee)
    assert not load_bank_operation(ledger.conn, cid, fee).checked
    op = load_bank_operation(ledger.conn, cid, fee)
    ledger.bank.save_bank_operation(cid, op, fee, post=True, checked=True)  # the form
    assert load_bank_operation(ledger.conn, cid, fee).checked
    ledger.bank.save_bank_operation(cid, op, fee, post=True)  # a rebuild keeps it
    assert load_bank_operation(ledger.conn, cid, fee).checked


SEPTEMBER_DSMF = (
    "2026-09-04",
    "1105 / 604",
    "AZ36CTRE00000000000007017617 / DSMF MERKEZI SOSIAL SIGORTA FUI / 1300115511",
    "-55",
    "-55",
    "41212112026 AVQUST DSMF 3 FAIZ",
)


def test_a_tax_is_posted_as_the_last_one_with_its_code(ledger, firm, files, tmp_path):
    """August's DSMF is a draft — its account a guess, September's waits too; given its
    account (69) and posted, September's goes there itself."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, files[:1], firm["places"])
    path = kapital_file(tmp_path / "sep.xlsx", AZN_IBAN, "AZN", "5292", [SEPTEMBER_DSMF])
    september = read_bank_file(path)
    seen = ledger.bank.preview_bank_files(cid, [september], firm["places"])
    assert [r.state for r in seen.rows] == [DRAFT]

    tax_id = by_reference(ledger, cid)["1005"]
    op = load_bank_operation(ledger.conn, cid, tax_id)
    fixed = replace(op.lines[0], account_id=ledger.account_id(cid, "69"))
    ledger.bank.save_bank_operation(cid, replace(op, lines=(fixed,)), tax_id, post=True)
    done = ledger.bank.import_bank_files(cid, [september], firm["places"])
    assert [(r.state, r.lines[0][0]) for r in done.rows] == [(POSTED, "69")]


def test_tax_drafts_loaded_together_learn_from_the_first_posted(ledger, firm, files, tmp_path):
    """August's and September's DSMF (52.00 and 55.00, code 4121211) are loaded before
    either is posted: both wait with no account — the chart has several tax accounts, and
    68.1 would be a guess. August's given 69 and posted: September's draft, opened, is
    offered 69 with its own 55.00; August's own (posted) — nothing."""
    cid = firm["cid"]
    path = kapital_file(tmp_path / "sep.xlsx", AZN_IBAN, "AZN", "5292", [SEPTEMBER_DSMF])
    ledger.bank.import_bank_files(cid, [files[0], read_bank_file(path)], firm["places"])
    ids = by_reference(ledger, cid)
    assert lines(ledger, cid, ids["1005"])[1] == [(None, 5200, "")]
    september = load_bank_operation(ledger.conn, cid, ids["1105"])
    assert lines(ledger, cid, ids["1105"])[1] == [(None, 5500, "")]
    assert tax_lines_as_before(ledger.conn, cid, september) is None  # nothing posted yet

    august = load_bank_operation(ledger.conn, cid, ids["1005"])
    account = ledger.account_id(cid, "69")
    fixed = replace(august.lines[0], account_id=account)
    ledger.bank.save_bank_operation(cid, replace(august, lines=(fixed,)), ids["1005"], post=True)
    found = tax_lines_as_before(ledger.conn, cid, september)
    assert found is not None
    assert [(x.account_id, x.amount) for x in found] == [(account, 5500)]
    august = load_bank_operation(ledger.conn, cid, ids["1005"])
    assert tax_lines_as_before(ledger.conn, cid, august) is None
    # an account chosen by hand in a draft is not a guess: it stays
    other = replace(september.lines[0], account_id=ledger.account_id(cid, "68.2"))
    ledger.bank.save_bank_operation(
        cid, replace(september, lines=(other,)), ids["1105"], post=False
    )
    september = load_bank_operation(ledger.conn, cid, ids["1105"])
    assert tax_lines_as_before(ledger.conn, cid, september) is None


SEPTEMBER_FEE = (
    "2026-09-04",
    "1106 / 605",
    f"AZ96AIIB00000670130001944290 / {BANK}",
    "-2",
    "-2",
    "605 saylı əməliyyat üzrə xidmət haqqı",
)


def test_a_fee_goes_to_the_account_of_the_settings_not_as_last_time(ledger, firm, files, tmp_path):
    """August's fee went to 91.2; the settings then say 26 — September's goes to 26."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, files[:1], firm["places"])
    ledger.set_account_role(cid, BANK_FEE, firm["acc"]["26"])
    path = kapital_file(tmp_path / "sep.xlsx", AZN_IBAN, "AZN", "5292", [SEPTEMBER_FEE])
    done = ledger.bank.import_bank_files(cid, [read_bank_file(path)], firm["places"])
    assert [(r.state, r.lines[0][0]) for r in done.rows] == [(POSTED, "26")]
    assert lines(ledger, cid, by_reference(ledger, cid)["1106"])[1] == [("26", 200, "")]


def test_the_lines_marked_go_to_another_account(ledger, firm, files):
    """The fee 1.00 loaded onto 91.2 goes to 26 with the item «Комиссия банка»: still
    posted, its posting is Dt 26 Kt 51 1.00; Alfa's payment, marked too, has no 91.2."""
    cid, acc = firm["cid"], firm["acc"]
    ledger.bank.import_bank_files(cid, files[:1], firm["places"])
    ids = by_reference(ledger, cid)
    moved = ledger.bank.change_line_account(cid, [ids["1001"], ids["1002"]], acc["91.2"], acc["26"])
    assert moved == 1
    fee, fee_lines = lines(ledger, cid, ids["1002"])
    assert (fee.status, fee_lines) == ("posted", [("26", 100, "")])
    item = ledger.conn.execute(
        "SELECT name FROM subconto_values WHERE id = ?", (fee.lines[0].subconto[0],)
    ).fetchone()
    assert item["name"] == "Комиссия банка"
    postings = ledger.conn.execute(
        "SELECT debit_account_id, credit_account_id, amount FROM postings WHERE document_id = ?",
        (fee.document_id,),
    ).fetchall()
    assert [tuple(r) for r in postings] == [(acc["26"], acc["51"], 100)]
    assert lines(ledger, cid, ids["1001"])[1] == [("60.1", 100000, "MT260800000001")]


def test_a_file_of_another_firm_is_not_loaded(ledger, firm, tmp_path):
    path = kapital_file(
        tmp_path / "x.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES[:1], tin="1999999999"
    )
    with pytest.raises(BankFileError, match="выписка счёта другой фирмы"):
        ledger.bank.import_bank_files(firm["cid"], [read_bank_file(path)], firm["places"])


def test_the_account_chosen_for_a_file_keeps_its_iban(ledger, tmp_path):
    cid = ledger.create_company("ООО Без IBAN")
    apply_chart_template(ledger, cid, "1c77", "ru")
    account = ledger.account_id(cid, "51")
    value = ledger.bank.add_bank_account(cid, "Kapital", account, "current")
    place = BankPlace(account, value, "Kapital", "51", None, "", "bank")
    assert iban_places(ledger.conn, cid) == {}
    path = kapital_file(tmp_path / "x.xlsx", AZN_IBAN, "AZN", "0", [])
    ledger.bank.import_bank_files(cid, [read_bank_file(path)], {AZN_IBAN: place})
    assert list(iban_places(ledger.conn, cid)) == [AZN_IBAN]


# ---- the window -----------------------------------------------------------------------


@pytest.fixture
def session(ledger, firm):
    from modern_gl.application.catalog import Catalog
    from modern_gl.desktop.session import Session

    messages: list[str] = []
    cid = firm["cid"]
    s = Session(
        ledger.conn, ledger, cid, "ООО Тест", Catalog(ledger.conn, cid), notify=messages.append
    )
    s.working_date = date(2026, 8, 5)
    return s, messages


def test_the_window_shows_the_lines_to_check_first_and_posts(qtbot, firm, session, tmp_path):
    """Both files: each finds its account by the IBAN; the drafts above with why; the
    Treasury's line unticked stays out; the balances by the bank beside the books'."""
    from PySide6.QtCore import Qt

    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog

    s, _messages = session
    azn = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES)
    eur = kapital_file(tmp_path / "eur.xlsx", EUR_IBAN, "EUR", "2000", EUR_LINES)
    dialog = BankFileDialog(s, [azn, eur])
    qtbot.addWidget(dialog)
    assert [box.currentData() for box in dialog.accounts.values()] == [
        firm["places"][AZN_IBAN],
        firm["places"][EUR_IBAN],
    ]
    rows = dialog.rows.rows()
    assert [r.state for r in rows[:4]] == [DRAFT] * 4  # what to check — above
    assert {r.state for r in rows[4:]} == {POSTED}
    assert by_reference(s.ledger, s.company_id) == {}  # nothing written yet
    # after the posted lines the books have 5 000 − 1 000 − 1 + 1 925 − 180 = 5 744.00:
    # the drafts (−300 − 100 − 52) are the difference with the bank's 5 292.00
    drafts = tr(" — сойдётся, когда будут проведены черновики ({drafts})", drafts="-452.00")
    assert drafts in dialog.balances.text()
    assert dialog.balances.objectName() == "secondary"  # no alarm: the drafts make it

    tax = next(n for n, r in enumerate(rows) if r.op.reference == "1005")
    tree_item(dialog.rows, tax).setCheckState(0, Qt.CheckState.Unchecked)
    # the DSMF's 52.00 left out: the books will not meet the bank — said so
    less = tr("в банке на {amount} меньше, чем в программе", amount="452.00")
    assert " — " + less in dialog.balances.text()
    left_out = tr("не загружено строк: {n} на {amount}", n=1, amount="-52.00")
    assert left_out in dialog.balances.text()  # what the difference is made of
    dialog.post_button.click()
    assert dialog.imported is not None
    assert (dialog.imported.posted, dialog.imported.drafts) == (6, 3)
    assert "1005" not in by_reference(s.ledger, s.company_id)
    # the line left out is not gone from the window: above, with why; 10 lines in all
    from modern_gl.desktop.bank_page.import_rows import STATE

    assert dialog.imported.skipped == 1
    assert dialog.rows.topLevelItemCount() == 10
    texts = [tree_item(dialog.rows, n).text(STATE) for n in range(4)]
    assert "не загружена: галочка снята" in texts
    assert tr("Строк в файлах: {n}. ", n=10) in dialog.status.text()
    assert left_out in dialog.balances.text()
    assert dialog.close_button.text() == tr("Готово")
    row = next(r for r in dialog.rows.rows() if r.op.reference == "1001")
    item = dialog.rows.topLevelItem(dialog.rows.rows().index(row))
    dialog.rows.itemDoubleClicked.emit(item, 0)
    assert dialog.chosen_document == row.document_id is not None


def test_the_statement_names_its_drafts(qtbot, ledger, firm, session, files):
    """Under the statement of 03.08: «Расхождение −400,00: черновиков 2 — …», not a guess
    about a fee; the journal's row says the same."""
    from modern_gl.desktop.bank_page import BankPage
    from modern_gl.domain.money import format_minor

    s, _ = session
    ledger.bank.import_bank_files(firm["cid"], files, firm["places"])
    page = BankPage(s)
    qtbot.addWidget(page)
    page.drill(page.model.rows[1])  # Kapital AZN
    [third] = [r for r in page.model.rows if r.date_from == "2026-08-03"]
    page.drill(third)
    assert page.reconcile.verdict.text() == tr(
        "Расхождение {amount}: черновиков {n} — они не двигают остаток; проведите их или удалите",
        amount=format_minor(-40000),
        n=2,
    )


def test_the_days_without_a_rate_are_found(ledger, firm):
    """EUR has rates of 01.08, 04.08 and 05.08: of the lines' days only 06.08 lacks one;
    the manat needs none, a currency the company has not is left out."""
    needs = [("EUR", "2026-08-04"), ("EUR", "2026-08-06"), ("AZN", "2026-08-06")]
    needs += [("XYZ", "2026-08-06")]
    assert days_without_rate(ledger.conn, firm["cid"], needs) == {"EUR": ["2026-08-06"]}


def test_the_window_loads_the_missing_rates(qtbot, firm, session, tmp_path):
    """No EUR rate on 04.08: the conversion waits, said above the lines; «Загрузить курсы
    ЦБА» loads it (2.0000) and the lines are shown again — the conversion is posted."""
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog

    s, _messages = session
    s.ledger.delete_rate(s.company_id, "EUR", "2026-08-04")
    s.ledger.delete_rate(s.company_id, "EUR", "2026-08-01")
    s.fetch_rates = lambda day: {"EUR": (2_000_000, 1)}
    azn = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES)
    eur = kapital_file(tmp_path / "eur.xlsx", EUR_IBAN, "EUR", "2000", EUR_LINES)
    dialog = BankFileDialog(s, [azn, eur])
    qtbot.addWidget(dialog)
    conversion = next(r for r in dialog.rows.rows() if r.op.reference == "2001")
    assert conversion.state == DRAFT
    assert "EUR" in dialog.rates_note.text() and not dialog.rates.button.isHidden()
    dialog.rates.button.click()
    qtbot.waitUntil(lambda: dialog.rates.run is None, timeout=5000)
    assert dialog.rates_note.isHidden() and dialog.rates.button.isHidden()
    conversion = next(r for r in dialog.rows.rows() if r.op.reference == "2001")
    assert conversion.state == POSTED
    assert (
        s.ledger.conn.execute(
            "SELECT rate FROM currency_rates WHERE rate_date = '2026-08-04'"
        ).fetchone()["rate"]
        == 2_000_000
    )


def test_the_window_asks_where_the_fees_go(qtbot, firm, session, tmp_path):
    """The file has a fee (1.00): the window shows the fee account of the settings (91.2)
    above the lines; 26 chosen there is kept in the settings and the fee becomes 26."""
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog

    s, _messages = session
    azn = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES)
    dialog = BankFileDialog(s, [azn])
    qtbot.addWidget(dialog)
    fee = dialog.fee_account
    assert not fee.isHidden() and fee.box.currentData() == firm["acc"]["91.2"]
    fee.box.setCurrentIndex(fee.box.findData(firm["acc"]["26"]))
    assert s.ledger.account_role(s.company_id, BANK_FEE) == firm["acc"]["26"]
    row = next(r for r in dialog.rows.rows() if r.op.reference == "1002")
    assert row.lines[0][0] == "26"


def test_no_fee_in_the_file_no_question(qtbot, firm, session, tmp_path):
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog

    s, _messages = session
    eur = kapital_file(tmp_path / "eur.xlsx", EUR_IBAN, "EUR", "2000", EUR_LINES[:0])
    dialog = BankFileDialog(s, [eur])
    qtbot.addWidget(dialog)
    assert dialog.fee_account.isHidden()


def test_a_file_of_an_account_not_known_waits_for_the_choice(
    qtbot, ledger, firm, session, tmp_path
):
    """Offered are the accounts without an IBAN (Kapital AZN has another one) and a new
    one (D245); a free account there — nothing chosen by itself."""
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog

    s, _messages = session
    ledger.bank.add_bank_account(firm["cid"], "Новый счёт", firm["acc"]["51"], "current")
    other = "AZ55AIIB40040000000000000077"
    path = kapital_file(tmp_path / "x.xlsx", other, "AZN", "0", [])
    dialog = BankFileDialog(s, [path, tmp_path / "missing.xlsx"])
    qtbot.addWidget(dialog)
    box = dialog.accounts[other]
    assert box.currentData() is None
    assert box.itemText(1) == "Новый счёт"
    assert box.itemText(2).startswith(tr("+ новый счёт: {name}", name=""))
    assert box.count() == 3
    assert dialog.status.text().startswith(tr("Выберите счёт для: {files}.", files="x.xlsx"))
    assert "missing.xlsx" in dialog.errors.text()  # a file not read is said
    box.setCurrentIndex(1)
    assert not dialog.status.text().startswith(tr("Выберите счёт"))


def test_a_file_no_account_fits_says_so(qtbot, firm, session, tmp_path):
    from modern_gl.application.bank.file_accounts import NewFileAccount
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog

    s, _messages = session
    other = "AZ55AIIB40040000000000000077"
    dialog = BankFileDialog(s, [kapital_file(tmp_path / "x.xlsx", other, "AZN", "0", [])])
    qtbot.addWidget(dialog)
    box = dialog.accounts[other]  # Kapital AZN has another IBAN: only a new one (D245)
    assert box.itemText(0) == tr("— нет счёта с IBAN {iban} —", iban=other)
    assert isinstance(box.currentData(), NewFileAccount)
    assert box.count() == 2


def test_the_bank_page_loads_files_from_its_menu(qtbot, firm, session, monkeypatch, tmp_path):
    from modern_gl.desktop.bank_page import BankPage
    from modern_gl.desktop.bank_page import file_dialog as module

    s, _messages = session
    page = BankPage(s)
    qtbot.addWidget(page)
    titles = [item[0] for item in page.more_items() if item]
    assert tr("Загрузить выписку из файла…") in titles

    def run(dialog):
        dialog.post_button.click()
        return dialog.result()

    monkeypatch.setattr(module.BankFileDialog, "exec", run)
    azn = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", AZN_LINES)
    page.load_bank_files([str(azn)])
    assert "1001" in by_reference(s.ledger, s.company_id)


# ---- what nobody knows: the unidentified account (D184) -------------------

UNKNOWN_LINE = (
    "2026-08-06",
    "1201 / 701",
    f"AZ96AIIB00000670130001944290 / {BANK}",
    "250",
    "250",
    "Geri qaytarma",
)


def unknown_file(tmp_path):
    path = kapital_file(tmp_path / "unknown.xlsx", AZN_IBAN, "AZN", "5000", [UNKNOWN_LINE])
    return read_bank_file(path)


def test_a_line_nobody_knows_is_posted_to_the_unidentified(ledger, firm, tmp_path):
    """+250.00 from the bank itself, not a fee: what it is nobody knows. Not a draft any
    more: Dt 51 / Kt 76.9 «Невыясненные поступления и списания» 250.00 — the bank's balance
    meets the books; the row says why, and «Bu gün» shows it until it is moved."""
    from modern_gl.application.bank.statements import bank_attention

    cid = firm["cid"]
    done = ledger.bank.import_bank_files(cid, [unknown_file(tmp_path)], firm["places"])
    [row] = done.rows
    assert (row.state, row.lines) == (POSTED, (("76.9", "", 25000),))
    assert row.reason == tr("на невыясненных: {why}", why=tr("что это — выберите счёт"))
    suspense = ledger.account_id(cid, "76.9")
    postings = ledger.conn.execute(
        "SELECT debit_account_id, credit_account_id, amount FROM postings WHERE document_id = ?",
        (row.document_id,),
    ).fetchall()
    assert [tuple(r) for r in postings] == [(firm["acc"]["51"], suspense, 25000)]
    note = ledger.conn.execute(
        "SELECT note FROM bank_operations WHERE document_id = ?", (row.document_id,)
    ).fetchone()["note"]
    assert note == row.reason  # the statement says why it is there
    [waiting] = [a for a in bank_attention(ledger.conn, cid, "2026-08-06") if a.amount]
    assert (waiting.text, waiting.count, waiting.amount) == (
        tr("Невыясненные поступления и списания"),
        1,
        25000,
    )
    op = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE document_id = ?", (row.document_id,)
    ).fetchone()["id"]
    found = ledger.add_account(cid, "98.1", "Возврат от банка", account_class="revenue")
    ledger.bank.change_line_account(cid, [op], suspense, found)  # it is found out
    assert not [a for a in bank_attention(ledger.conn, cid, "2026-08-06") if a.amount]


def test_an_older_company_gets_the_account_on_first_need(ledger, firm, tmp_path):
    """A company made before the templates had 76.9: the import adds it under 76 and
    keeps it in the settings; «Создать черновики» leaves the line a draft as before."""
    from modern_gl.domain.accounts import UNIDENTIFIED

    cid = firm["cid"]
    ledger.set_account_role(cid, UNIDENTIFIED, None)
    ledger.delete_account(cid, "76.9")
    drafts = ledger.bank.import_bank_files(
        cid, [unknown_file(tmp_path)], firm["places"], post=False
    )
    assert drafts.rows[0].state == DRAFT
    assert (
        ledger.conn.execute(
            "SELECT 1 FROM accounts WHERE company_id = ? AND code = '76.9'", (cid,)
        ).fetchone()
        is None
    )
    ledger.bank.delete_bank_operations(
        cid,
        [
            r["id"]
            for r in ledger.conn.execute(
                "SELECT id FROM bank_operations WHERE company_id = ?", (cid,)
            )
        ],
    )
    done = ledger.bank.import_bank_files(cid, [unknown_file(tmp_path)], firm["places"])
    assert done.rows[0].state == POSTED
    made = ledger.account_id(cid, "76.9")
    assert ledger.account_role(cid, UNIDENTIFIED) == made
    row = ledger.conn.execute("SELECT parent_id, two_sided FROM accounts WHERE id = ?", (made,))
    assert tuple(row.fetchone()) == (ledger.account_id(cid, "76"), 1)


def test_fees_loaded_before_the_settings_move_to_their_account(ledger, firm, files):
    """August's fee 1.00 went to 91.2; the settings then say 26. The fees on another
    account are found (one) and moved: Dt 26 / Kt 51 1.00, still posted. In a closed
    period a fee stays where it is: it is not offered."""
    from modern_gl.application.bank.fee_moves import fees_elsewhere

    cid, acc = firm["cid"], firm["acc"]
    ledger.bank.import_bank_files(cid, files[:1], firm["places"])
    ledger.set_account_role(cid, BANK_FEE, acc["26"])
    fee = by_reference(ledger, cid)["1002"]
    assert fees_elsewhere(ledger.conn, cid, acc["26"]) == {acc["91.2"]: [fee]}
    ledger.set_closed_through(cid, "2026-08-31")
    assert fees_elsewhere(ledger.conn, cid, acc["26"]) == {}
    ledger.set_closed_through(cid, None)
    assert ledger.bank.move_fees_to(cid, acc["26"]) == 1
    moved, fee_lines = lines(ledger, cid, fee)
    assert (moved.status, fee_lines) == ("posted", [("26", 100, "")])
    assert fees_elsewhere(ledger.conn, cid, acc["26"]) == {}


def test_the_settings_offer_to_move_the_old_fees(qtbot, firm, session, files, monkeypatch):
    """«Сохранить» in «Настройки банка» with 26 for fees: the August fee on 91.2 is
    offered and, «Yes», moved to 26."""
    from PySide6.QtWidgets import QMessageBox

    from modern_gl.desktop.bank_page.settings import BankSettingsDialog

    s, _messages = session
    s.ledger.bank.import_bank_files(s.company_id, files[:1], firm["places"])
    asked: list[str] = []

    def yes(_parent, _title, text, *_):
        asked.append(text)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "question", staticmethod(yes))
    dialog = BankSettingsDialog(s)
    qtbot.addWidget(dialog)
    dialog.fee.setCurrentIndex(dialog.fee.findData(firm["acc"]["26"]))
    dialog._save()
    assert len(asked) == 1 and "(91.2)" in asked[0]
    assert dialog.moved == 1
    fee = by_reference(s.ledger, s.company_id)["1002"]
    assert lines(s.ledger, s.company_id, fee)[1] == [("26", 100, "")]


SECOND_IBAN = "AZ99AIIB40040000000000000099"


def transfer_files(tmp_path):
    """100.00 ₼ from the company's second manat account to the first, 06.08: a line in
    each account's file, the bank's reference 3100 in both."""
    into = (
        "2026-08-06",
        "3100 / 900",
        f"{SECOND_IBAN} / {OWN_NAME} / {OWN_TIN}",
        "100",
        "100",
        "Hesabin mohkemlendirilmesi",
    )
    out = (
        "2026-08-06",
        "3100 / 900",
        f"{AZN_IBAN} / {OWN_NAME} / {OWN_TIN}",
        "-100",
        "-100",
        into[5],
    )
    first = kapital_file(tmp_path / "first.xlsx", AZN_IBAN, "AZN", "5000", [into])
    second = kapital_file(tmp_path / "second.xlsx", SECOND_IBAN, "AZN", "1000", [out])
    return read_bank_file(first), read_bank_file(second)


def test_a_transfer_loaded_from_one_account_is_finished_by_the_other(ledger, firm, tmp_path):
    """The first account's file is loaded while the second account is not in the books:
    its line (+100.00) waits — «свой счёт не найден». The second account added, its file
    loaded alone: its line (−100.00, the same reference) is not «уже есть» — the draft
    gets the account and is posted, Dt 51 first / Kt 51 second 100.00: one operation,
    both accounts' lines in the books."""
    cid = firm["cid"]
    first, second = transfer_files(tmp_path)
    one = ledger.bank.import_bank_files(cid, [first], {AZN_IBAN: firm["places"][AZN_IBAN]})
    assert [(r.op.kind, r.state) for r in one.rows] == [(TRANSFER, DRAFT)]
    ledger.bank.add_bank_account(
        cid, "Kapital AZN 2", firm["acc"]["51"], "current", iban=SECOND_IBAN
    )
    place = iban_places(ledger.conn, cid)[SECOND_IBAN]

    done = ledger.bank.import_bank_files(cid, [second], {SECOND_IBAN: place})
    assert [(r.op.kind, r.state, r.reason) for r in done.rows] == [(TRANSFER, POSTED, "")]
    op = load_bank_operation(ledger.conn, cid, by_reference(ledger, cid)["3100"])
    assert (op.status, op.direction, op.total) == ("posted", "in", 10000)
    assert (op.lines[0].account_id, op.lines[0].subconto[0]) == (place.account_id, place.value_id)
    assert place_balance(ledger.conn, cid, place, "2026-08-06") == -10000  # 1 000.00 not entered
    assert place_balance(ledger.conn, cid, firm["places"][AZN_IBAN], "2026-08-06") == 510000
    every_line_is_said(ledger, cid, [second], done)
    again = ledger.bank.import_bank_files(cid, [first, second], iban_places(ledger.conn, cid))
    assert {r.state for r in again.rows} == {KNOWN}


def test_a_transfer_posted_by_hand_onto_57_gets_its_other_line(ledger, firm, tmp_path):
    """The first account's line posted by hand, Dt 51 / Kt 57 100.00. The second account's
    file: its line becomes a draft onto the same 57 that names the operation; posted, it is
    Dt 57 / Kt 51 second 100.00 — 57 is at zero."""
    cid = firm["cid"]
    first, second = transfer_files(tmp_path)
    ledger.bank.import_bank_files(cid, [first], {AZN_IBAN: firm["places"][AZN_IBAN]})
    typed = load_bank_operation(ledger.conn, cid, by_reference(ledger, cid)["3100"])
    transit = ledger.account_id(cid, "57")
    line = replace(typed.lines[0], account_id=transit)
    ledger.bank.save_bank_operation(cid, replace(typed, lines=(line,)), typed.id, post=True)
    ledger.bank.add_bank_account(
        cid, "Kapital AZN 2", firm["acc"]["51"], "current", iban=SECOND_IBAN
    )
    place = iban_places(ledger.conn, cid)[SECOND_IBAN]

    done = ledger.bank.import_bank_files(cid, [second], {SECOND_IBAN: place})
    [row] = done.rows
    assert (row.state, row.lines) == (DRAFT, (("57", "", 10000),))
    assert (
        row.reason
        == f"другая сторона перевода — операция №{typed.number}: проверьте счёт и проведите"
    )
    [other] = [
        r["id"]
        for r in ledger.conn.execute(
            "SELECT id FROM bank_operations WHERE reference = '3100' AND id <> ?", (typed.id,)
        )
    ]
    draft = load_bank_operation(ledger.conn, cid, other)
    ledger.bank.save_bank_operation(cid, draft, other, post=True)
    balance = ledger.conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN debit_account_id = ? THEN amount ELSE -amount END), 0) "
        "FROM postings WHERE debit_account_id = ? OR credit_account_id = ?",
        (transit, transit, transit),
    ).fetchone()[0]
    assert balance == 0
    every_line_is_said(ledger, cid, [second], done)
