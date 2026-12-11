"""The opening balances from the bank's statements (D247).

The three PAŞA Bank files of September 2026 (`helpers/pasha_september.py`) open with:
the current account 1 000.00 ₼, the dollar account 5 000.00 USD, the card account 10.00 ₼.
The books begin on 01.09.2026: the opening balances are dated 31.08.2026, when 1 USD =
1.7000 ₼ — the dollars are 5 000.00 × 1.7 = 8 500.00 ₼. Debit 51 1 000.00, 52 8 500.00,
55 10.00 — credit 00 9 510.00."""

from __future__ import annotations

import pytest

from modern_gl.application.bank.file_accounts import file_account_offers
from modern_gl.application.bank.file_openings import (
    FileOpening,
    FileOpenings,
    file_openings,
    opening_of,
    statement_openings,
)
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.queries import load_document, opening_document
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.currency import parse_rate
from modern_gl.domain.errors import ValidationError
from tests.helpers.kapital import OWN_TIN
from tests.helpers.pasha import CARD_IBAN, HC_IBAN, USD_IBAN, pasha_card_file, pasha_file
from tests.helpers.pasha_september import CARD_LINES, HC_LINES, USD_LINES


@pytest.fixture
def files(tmp_path):
    hc = pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", HC_LINES)
    usd = pasha_file(tmp_path / "usd.xlsx", USD_IBAN, "USD", "5000", USD_LINES)
    card = pasha_card_file(tmp_path / "card.xlsx", CARD_IBAN, "10", CARD_LINES)
    return [read_bank_file(p) for p in (hc, usd, card)]


@pytest.fixture
def loaded(ledger, files):
    """A new company: the whole bank loaded, its accounts made from the files."""
    cid = ledger.create_company("ООО Новичок")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    for day in ("2026-08-31", "2026-09-02", "2026-09-03", "2026-09-09", "2026-09-28"):
        ledger.set_rate(cid, "USD", day, parse_rate("1.7"))
    offers = file_account_offers(ledger, cid, files)
    done = ledger.bank.import_bank_files(cid, files, offers)
    return cid, done.accounts


def opening(ledger, cid):
    found = opening_document(ledger.conn, cid)
    assert found is not None
    return found


def lines(ledger, cid) -> list[tuple[str, str, int, int | None]]:
    """(debit, credit, manat, currency) of the opening balances, by the account's code."""
    doc = load_document(ledger.conn, cid, opening(ledger, cid).document_id)
    code = {
        r["id"]: r["code"]
        for r in ledger.conn.execute("SELECT id, code FROM accounts WHERE company_id = ?", (cid,))
    }
    return sorted(
        (code[p.debit_account_id], code[p.credit_account_id], p.amount, p.currency_amount)
        for p in doc.postings
    )


def test_the_first_statements_give_the_start_and_each_accounts_balance(ledger, loaded, files):
    cid, places = loaded
    found = file_openings(ledger.conn, cid, files, places)
    assert found is not None and found.start == "2026-09-01"
    assert [(o.place.name, o.amount) for o in found.lines] == [
        ("PAŞA Bank AZN", 100000),
        ("PAŞA Bank USD", 500000),
        ("PAŞA Bank карта", 1000),
    ]


def test_taken_they_are_the_opening_balances_of_the_day_before(ledger, loaded, files):
    """Posted, dated 31.08; the dollars at 1.7000; then nothing is left to take."""
    cid, places = loaded
    found = file_openings(ledger.conn, cid, files, places)
    doc_id = ledger.bank.take_file_openings(cid, found)
    doc = load_document(ledger.conn, cid, doc_id)
    assert (doc.status, doc.doc_date) == ("posted", "2026-08-31")
    assert lines(ledger, cid) == [
        ("51", "00", 100000, None),
        ("52", "00", 850000, 500000),
        ("55", "00", 1000, None),
    ]
    assert place_balance(ledger.conn, cid, places[USD_IBAN], "2026-08-31") == 500000
    assert file_openings(ledger.conn, cid, files, places) is None


def test_an_overdraft_is_on_the_credit(ledger, loaded):
    cid, places = loaded
    start = FileOpenings("2026-09-01", (FileOpening(places[HC_IBAN], -25050),))
    ledger.bank.take_file_openings(cid, start)
    assert lines(ledger, cid) == [("00", "51", 25050, None)]


def test_other_balances_stay_and_the_accounts_line_is_replaced(ledger, loaded, files):
    """A draft with 57 and an old line of the current account: 57 stays, the current
    account gets the bank's 1 000.00; the draft stays a draft."""
    cid, places = loaded
    hc = places[HC_IBAN]
    control = ledger.opening_account(cid)
    fixed = ledger.account_id(cid, "57")
    ledger.save_opening_balances(
        cid,
        "2026-09-01",
        [
            PostingInput(fixed, control, "300"),
            PostingInput(hc.account_id, control, "999", hc.subconto),
        ],
        post=False,
        memo="",
    )
    found = file_openings(ledger.conn, cid, files, places)
    assert found is not None and [o.amount for o in found.lines] == [100000, 500000, 1000]
    ledger.bank.take_file_openings(cid, found)
    assert lines(ledger, cid) == [
        ("51", "00", 100000, None),
        ("52", "00", 850000, 500000),
        ("55", "00", 1000, None),
        ("57", "00", 30000, None),
    ]
    assert opening(ledger, cid).status == "draft"


def test_a_start_of_the_books_earlier_than_the_files_takes_nothing(ledger, loaded, files):
    """The books begin on 01.01.2026: a file of September says nothing of January."""
    cid, places = loaded
    control = ledger.opening_account(cid)
    ledger.save_opening_balances(
        cid,
        "2026-01-01",
        [PostingInput(ledger.account_id(cid, "57"), control, "300")],
        post=True,
        memo="",
    )
    assert file_openings(ledger.conn, cid, files, places) is None


def test_a_currency_without_the_days_rate_is_said(ledger, loaded, files):
    cid, places = loaded
    ledger.delete_rate(cid, "USD", "2026-08-31")
    found = file_openings(ledger.conn, cid, files, places)
    with pytest.raises(ValidationError, match="USD"):
        ledger.bank.take_file_openings(cid, found)
    assert opening_document(ledger.conn, cid) is None  # nothing half written


def test_the_window_offers_the_balances_once_loaded(qtbot, ledger, tmp_path):
    """A new company loads the bank: after «Провести» the window says what the books lack
    and «Взять начальные остатки» fetches the dollar's rate of 31.08 and takes them."""
    from datetime import date

    from modern_gl.application.catalog import Catalog
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog
    from modern_gl.desktop.session import Session

    cid = ledger.create_company("ООО Новичок")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    for day in ("2026-09-02", "2026-09-03", "2026-09-09", "2026-09-28"):
        ledger.set_rate(cid, "USD", day, parse_rate("1.7"))
    s = Session(ledger.conn, ledger, cid, "ООО Новичок", Catalog(ledger.conn, cid))
    s.working_date = date(2026, 9, 30)
    asked: list[date] = []
    s.fetch_rates = lambda day: asked.append(day) or {"USD": (1_700_000, 1)}
    paths = [
        pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", HC_LINES),
        pasha_file(tmp_path / "usd.xlsx", USD_IBAN, "USD", "5000", USD_LINES),
        pasha_card_file(tmp_path / "card.xlsx", CARD_IBAN, "10", CARD_LINES),
    ]
    dialog = BankFileDialog(s, paths)
    qtbot.addWidget(dialog)
    button = dialog.openings.button
    assert button.isHidden()  # nothing loaded yet
    dialog.post_button.click()
    assert not button.isHidden() and "1 000.00" in dialog.openings_note.text()
    button.click()
    qtbot.waitUntil(button.isHidden)  # cbar.az is asked off the window's thread
    assert asked == [date(2026, 8, 31)]
    assert button.isHidden() and opening(ledger, cid).status == "posted"
    assert ("52", "00", 850000, 500000) in lines(ledger, cid)


def test_the_first_statement_offers_its_opening_when_the_files_did_not(ledger, loaded, files):
    """2026-12-10: the files loaded, their balances not taken — each account's statements
    say «fərq». The first statement offers what the bank had at its start: the bank's
    balance at its end less what moved in it, posted and drafts — the files' own openings
    (1 000.00 manat, 5 000.00 dollars, 10.00 on the card), at the first day money moved
    (02.09; the card — 03.09). One taken (at 02.09): the card's start is the books' start
    too, nothing moved on it in between; the account taken — nothing more."""
    cid, places = loaded
    found = {
        iban: statement_openings(ledger.conn, cid, places[iban])
        for iban in (HC_IBAN, USD_IBAN, CARD_IBAN)
    }
    assert {i: (f.start, f.lines[0].amount) for i, f in found.items() if f} == {
        HC_IBAN: ("2026-09-02", 100000),
        USD_IBAN: ("2026-09-02", 500000),
        CARD_IBAN: ("2026-09-03", 1000),
    }
    ledger.bank.take_file_openings(cid, found[HC_IBAN])
    assert statement_openings(ledger.conn, cid, places[HC_IBAN]) is None
    assert lines(ledger, cid) == [("51", "00", 100000, None)]
    card = statement_openings(ledger.conn, cid, places[CARD_IBAN])
    assert card is not None and (card.start, card.lines[0].amount) == ("2026-09-02", 1000)


def test_an_accounts_opening_is_taken_back_alone(ledger, loaded, files):
    """D290: the three openings taken (51 1 000.00, 52 5 000.00 USD, 55 10.00); the current
    account's taken back — the two others stay, posted; the others too — the document goes
    with its last line; a second time there is nothing to take back."""
    cid, places = loaded
    found = file_openings(ledger.conn, cid, files, places)
    assert found is not None
    ledger.bank.take_file_openings(cid, found)
    assert opening_of(ledger.conn, cid, places[USD_IBAN]) == 500000
    ledger.bank.remove_opening(cid, places[HC_IBAN])
    assert sorted(lines(ledger, cid)) == [
        ("52", "00", 850000, 500000),
        ("55", "00", 1000, None),
    ]
    assert opening(ledger, cid).status == "posted"
    assert opening_of(ledger.conn, cid, places[HC_IBAN]) == 0
    ledger.bank.remove_opening(cid, places[USD_IBAN])
    ledger.bank.remove_opening(cid, places[CARD_IBAN])
    assert opening_document(ledger.conn, cid) is None
    with pytest.raises(ValidationError, match="остатка на этом счёте нет"):
        ledger.bank.remove_opening(cid, places[CARD_IBAN])
