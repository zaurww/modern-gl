"""Bank statements and bank accounts of the module (D78).

Kapital AZN on 51, hand-calculated:
  01.03  in  10 000.00                  → 10 000.00
  02.03  out  1 200.00, in 300.00       →  9 100.00   bank says 9 100.00: reconciled
  06.03  out     50.00                  →  9 050.00   bank says 9 040.00: −10.00
  07–09.03 (weekend + Monday) out 100.00 on 09.03 → 8 950.00   bank not entered
  10.03  nothing, the bank's balance entered →  8 950.00
"""

from __future__ import annotations

import pytest

from modern_gl.application.bank import (
    CARD,
    CURRENCY,
    CURRENT,
    DIFF,
    IN,
    OK,
    OPEN,
    OUT,
    WAITS,
    BankLine,
    BankOperationInput,
    bank_accounts,
    bank_places,
    bank_statements,
)
from modern_gl.application.bank.words import checks_text, status_text, status_tone
from modern_gl.application.ledger import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import set_language


@pytest.fixture
def firm(ledger):
    cid = ledger.create_company("ООО Выписки")
    apply_chart_template(ledger, cid, "1c77", "ru")
    banks = ledger.subconto_kind_id(cid, "bank_account")
    azn = ledger.add_subconto_value(cid, banks, "Kapital AZN")
    usd = ledger.add_subconto_value(cid, banks, "Kapital USD")
    ledger.set_subconto_value_currency(cid, usd, ledger.currency_id(cid, "USD"))
    owner = ledger.add_subconto_value(
        cid, ledger.subconto_kind_id(cid, "counterparty"), "Учредитель"
    )
    a51, a80 = ledger.account_id(cid, "51"), ledger.account_id(cid, "80")

    def money(day: str, amount: str, into: bool) -> None:
        line = (
            PostingInput(a51, a80, amount, [azn], [owner])
            if into
            else PostingInput(a80, a51, amount, [owner], [azn])
        )
        ledger.post_new(cid, day, [line])

    money("2026-03-01", "10000", True)
    money("2026-03-02", "1200", False)
    money("2026-03-02", "300", True)
    money("2026-03-06", "50", False)
    money("2026-03-09", "100", False)
    ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-07", "2026-03-09")
    return cid, a51, azn


def place_of(ledger, cid, value_id):
    return next(p for p in bank_places(ledger.conn, cid) if p.value_id == value_id)


def test_days_and_periods_with_their_balances(ledger, firm):
    cid, _, azn = firm
    rows = bank_statements(ledger.conn, cid, place_of(ledger, cid, azn))
    assert [
        (s.date_from, s.date_to, s.opening, s.money_in, s.money_out, s.closing, s.lines)
        for s in rows
    ] == [
        ("2026-03-01", "2026-03-01", 0, 1_000_000, 0, 1_000_000, 1),
        ("2026-03-02", "2026-03-02", 1_000_000, 30_000, 120_000, 910_000, 2),
        ("2026-03-06", "2026-03-06", 910_000, 0, 5_000, 905_000, 1),
        ("2026-03-07", "2026-03-09", 905_000, 0, 10_000, 895_000, 1),
    ]
    assert [s.id is None for s in rows] == [True, True, True, False]  # days not entered yet


def test_the_bank_closing_reconciles_a_statement(ledger, firm):
    cid, a51, azn = firm
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-02", "2026-03-02", 910_000)
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-06", "2026-03-06", 904_000)
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-10", "2026-03-10", 895_000)
    rows = bank_statements(ledger.conn, cid, place_of(ledger, cid, azn))
    assert [(s.date_from, s.status, s.difference) for s in rows] == [
        ("2026-03-01", OPEN, None),
        ("2026-03-02", OK, 0),
        ("2026-03-06", DIFF, -1_000),  # the bank has 10.00 less: a fee not entered?
        ("2026-03-07", OPEN, None),
        ("2026-03-10", OK, 0),  # nothing moved, the bank says the same 8 950.00
    ]
    assert (rows[-1].opening, rows[-1].closing, rows[-1].lines) == (895_000, 895_000, 0)
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-06", "2026-03-06", None)
    assert bank_statements(ledger.conn, cid, place_of(ledger, cid, azn))[2].status == OPEN


def test_an_empty_day_is_not_a_statement(ledger, firm):
    """A day opened with no line and no balance of the bank (03.03, 04.03 — entered by
    «+ Выписка» before) is not listed; the day being opened is (`also`), entered or not,
    with what the account holds: 9 100.00 after 02.03. An empty period stays — it was
    asked for. A draft or the bank's balance makes the day a statement again."""
    cid, a51, azn = firm
    place = place_of(ledger, cid, azn)
    ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-03", "2026-03-03")
    ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-04", "2026-03-04")
    ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-14", "2026-03-15")
    days = ["2026-03-01", "2026-03-02", "2026-03-06", "2026-03-07", "2026-03-14"]
    assert [s.date_from for s in bank_statements(ledger.conn, cid, place)] == days
    rows = bank_statements(ledger.conn, cid, place, ("2026-03-03", "2026-03-03"))
    opened = rows[2]
    assert (opened.date_from, opened.id is None, opened.opening, opened.closing, opened.lines) == (
        "2026-03-03",
        False,
        910_000,
        910_000,
        0,
    )
    rows = bank_statements(ledger.conn, cid, place, ("2026-03-05", "2026-03-05"))
    assert [(s.date_from, s.id, s.opening) for s in rows if s.date_from == "2026-03-05"] == [
        ("2026-03-05", None, 910_000)
    ]
    # a day inside a period entered is that period's, not a statement of its own
    rows = bank_statements(ledger.conn, cid, place, ("2026-03-08", "2026-03-08"))
    assert [s.date_from for s in rows] == days
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-04", "2026-03-04", 910_000)
    rows = bank_statements(ledger.conn, cid, place)
    assert [(s.date_from, s.status) for s in rows if s.date_from == "2026-03-04"] == [
        ("2026-03-04", OK)
    ]


def test_statements_of_one_account_do_not_overlap(ledger, firm):
    cid, a51, azn = firm
    with pytest.raises(ValidationError, match="уже есть выписка"):
        ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-09", "2026-03-10")
    with pytest.raises(ValidationError, match="раньше"):
        ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-12", "2026-03-11")


def test_bank_accounts_by_group_with_what_is_left_to_check(ledger, firm):
    cid, a51, azn = firm
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-02", "2026-03-02", 910_000)
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-06", "2026-03-06", 904_000)
    card = ledger.bank.add_bank_account(
        cid, "ABB Visa", ledger.account_id(cid, "55"), CARD, card_digits="4417"
    )
    rows = bank_accounts(ledger.conn, cid, "2026-03-31")
    assert [
        (r.place.name, r.place.account_code, r.kind, r.balance, r.unchecked, r.differences)
        for r in rows
    ] == [
        ("Kapital AZN", "51", CURRENT, 895_000, 2, 1),
        ("Kapital USD", "52", CURRENCY, 0, 0, 0),
        ("ABB Visa", "55", CARD, 0, 0, 0),
    ]
    assert rows[-1].place.value_id == card and rows[-1].card_digits == "4417"


def test_a_closed_account_and_wrong_card_digits(ledger, firm):
    cid, _, _ = firm
    a55 = ledger.account_id(cid, "55")
    with pytest.raises(ValidationError, match="4 цифры"):
        ledger.bank.add_bank_account(cid, "Yelo Visa", a55, CARD, card_digits="44a7")
    card = ledger.bank.add_bank_account(cid, "Yelo Visa", a55, CARD, card_digits="3388")
    ledger.bank.set_bank_account(cid, a55, card, kind=CARD, card_digits="3388", closed=True)
    row = next(r for r in bank_accounts(ledger.conn, cid, "2026-03-31") if r.place.value_id == card)
    assert row.closed


def test_a_cash_desk_is_not_a_kind_of_a_bank_account(ledger, firm):
    """«Касса» is told by the GL account; as a kind it is refused in words, and nothing of
    the new account is left behind."""
    cid, a51, _ = firm
    before = len(bank_accounts(ledger.conn, cid, "2026-03-31"))
    with pytest.raises(ValidationError, match="неизвестный вид"):
        ledger.bank.add_bank_account(cid, "Kassa 2", a51, "cash")
    assert len(bank_accounts(ledger.conn, cid, "2026-03-31")) == before


def test_a_difference_the_drafts_explain_waits_for_them(ledger, firm):
    """A year loaded as drafts (2026-12-11): the bank's balance differs on every day only
    because the drafts do not move the books' — such a day is not a mistake, it waits.

    After 09.03 the books hold 8 950.00. Drafts: 10.03 in 500.00, 11.03 out 120.00.
      10.03  bank 9 450.00: 500.00 more — the draft of the day: waits
      11.03  bank 9 330.00: 380.00 more = 500.00 − 120.00: waits
      12.03  bank 9 330.00, no draft of its own: waits for those before it
      13.03  bank 9 300.00: 350.00 more, the drafts give 380.00 — 30.00 less with them
    Both posted: 10.03 and 11.03 agree, 13.03 still differs by −30.00."""
    cid, a51, azn = firm
    a80 = ledger.account_id(cid, "80")

    def draft(day: str, direction: str, amount: int) -> int:
        line = BankLine(a80, amount, (ledger_owner(ledger, cid),))
        data = BankOperationInput(day, direction, a51, (line,), subconto=(azn,))
        return ledger.bank.save_bank_operation(cid, data, post=False)

    first = draft("2026-03-10", IN, 50_000)
    second = draft("2026-03-11", OUT, 12_000)
    for day, closing in (("10", 945_000), ("11", 933_000), ("12", 933_000), ("13", 930_000)):
        ledger.bank.set_bank_closing(cid, a51, azn, f"2026-03-{day}", f"2026-03-{day}", closing)
    place = place_of(ledger, cid, azn)
    rows = bank_statements(ledger.conn, cid, place)[-4:]
    assert [(s.date_from, s.status, s.difference, s.drafts, s.after_drafts) for s in rows] == [
        ("2026-03-10", WAITS, 50_000, 1, 0),
        ("2026-03-11", WAITS, 38_000, 1, 0),
        ("2026-03-12", WAITS, 38_000, 0, 0),
        ("2026-03-13", DIFF, 35_000, 0, -3_000),
    ]
    set_language("ru")
    try:
        assert [(status_text(s), status_tone(s)) for s in rows] == [
            ("ждёт черновиков", "amber"),
            ("ждёт черновиков", "amber"),
            ("ждёт прежних черновиков", None),
            ("в банке на 30.00 меньше, чем в программе — и с черновиками", "red"),
        ]
        account = next(a for a in bank_accounts(ledger.conn, cid, "2026-03-31") if a.place == place)
        assert (account.differences, account.drafts) == (1, 2)
        assert checks_text(account) == (
            "не сходится с банком: 1  ·  черновиков: 2  ·  остаток банка не введён — выписок: 4"
        )
    finally:
        set_language("az")
    ledger.bank.post_bank_operations(cid, [first, second])
    rows = bank_statements(ledger.conn, cid, place)[-4:]
    assert [(s.status, s.difference) for s in rows] == [
        (OK, 0),
        (OK, 0),
        (OK, 0),
        (DIFF, -3_000),
    ]


def ledger_owner(ledger, cid) -> int:
    return ledger.conn.execute(
        "SELECT id FROM subconto_values WHERE company_id = ? AND name = 'Учредитель'", (cid,)
    ).fetchone()["id"]
