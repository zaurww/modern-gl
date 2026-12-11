"""The company's own accounts a statement file brings (D245).

A new user loads the whole bank at once, before any bank account is entered: every file
says in its head whose account it is — the IBAN, the currency, the card account. The
window offers each file a new account of its own; loaded, the accounts are made with
their IBANs, and the money between them is known for what it is.

The numbers are those of `test_bank_pasha.py` (September 2026, 1 USD = 1.7000 ₼): the
current account gets 1 697.50 for 1 000.00 USD, the card account 84.88 for 50.00 USD and
200.00 from the current account — one transfer and two conversions."""

from __future__ import annotations

import pytest

from modern_gl.application.bank import CUSTOMER, OTHER, TRANSFER
from modern_gl.application.bank.file_accounts import NewFileAccount, file_account_offers
from modern_gl.application.bank.file_import import file_operations, iban_places
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.iban_rules import Answered, iban_rules
from modern_gl.application.bank.imported import DRAFT, POSTED
from modern_gl.application.bank.waiting import (
    ACCOUNT,
    OWN,
    READY,
    accounts_waited_for,
    draft_causes,
)
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.currency import parse_rate
from tests.helpers.kapital import OWN_TIN
from tests.helpers.pasha import (
    CARD_IBAN,
    HC_IBAN,
    USD_IBAN,
    pasha_card_file,
    pasha_file,
)
from tests.helpers.pasha import OWN as OWN_NAME
from tests.helpers.pasha_september import (
    BOTH,
    CARD_LINES,
    HC_LINES,
    TO_HC,
    TRANSFER_REF,
    USD_LINES,
    conversions,
    operations,
)


@pytest.fixture
def files(tmp_path):
    hc = pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", HC_LINES)
    usd = pasha_file(tmp_path / "usd.xlsx", USD_IBAN, "USD", "5000", USD_LINES)
    card = pasha_card_file(tmp_path / "card.xlsx", CARD_IBAN, "10", CARD_LINES)
    return [read_bank_file(p) for p in (hc, usd, card)]


@pytest.fixture
def newcomer(ledger):
    """A company as a new user has it: the chart, the VÖEN, the rates — no bank account."""
    cid = ledger.create_company("ООО Новичок")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    for day in ("2026-09-02", "2026-09-03", "2026-09-09", "2026-09-28"):
        ledger.set_rate(cid, "USD", day, parse_rate("1.7"))
    return cid


def codes(ledger, cid, account_id) -> str:
    return ledger.conn.execute("SELECT code FROM accounts WHERE id = ?", (account_id,)).fetchone()[
        0
    ]


def test_each_file_of_an_unknown_account_is_offered_an_account_of_its_own(ledger, newcomer, files):
    """The name — the bank and the currency; the card account's file — a card (55); the
    account in dollars on 52 with its currency."""
    offers = file_account_offers(ledger, newcomer, files)
    assert [
        (o.iban, o.name, o.kind, codes(ledger, newcomer, o.account_id), o.currency)
        for o in offers.values()
    ] == [
        (HC_IBAN, "PAŞA Bank AZN", "current", "51", ""),
        (USD_IBAN, "PAŞA Bank USD", "currency", "52", "USD"),
        (CARD_IBAN, "PAŞA Bank карта", "card", "55", ""),  # the documents in Russian
    ]


def test_the_whole_bank_at_once_makes_its_accounts_and_finds_the_money_between_them(
    ledger, newcomer, files
):
    """Nothing entered before: the three accounts made with their IBANs, the transfer
    and both conversions posted as when the accounts were there."""
    offers = file_account_offers(ledger, newcomer, files)
    preview = ledger.bank.preview_bank_files(newcomer, files, offers)
    assert iban_places(ledger.conn, newcomer) == {}  # the preview made nothing
    done = ledger.bank.import_bank_files(newcomer, files, offers)
    assert sorted(iban_places(ledger.conn, newcomer)) == sorted([HC_IBAN, USD_IBAN, CARD_IBAN])
    assert sorted(done.accounts) == sorted([HC_IBAN, USD_IBAN, CARD_IBAN])
    assert [r.state for r in preview.rows] == [r.state for r in done.rows]
    assert operations(ledger, newcomer, TRANSFER)[-1] == (TRANSFER_REF, "posted", 20000)
    assert conversions(ledger, newcomer) == BOTH


def test_an_account_known_by_its_iban_is_not_offered(ledger, newcomer, files):
    bank = ledger.account_id(newcomer, "51")
    ledger.bank.add_bank_account(newcomer, "Мой PAŞA", bank, "current", iban=HC_IBAN)
    assert list(file_account_offers(ledger, newcomer, files)) == [USD_IBAN, CARD_IBAN]


def test_a_name_taken_gets_the_end_of_the_iban(ledger, newcomer, files):
    bank = ledger.account_id(newcomer, "51")
    ledger.bank.add_bank_account(newcomer, "PAŞA Bank AZN", bank, "current")
    offer = file_account_offers(ledger, newcomer, files)[HC_IBAN]
    assert offer.name == "PAŞA Bank AZN 0001"


def test_a_currency_the_company_lacks_is_added_with_the_account(ledger, newcomer):
    """EUR is not among the company's currencies: the account brings it."""
    foreign = ledger.account_id(newcomer, "52")
    euro = NewFileAccount(
        "AZ11PAHA40190EURHC0190000001", "PAŞA Bank EUR", "currency", foreign, "EUR"
    )
    made = ledger.bank.add_file_account(newcomer, euro)
    assert made.currency == "EUR" and made.account_code == "52"


def test_an_exchange_to_an_own_account_not_known_waits_as_a_transfer(ledger, newcomer, files):
    """The current account alone, the dollar account not entered: «Currency exchange»
    from an IBAN nobody knows is the company's own money — a transfer waiting for its
    account, not a customer's payment. The dollar account's file then makes it the
    conversion."""
    hc, usd, _ = files
    bank = ledger.account_id(newcomer, "51")
    ledger.bank.add_bank_account(newcomer, "PAŞA AZN", bank, "current", iban=HC_IBAN)
    places = iban_places(ledger.conn, newcomer)
    [exchange] = [op for op in file_operations([hc], places, OWN_TIN) if op.reference == TO_HC]
    assert exchange.kind == TRANSFER and exchange.kind != CUSTOMER
    done = ledger.bank.import_bank_files(newcomer, [hc], places)
    [row] = [r for r in done.rows if r.op.reference == TO_HC]
    assert row.state == DRAFT
    assert USD_IBAN in row.reason
    # D302: said over the list as its own cause, with the account it waits for
    place = places[HC_IBAN]
    september = ("2026-09-01", "2026-09-30")
    causes = draft_causes(ledger.conn, newcomer, place, *september)
    # two lines of the file go to own accounts not entered: the dollar one and the card
    assert list(causes.values()).count(OWN) == 2
    assert accounts_waited_for(ledger.conn, newcomer, place, *september) == sorted(
        [(USD_IBAN, 1), (CARD_IBAN, 1)]
    )

    offers = {**places, **file_account_offers(ledger, newcomer, [usd])}
    later = ledger.bank.import_bank_files(newcomer, [usd], offers)
    assert {r.op.reference: r.state for r in later.rows}[TO_HC] == POSTED
    assert ("posted", 100000, 169750) in conversions(ledger, newcomer)
    # the dollar account's line is answered; the card's still waits for its statement
    assert list(draft_causes(ledger.conn, newcomer, place, *september).values()).count(OWN) == 1
    assert accounts_waited_for(ledger.conn, newcomer, place, *september) == [(CARD_IBAN, 1)]


def test_the_window_offers_the_new_accounts_and_makes_them(qtbot, ledger, newcomer, tmp_path):
    """No account to choose from: each file has «+ новый счёт: …» chosen; the preview
    makes nothing; «Провести» makes the three accounts, the balances agree with the bank."""
    from datetime import date

    from modern_gl.application.catalog import Catalog
    from modern_gl.desktop.bank_page.file_dialog import BankFileDialog
    from modern_gl.desktop.session import Session
    from modern_gl.i18n import tr

    s = Session(ledger.conn, ledger, newcomer, "ООО Новичок", Catalog(ledger.conn, newcomer))
    s.working_date = date(2026, 9, 30)
    paths = [
        pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", HC_LINES),
        pasha_file(tmp_path / "usd.xlsx", USD_IBAN, "USD", "5000", USD_LINES),
        pasha_card_file(tmp_path / "card.xlsx", CARD_IBAN, "10", CARD_LINES),
    ]
    dialog = BankFileDialog(s, paths)
    qtbot.addWidget(dialog)
    chosen = [box.currentData() for box in dialog.accounts.values()]
    assert [c.name for c in chosen] == ["PAŞA Bank AZN", "PAŞA Bank USD", "PAŞA Bank карта"]
    assert tr("новых счетов: {n}", n=3) in dialog.status.text()
    assert iban_places(ledger.conn, newcomer) == {}
    dialog.post_button.click()
    assert dialog.imported is not None and dialog.imported.made == 3
    assert sorted(iban_places(ledger.conn, newcomer)) == sorted([HC_IBAN, USD_IBAN, CARD_IBAN])
    assert conversions(ledger, newcomer) == BOTH
    assert "PAŞA Bank USD" in dialog.balances.text()


def test_the_portals_vat_deposit_list_is_told_where_it_goes(tmp_path):
    """The portal's list of the ƏDV deposit account is not a bank's statement: said where
    it is loaded, not «the form is not known»."""
    from openpyxl import Workbook

    from modern_gl.application.bank.files import BankFileError
    from modern_gl.i18n import tr

    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in (
        ['"NÜMUNƏ" MMC - 1400000001'],
        ["Dövr:", "01.04.2026 - 30.04.2026"],
        [],
        ["ƏDV SUB-UÇOT HESABINDAN köçürmələrin siyahısı"],
        ["Sıra nömrəsi", "VÖEN / FİN", "Mədaxil", "Məxaric"],
    ):
        sheet.append(row or [None])
    book.save(tmp_path / "statement.xlsx")
    with pytest.raises(BankFileError) as e:
        read_bank_file(tmp_path / "statement.xlsx")
    assert str(e.value) == tr(
        "{file}: это выписка депозитного счёта ƏDV с портала — она загружается на "
        "счёте ƏDV: «⋯ → Загрузить с портала…»",
        file="statement.xlsx",
    )


def test_a_line_the_bank_calls_own_and_is_not_is_given_its_kind(ledger, newcomer, files):
    """D302. The bank names a loan account the company's own as it does a current one. The
    account is not the company's to load: the marked line is given a kind — no transfer
    any more, it waits for its account like any other line (200.00 to the «card»)."""
    hc, _, _ = files
    bank = ledger.account_id(newcomer, "51")
    ledger.bank.add_bank_account(newcomer, "PAŞA AZN", bank, "current", iban=HC_IBAN)
    places = iban_places(ledger.conn, newcomer)
    ledger.bank.import_bank_files(newcomer, [hc], places)
    place, september = places[HC_IBAN], ("2026-09-01", "2026-09-30")
    [(op_id, document)] = [
        (r["id"], r["document_id"])
        for r in ledger.conn.execute(
            "SELECT id, document_id FROM bank_operations WHERE reference = ?", (TRANSFER_REF,)
        )
    ]
    assert draft_causes(ledger.conn, newcomer, place, *september)[document] == OWN
    assert ledger.bank.change_kind(newcomer, [op_id], OTHER) == 1
    assert draft_causes(ledger.conn, newcomer, place, *september)[document] == ACCOUNT
    assert accounts_waited_for(ledger.conn, newcomer, place, *september) == [(USD_IBAN, 1)]
    loans = ledger.account_id(newcomer, "66")
    assert ledger.bank.set_line_account(newcomer, [op_id], loans) == 1
    assert draft_causes(ledger.conn, newcomer, place, *september)[document] == READY


def test_an_iban_that_is_no_bank_account_is_answered_once(ledger, newcomer, files, tmp_path):
    """D303. The current account's file alone: 200.00 of 03.09 goes to an IBAN the bank
    calls the company's own — say it is a loan account, not a card. The company answers
    once: «that IBAN is 66». The waiting line goes to 66 and is posted — 200.00 on the
    debit of 66; the next file's 150.00 of 05.10 to the same IBAN is posted there at once:
    350.00 in all. No transfer waits for that account any more."""
    hc, _, _ = files
    cid = newcomer
    bank = ledger.account_id(cid, "51")
    ledger.bank.add_bank_account(cid, "PAŞA AZN", bank, "current", iban=HC_IBAN)
    places = iban_places(ledger.conn, cid)
    ledger.bank.import_bank_files(cid, [hc], places)
    place, loans = places[HC_IBAN], ledger.account_id(cid, "66")
    year = ("2026-01-01", "2026-12-31")
    assert (CARD_IBAN, 1) in accounts_waited_for(ledger.conn, cid, place, *year)
    assert [(r.iban, r.account_id, r.waiting) for r in iban_rules(ledger.conn, cid)] == sorted(
        [(CARD_IBAN, None, 1), (USD_IBAN, None, 1)]
    )

    # 66 keeps the counterparty — the bank that lent: the line got its account and says
    # what it lacks; a person names the bank once, the next lines take it as last time
    assert ledger.bank.answer_iban(cid, CARD_IBAN, loans) == Answered(changed=1, posted=0)
    [(op_id, note)] = [
        tuple(r)
        for r in ledger.conn.execute(
            "SELECT id, note FROM bank_operations WHERE reference = ?", (TRANSFER_REF,)
        )
    ]
    assert "Контрагенты" in note
    kind = ledger.subconto_kind_id(cid, "counterparty")
    lender = ledger.add_subconto_value(cid, kind, "PAŞA Bank")
    ledger.bank.change_counterparty(cid, [op_id], lender)
    assert ledger.bank.post_bank_operations(cid, [op_id]).posted == [op_id]
    assert (TRANSFER_REF, "posted", 20000) in operations(ledger, cid, OTHER)
    assert accounts_waited_for(ledger.conn, cid, place, *year) == [(USD_IBAN, 1)]
    assert turnover(ledger, cid, loans) == 20000
    october = [
        (
            "2026-10-05",
            f"/{CARD_IBAN}\r{OWN_NAME}",
            "Internal payment  KREDIT ODENISI",
            "002INT10099",
            OWN_TIN,
            "-150",
        )
    ]
    later = read_bank_file(
        pasha_file(
            tmp_path / "october.xlsx", HC_IBAN, "AZN", "0", october, ("2026-10-01", "2026-10-31")
        )
    )
    done = ledger.bank.import_bank_files(cid, [later], places)
    assert {r.op.reference: r.state for r in done.rows}["002INT10099"] == POSTED
    assert ("002INT10099", "posted", 15000) in operations(ledger, cid, OTHER)
    assert turnover(ledger, cid, loans) == 35000
    assert turnover(ledger, cid, loans, lender) == 35000  # both on the lender
    assert [(r.iban, r.account_id, r.waiting) for r in iban_rules(ledger.conn, cid)] == sorted(
        [(CARD_IBAN, loans, 0), (USD_IBAN, None, 1)]
    )


def turnover(ledger, cid, account_id, value=None) -> int:
    """What posted documents put on the debit of the account (`value` — with it in the
    subconto)."""
    return ledger.conn.execute(
        "SELECT COALESCE(SUM(p.amount), 0) FROM postings p "
        "JOIN documents d ON d.id = p.document_id AND d.status = 'posted' "
        "WHERE p.company_id = ? AND p.debit_account_id = ? "
        "AND (? IS NULL OR ? IN (p.dt_sc1, p.dt_sc2, p.dt_sc3))",
        (cid, account_id, value, value),
    ).fetchone()[0]
