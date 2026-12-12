"""What a statement's line is by the words of its purpose (D305).

PAŞA Bank's current account in manat (51), nobody looks through the loads. Hand-calculated:

September, opening 1 000.00:
  02.09  −1 475.10  SAFI KARE MMC, VÖEN 1400698021                    −475.10  a supplier
  02.09      −2.95  Pasha Bank «Charge for…»                          −478.05  the bank's fee
  12.09     −51.99  Pasha Bank «Interest Payment of the Loan…»        −530.04  what is it?
October, opening −530.04:
  12.10     −48.01  Pasha Bank «Interest Payment of the Loan…»        −578.05  the same words
  14.10     −12.40  BOLT OPERATIONS OU, no VÖEN, «Taxi BOLT 14.10»    −590.45  whose?
November, opening −590.45:
  02.11      −7.60  BOLT OPERATIONS OU, no VÖEN, «Taxi BOLT 02.11»    −598.05

The interest of the loan: 51.99 + 48.01 = 100.00; the taxi: 12.40 + 7.60 = 20.00."""

from __future__ import annotations

import pytest

from modern_gl.application.bank import OTHER, SUPPLIER
from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.iban_rules import Answered
from modern_gl.application.bank.settings import bank_settings
from modern_gl.application.bank.text_rules import text_rules
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.errors import ValidationError
from tests.helpers.kapital import OWN_TIN
from tests.helpers.pasha import HC_IBAN, pasha_file
from tests.helpers.pasha_september import HC_LINES

INTEREST = "Interest Payment of the Loan DCL90000001-22 17.00%"
BOLT = "AZ21NABZ01350100000000001944\rBOLT OPERATIONS OU"
SEPTEMBER = [*HC_LINES[1:3], HC_LINES[4]]
OCTOBER = [
    ("2026-10-12", "Pasha Bank", INTEREST, "002ZTRF0101", "", "-48.01"),
    ("2026-10-14", BOLT, "Taxi BOLT 14.10", "002XOBC0102", "", "-12.4"),
]
NOVEMBER = [("2026-11-02", BOLT, "Taxi BOLT 02.11", "002XOBC0201", "", "-7.6")]
MONTHS = {
    "09": ("1000", SEPTEMBER, ("2026-09-01", "2026-09-30")),
    "10": ("-530.04", OCTOBER, ("2026-10-01", "2026-10-31")),
    "11": ("-590.45", NOVEMBER, ("2026-11-01", "2026-11-30")),
}


@pytest.fixture
def firm(ledger):
    cid = ledger.create_company("ООО Новичок")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    ledger.bank.add_bank_account(
        cid, "PAŞA AZN", ledger.account_id(cid, "51"), "current", iban=HC_IBAN
    )
    return cid


@pytest.fixture
def load(ledger, firm, tmp_path):
    def month(name: str):
        opening, lines, period = MONTHS[name]
        path = pasha_file(tmp_path / f"{name}.xlsx", HC_IBAN, "AZN", opening, lines, period)
        places = iban_places(ledger.conn, firm)
        return ledger.bank.import_bank_files(firm, [read_bank_file(path)], places)

    return month


def plain_account(ledger, cid, code, name) -> int:
    """An expense account that asks for no subconto."""
    return ledger.add_account(cid, code, name, parent="91", account_class="expense")


def debit(ledger, cid, account_id) -> int:
    """What posted documents put on the debit of the account."""
    return ledger.conn.execute(
        "SELECT COALESCE(SUM(p.amount), 0) FROM postings p "
        "JOIN documents d ON d.id = p.document_id AND d.status = 'posted' "
        "WHERE p.company_id = ? AND p.debit_account_id = ?",
        (cid, account_id),
    ).fetchone()[0]


def operations(ledger, cid) -> list[tuple[str, str, str, int]]:
    """(reference, kind, status, the note's first word or "") of every operation."""
    return [
        tuple(r)
        for r in ledger.conn.execute(
            "SELECT o.reference, o.kind, d.status, o.note <> '' FROM bank_operations o "
            "JOIN documents d ON d.id = o.document_id WHERE o.company_id = ? ORDER BY o.id",
            (cid,),
        )
    ]


def test_the_words_of_a_purpose_are_answered_once(ledger, firm, load):
    """The interest waits on the unidentified account (51.99) — the company says once
    what «Interest Payment of the Loan» is: it moves to the interest's account; October's
    48.01 goes there by itself — 100.00. The taxi names no VÖEN: its draft is answered
    by «bolt» — 12.40 — and November's 7.60 is posted at once: 20.00."""
    cid = firm
    unknown = ledger.account_id(cid, "76.9")
    interest = plain_account(ledger, cid, "91.7", "Проценты по кредитам")
    taxi = plain_account(ledger, cid, "91.8", "Такси")
    load("09")
    assert debit(ledger, cid, unknown) == 5199

    # typed in any case; the line the load put on the unidentified account moves
    done = ledger.bank.answer_text(cid, "interest payment of the LOAN", interest)
    assert done == Answered(changed=1, posted=1)
    assert (debit(ledger, cid, unknown), debit(ledger, cid, interest)) == (0, 5199)
    assert ("002ZTRF0004", OTHER, "posted", 0) in operations(ledger, cid)  # no question left

    load("10")
    assert debit(ledger, cid, interest) == 5199 + 4801 == 10000
    assert debit(ledger, cid, unknown) == 0
    assert ("002XOBC0102", SUPPLIER, "draft", 1) in operations(ledger, cid)  # whose money?

    assert ledger.bank.answer_text(cid, "Bolt", taxi) == Answered(changed=1, posted=1)
    assert ("002XOBC0102", OTHER, "posted", 0) in operations(ledger, cid)
    assert debit(ledger, cid, taxi) == 1240

    load("11")
    assert ("002XOBC0201", OTHER, "posted", 0) in operations(ledger, cid)
    assert debit(ledger, cid, taxi) == 1240 + 760 == 2000
    assert [(r.folded, r.text, r.account_id) for r in text_rules(ledger.conn, cid)] == [
        ("interest payment of the loan", "interest payment of the LOAN", interest),
        ("bolt", "Bolt", taxi),
    ]
    assert bank_settings(ledger, cid).texts == text_rules(ledger.conn, cid)


def test_an_account_that_asks_for_an_item_is_completed_once(ledger, firm, load):
    """«bolt» is 26, and 26 keeps a cost item: the draft gets the account and says what
    it lacks — a person names the item once (12.40 posted); November's 7.60 takes the
    item as last time and is posted: 20.00 on 26 with that item."""
    cid = firm
    general = ledger.account_id(cid, "26")
    load("09")
    load("10")
    assert ledger.bank.answer_text(cid, "bolt", general) == Answered(changed=1, posted=0)
    [(op_id, kind, status, note)] = [
        tuple(r)
        for r in ledger.conn.execute(
            "SELECT o.id, o.kind, d.status, o.note FROM bank_operations o "
            "JOIN documents d ON d.id = o.document_id WHERE o.reference = '002XOBC0102'"
        )
    ]
    assert (kind, status) == (OTHER, "draft") and note
    item = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Такси")
    ledger.bank.change_line_value(cid, [op_id], item)
    assert ledger.bank.post_bank_operations(cid, [op_id]).posted == [op_id]
    assert debit(ledger, cid, general) == 1240

    load("11")
    assert ("002XOBC0201", OTHER, "posted", 0) in operations(ledger, cid)
    on_item = ledger.conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM postings WHERE company_id = ? "
        "AND debit_account_id = ? AND dt_sc1 = ?",
        (cid, general, item),
    ).fetchone()[0]
    assert on_item == 1240 + 760 == 2000


def test_a_rule_speaks_only_of_lines_nothing_else_names(ledger, firm, load):
    """The rules stand before the first load. «payment» is in the supplier's purpose too
    — a line with a VÖEN is its counterparty's, not the words'. Of two rules that fit
    the longer wins: «interest payment», not «payment». A rule taken away —
    October's interest is what nobody knows again."""
    cid = firm
    unknown = ledger.account_id(cid, "76.9")
    interest = plain_account(ledger, cid, "91.7", "Проценты по кредитам")
    other = plain_account(ledger, cid, "91.8", "Прочее")
    assert ledger.bank.answer_text(cid, "payment", other) == Answered(changed=0, posted=0)
    ledger.bank.set_bank_settings(
        cid, {}, {}, named_accounts={("text", "Interest  Payment"): interest}
    )
    load("09")
    assert ("002XOBC0002", SUPPLIER, "draft", 1) in operations(ledger, cid)
    assert (debit(ledger, cid, interest), debit(ledger, cid, other)) == (5199, 0)

    ledger.bank.set_bank_settings(
        cid, {}, {}, named_accounts={("text", "INTEREST PAYMENT"): None, ("text", "payment"): None}
    )
    assert text_rules(ledger.conn, cid) == []
    load("10")
    assert debit(ledger, cid, unknown) == 4801


def test_words_too_short_are_no_rule(ledger, firm):
    with pytest.raises(ValidationError):
        ledger.bank.answer_text(firm, " a ", ledger.account_id(firm, "26"))
    assert text_rules(ledger.conn, firm) == []


def test_the_rule_names_the_item_itself(ledger, firm, load):
    """D306. «bolt» is 26 with the item «Такси»: the draft of 12.40 is posted at once,
    November's 7.60 too — 20.00 on 26 with the item, nobody completed a line. The item
    of another directory is refused. The rule moved to 44, which keeps cost items too,
    keeps the item; moved to an account without the directory — it has none."""
    cid = firm
    general, selling = ledger.account_id(cid, "26"), ledger.account_id(cid, "44")
    item = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Такси")
    firm_kind = ledger.subconto_kind_id(cid, "counterparty")
    somebody = ledger.add_subconto_value(cid, firm_kind, "Кто-то")
    load("09")
    load("10")
    with pytest.raises(ValidationError):
        ledger.bank.answer_text(cid, "bolt", general, somebody)
    assert text_rules(ledger.conn, cid) == []

    assert ledger.bank.answer_text(cid, "bolt", general, item) == Answered(changed=1, posted=1)
    load("11")
    assert ("002XOBC0201", OTHER, "posted", 0) in operations(ledger, cid)
    on_item = ledger.conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM postings WHERE company_id = ? "
        "AND debit_account_id = ? AND dt_sc1 = ?",
        (cid, general, item),
    ).fetchone()[0]
    assert on_item == 1240 + 760 == 2000

    ledger.bank.set_bank_settings(cid, {}, {}, named_accounts={("text", "bolt"): selling})
    assert [(r.account_id, r.value_id) for r in text_rules(ledger.conn, cid)] == [(selling, item)]
    plain = plain_account(ledger, cid, "91.8", "Такси")
    ledger.bank.set_bank_settings(cid, {}, {}, named_accounts={("text", "bolt"): plain})
    assert [(r.account_id, r.value_id) for r in text_rules(ledger.conn, cid)] == [(plain, None)]
