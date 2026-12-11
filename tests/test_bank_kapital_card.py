"""Kapital Bank's card statement («Kartdan çıxarış / Card statement», D146): the form
read, its account known by the card's last digits, its lines loaded into the bank.

The form has no IBAN, no VÖEN, no number of a line and no opening balance: the head names
the card («4169 **** **** 1234») and the balance when the statement was taken; the table
is «Tarix», «Məxaric», «Mədaxil», «Balans», «Təsvir» and ends with «Toplam».

The first quarter of 2026, hand-calculated. The balance before the first line is
61.78 + 3.00 = 64.78:
  14.01    −3.00  «SMS SERVICE FEE 851|Fee/SMS_sign-on Fee …»     61.78  the bank's fee
  20.01  +200.00  «Card top-up»                                  261.78  nobody named
  21.01   −40.12  «ANTHROPIC CLAUDE SUB»                         221.66  nobody named
  16.02    −3.00  «SMS SERVICE FEE 851|Fee/SMS_sign-on Fee …»    218.66  the bank's fee
Out 46.12, in 200.00: 64.78 − 46.12 + 200.00 = 218.66."""

from __future__ import annotations

import pytest

from modern_gl.application.bank import CUSTOMER, FEE, SUPPLIER
from modern_gl.application.bank.accounts import bank_accounts
from modern_gl.application.bank.file_accounts import file_account_offers
from modern_gl.application.bank.file_import import file_operations, iban_places
from modern_gl.application.bank.file_places import file_places
from modern_gl.application.bank.files import BankFileError, bank_names, read_bank_file
from modern_gl.application.bank.imported import KNOWN
from modern_gl.application.bank.places import bank_places
from modern_gl.application.workspace.chart_csv import apply_chart_template
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_card_file, kapital_file
from tests.helpers.pasha_september import operations

SMS = "SMS SERVICE FEE 851|Fee/SMS_sign-on Fee 13-01-2026 21:09:55 "
LINES = [
    ("14-01-2026", "-3", SMS),
    ("20-01-2026", "200", "Card top-up"),
    ("21-01-2026", "-40.12", "ANTHROPIC CLAUDE SUB"),
    ("16-02-2026", "-3", SMS.replace("13-01", "13-02")),
]
KEY = "*1234"  # how the file names its account: the card's last digits
CARD_IBAN = "AZ33AIIB38090000000000001234"


@pytest.fixture
def card(tmp_path):
    return read_bank_file(kapital_card_file(tmp_path / "card.xlsx", "64.78", LINES))


@pytest.fixture
def firm(ledger):
    cid = ledger.create_company("ООО С картой")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    return cid


def place(ledger, cid, name):
    return next(p for p in bank_places(ledger.conn, cid) if p.name == name)


def details(ledger, cid, name) -> tuple[str, str, str]:
    found = next(a for a in bank_accounts(ledger.conn, cid, "2026-03-31") if a.place.name == name)
    return found.kind, found.card_digits, found.iban


def choices(ledger, cid, file) -> list[str]:
    [found] = file_places(ledger, cid, [file])
    return sorted(p.name for p in found.choices)


# ---- the form -------------------------------------------------------------------------


def test_the_card_statement_is_read_as_the_bank_shows_it(card):
    assert (card.bank, card.bank_tin, card.iban, card.currency, card.owner_tin, card.card) == (
        "Kapital Bank",
        "9900003611",
        KEY,
        "AZN",
        "",  # the form names the client, not its VÖEN
        True,
    )
    assert (card.date_from, card.date_to) == ("2026-01-01", "2026-03-31")
    assert (card.opening, card.closing) == (6478, 21866)
    assert [(x.day, x.amount, x.balance, x.fee) for x in card.lines] == [
        ("2026-01-14", -300, 6178, True),
        ("2026-01-20", 20000, 26178, False),
        ("2026-01-21", -4012, 22166, False),
        ("2026-02-16", -300, 21866, True),
    ]
    assert all((x.iban, x.name, x.tin) == ("", "", "") for x in card.lines)
    assert card.lines[0].memo == SMS.strip()


def test_a_line_has_a_number_of_what_never_changes(card):
    """The form numbers no line: the card, the day, the amount and the balance after it."""
    assert [x.reference for x in card.lines] == [
        "K1234/20260114/-300/6178",
        "K1234/20260120/20000/26178",
        "K1234/20260121/-4012/22166",
        "K1234/20260216/-300/21866",
    ]


def test_lines_alike_in_everything_are_counted(tmp_path):
    """−3.00, +3.00 and −3.00 again in a day: the first and the third leave the same balance."""
    lines = [
        ("14-01-2026", "-3", "Fee"),
        ("14-01-2026", "3", "Refund"),
        ("14-01-2026", "-3", "Fee"),
    ]
    file = read_bank_file(kapital_card_file(tmp_path / "c.xlsx", "10", lines))
    assert [x.reference for x in file.lines] == [
        "K1234/20260114/-300/700",
        "K1234/20260114/300/1000",
        "K1234/20260114/-300/700/2",
    ]


def test_a_statement_without_lines_has_the_balance_of_its_head(tmp_path):
    """Taken on the period's last day: the balance in the head is the period's, both ends."""
    path = kapital_card_file(tmp_path / "empty.xlsx", "31.78", [])
    file = read_bank_file(path)
    assert (file.opening, file.closing, file.lines) == (3178, 3178, ())


def test_a_statement_without_lines_of_a_past_period_says_no_balance(tmp_path):
    """Taken later: the head's balance is of the day it was taken, not of the period."""
    path = kapital_card_file(tmp_path / "old.xlsx", "31.78", [], taken="11-12-2026 13:16:10")
    with pytest.raises(BankFileError, match="нет строк"):
        read_bank_file(path)


def test_a_file_whose_balances_do_not_agree_is_not_loaded(tmp_path):
    from openpyxl import load_workbook

    from tests.helpers.excel import active_sheet

    path = kapital_card_file(tmp_path / "bad.xlsx", "64.78", LINES)
    book = load_workbook(path)
    active_sheet(book)["D13"] = "262"  # after the second line: 261.78
    book.save(path)
    with pytest.raises(BankFileError, match=r"строка 2: остаток 262\.00.*по строкам 261\.78"):
        read_bank_file(path)


def test_a_card_number_not_understood_is_an_error(tmp_path):
    path = kapital_card_file(tmp_path / "x.xlsx", "64.78", LINES, card="4169 **** **** ****")
    with pytest.raises(BankFileError, match="номер карты"):
        read_bank_file(path)


def test_the_account_statement_of_the_bank_is_still_its_own_form(tmp_path):
    file = read_bank_file(kapital_file(tmp_path / "k.xlsx", AZN_IBAN, "AZN", "100", []))
    assert (file.iban, file.card) == (AZN_IBAN, False)
    assert bank_names().count("Kapital Bank") == 1  # two forms, one bank


# ---- whose account --------------------------------------------------------------------


def test_the_card_is_found_by_its_last_digits(ledger, firm, card):
    """The account has the card's digits and an IBAN of its own: the file finds it itself,
    the IBAN stays."""
    ledger.bank.add_bank_account(
        firm, "Biznes kart", "55", "card", card_digits="1234", iban=CARD_IBAN
    )
    ledger.bank.add_bank_account(firm, "Kapital AZN", "51", "current", iban=AZN_IBAN)
    mine = place(ledger, firm, "Biznes kart")
    assert iban_places(ledger.conn, firm)[KEY] == mine
    [found] = file_places(ledger, firm, [card])
    assert (found.chosen, [p.name for p in found.choices]) == (mine, ["Biznes kart"])
    assert file_account_offers(ledger, firm, [card]) == {}
    ledger.bank.import_bank_files(firm, [card], {KEY: mine})
    assert details(ledger, firm, "Biznes kart") == ("card", "1234", CARD_IBAN)


def test_another_card_and_an_account_with_an_iban_do_not_take_it(ledger, firm, card):
    ledger.bank.add_bank_account(firm, "Başqa kart", "55", "card", card_digits="9999")
    ledger.bank.add_bank_account(firm, "Kapital AZN", "51", "current", iban=AZN_IBAN)
    ledger.bank.add_bank_account(firm, "Paşa bank kart", "55", "card")
    ledger.bank.add_bank_account(firm, "Kart", "55", "card")
    assert choices(ledger, firm, card) == ["Kart"]
    with pytest.raises(BankFileError, match=r"карта \*9999"):
        ledger.bank.import_bank_files(firm, [card], {KEY: place(ledger, firm, "Başqa kart")})
    with pytest.raises(BankFileError, match="не карта"):
        ledger.bank.import_bank_files(firm, [card], {KEY: place(ledger, firm, "Kapital AZN")})
    with pytest.raises(BankFileError, match="другого банка"):
        ledger.bank.import_bank_files(firm, [card], {KEY: place(ledger, firm, "Paşa bank kart")})
    assert operations(ledger, firm, FEE) == []


def test_the_card_another_account_has_goes_only_there(ledger, firm, card):
    ledger.bank.add_bank_account(firm, "Biznes kart", "55", "card", card_digits="1234")
    ledger.bank.add_bank_account(firm, "Kart", "55", "card")
    assert choices(ledger, firm, card) == ["Biznes kart"]
    with pytest.raises(BankFileError, match="у другого счёта"):
        ledger.bank.import_bank_files(firm, [card], {KEY: place(ledger, firm, "Kart")})


def test_the_account_chosen_keeps_the_cards_digits(ledger, firm, card):
    """An account nobody told the card of: chosen once, it is a card with the digits — the
    next statement finds it itself; no IBAN is made up."""
    ledger.bank.add_bank_account(firm, "Kart", "55", "current")
    mine = place(ledger, firm, "Kart")
    [found] = file_places(ledger, firm, [card])
    assert (found.chosen, found.choices) == (None, [mine])
    ledger.bank.import_bank_files(firm, [card], {KEY: mine})
    assert details(ledger, firm, "Kart") == ("card", "1234", "")
    [found] = file_places(ledger, firm, [card])
    assert found.chosen == mine


def test_a_newcomer_is_offered_a_card_of_the_digits(ledger, firm, card):
    """No bank account entered: the file brings a card (55) with the digits, no IBAN."""
    [offer] = file_account_offers(ledger, firm, [card]).values()
    assert (offer.name, offer.kind, offer.iban, offer.card_digits) == (
        "Kapital Bank карта",
        "card",
        "",
        "1234",
    )
    done = ledger.bank.import_bank_files(firm, [card], {KEY: offer})
    assert (done.made, list(done.accounts)) == (1, [KEY])
    assert details(ledger, firm, "Kapital Bank карта") == ("card", "1234", "")
    assert file_account_offers(ledger, firm, [card]) == {}


# ---- the lines ------------------------------------------------------------------------


def test_what_each_line_is_and_the_fees_are_posted(ledger, firm, card):
    """The two SMS fees of 3.00 are the bank's — posted; the top-up and the purchase name
    nobody — drafts. Loaded again, nothing is new."""
    ledger.bank.add_bank_account(firm, "Biznes kart", "55", "card", card_digits="1234")
    places = {KEY: place(ledger, firm, "Biznes kart")}
    ops = file_operations([card], places, OWN_TIN)
    assert [(op.kind, op.direction, op.amount) for op in ops] == [
        (FEE, "out", 300),
        (CUSTOMER, "in", 20000),
        (SUPPLIER, "out", 4012),
        (FEE, "out", 300),
    ]
    ledger.bank.import_bank_files(firm, [card], places)
    assert operations(ledger, firm, FEE) == [
        ("K1234/20260114/-300/6178", "posted", 300),
        ("K1234/20260216/-300/21866", "posted", 300),
    ]
    assert [status for _, status, _ in operations(ledger, firm, CUSTOMER)] == ["draft"]
    assert [status for _, status, _ in operations(ledger, firm, SUPPLIER)] == ["draft"]
    again = ledger.bank.import_bank_files(firm, [card], places)
    assert {row.state for row in again.rows} == {KNOWN}
