"""«Hesab bağlantı kodları», the bank's block (D294): where the bank's lines post is the
company's rule, not the program's guess.

Kapital Bank, the manat account, 5 000.00 at the start. The file:
  03.08  Beta (VÖEN 2200000002, new)  −300.00  no e-qaimə, no debt — an advance?
  04.08  the budget, code 4121211      −52.00  which tax account — nobody knows
  05.08  the budget, code 4121211      −30.00  the same tax again
Without a rule both taxes wait as drafts: the balance stays 5 000.00.

The account of a debt (D295). Alfa's e-qaimə MT260800000001 of 1 180.00 and Gamma's debt of
500.00 without a number lie on 60.5, not on 60.1 the program would guess:
  Alfa pays 1 000.00 naming the e-qaimə → 60.5: 1 180.00 − 1 000.00 = 180.00 still owed;
  Gamma is paid 200.00 without a number → 60.5: 500.00 − 200.00 = 300.00 still owed.
"""

from __future__ import annotations

import pytest

from modern_gl.application.bank.account_rules import (
    TaxRule,
    account_of_kind,
    kind_rule,
    tax_rule,
    tax_rules,
)
from modern_gl.application.bank.balance import account_balance
from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.bank.file_review import FileSaid
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.imported import DRAFT, POSTED
from modern_gl.application.bank.operations import SALARY, SUPPLIER, TAX, load_bank_operation
from modern_gl.application.bank.party_groups import party_groups
from modern_gl.application.bank.settings import bank_settings
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.errors import ValidationError
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file

TREASURY = "AZ36CTRE00000000000007017617 / DSMF MERKEZI SOSIAL SIGORTA FUI / 1300115511"
LINES = [
    ("2026-08-03", "1003 / 502", "AZ44AIIB00000000000000000002 / BETA MMC / 2200000002",
     "-300", "-300", "muqavileye esasen avans"),
    ("2026-08-04", "1005 / 504", TREASURY, "-52", "-52",
     "41212112026 IYUL DSMF 3 FAIZ SOSIAL AYIRMALAR"),
    ("2026-08-05", "1006 / 505", TREASURY, "-30", "-30",
     "41212112026 AVQUST DSMF 3 FAIZ SOSIAL AYIRMALAR"),
]  # fmt: skip
BETA, BUDGET = "2200000002|out", "tax:4121211|out"


@pytest.fixture
def firm(ledger, tmp_path):
    cid = ledger.create_company("ООО Привязки")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("51", "60", "60.1", "68.1", "69", "70", "80")}
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    acc["60.5"] = ledger.add_account(
        cid, "60.5", "Поставщики услуг", parent=acc["60"], account_type="payable",
        subconto=[counterparty],
    )  # fmt: skip
    bank = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    ledger.post_new(
        cid, "2026-08-01", [PostingInput(acc["51"], acc["80"], "5000", [bank], [owner])]
    )
    path = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES)
    places = iban_places(ledger.conn, cid)
    return {"cid": cid, "acc": acc, "files": [read_bank_file(path)], "places": places}


def load(ledger, firm, said=None):
    cid = firm["cid"]
    done = ledger.bank.import_bank_files(cid, firm["files"], firm["places"], said=said)
    return {row.op.reference: row for row in done.rows}


def lines(ledger, cid, reference):
    row = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND reference = ?", (cid, reference)
    ).fetchone()
    op = load_bank_operation(ledger.conn, cid, row["id"])
    codes = {r["id"]: r["code"] for r in ledger.conn.execute("SELECT id, code FROM accounts")}
    return [(codes.get(x.account_id), x.amount) for x in op.lines]


def balance(ledger, firm):
    [place] = firm["places"].values()
    return place_balance(ledger.conn, firm["cid"], place, "2026-08-05")


def test_without_a_rule_a_tax_waits_for_its_account(ledger, firm):
    rows = load(ledger, firm)
    assert (rows["1005"].state, rows["1006"].state) == (DRAFT, DRAFT)
    assert balance(ledger, firm) == 500000  # Beta waits too: nothing moved


def test_a_tax_goes_by_the_rule_of_its_budget_code(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    ledger.bank.set_tax_account(cid, "4121211", acc["69"])
    rows = load(ledger, firm)
    assert (rows["1005"].state, rows["1006"].state) == (POSTED, POSTED)
    assert lines(ledger, cid, "1005") == [("69", 5200)]
    assert lines(ledger, cid, "1006") == [("69", 3000)]
    assert balance(ledger, firm) == 491800  # 5 000.00 − 52.00 − 30.00


def test_the_account_answered_in_the_check_is_the_rule_from_now_on(ledger, firm):
    """The operator says the account of the budget's decision once: both payments post,
    and the next load of the same tax asks nothing."""
    cid, acc = firm["cid"], firm["acc"]
    assert tax_rule(ledger.conn, cid, "4121211") is None
    rows = load(ledger, firm, FileSaid(accounts={BUDGET: acc["69"]}, confirmed=[BUDGET]))
    assert (rows["1005"].state, rows["1006"].state) == (POSTED, POSTED)
    assert tax_rule(ledger.conn, cid, "4121211") == acc["69"]
    assert tax_rules(ledger.conn, cid) == [
        TaxRule("4121211", "41212112026 AVQUST DSMF 3 FAIZ SOSIAL AYIRMALAR", acc["69"])
    ]
    assert balance(ledger, firm) == 491800  # 5 000.00 − 82.00; Beta's advance waits


def test_a_code_nobody_answered_is_listed_to_be_answered(ledger, firm):
    load(ledger, firm)
    [rule] = tax_rules(ledger.conn, firm["cid"])
    assert (rule.code, rule.account_id) == ("4121211", None)


def test_a_supplier_goes_to_the_account_of_the_rule(ledger, firm):
    """Beta is new: nothing says its account but the kind. The guess is 60.1, the first
    payable account; the company's rule — 60.5."""
    cid, acc = firm["cid"], firm["acc"]
    assert account_of_kind(ledger.conn, cid, SUPPLIER) == acc["60.1"]
    ledger.bank.set_kind_account(cid, SUPPLIER, acc["60.5"])
    rows = load(ledger, firm, FileSaid(confirmed=[BETA]))
    assert rows["1003"].state == POSTED
    assert lines(ledger, cid, "1003") == [("60.5", 30000)]
    assert balance(ledger, firm) == 470000  # 5 000.00 − 300.00


def test_the_rules_are_read_and_saved_with_the_banks_settings(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    ledger.bank.set_bank_settings(
        cid, {}, {}, kind_accounts={SALARY: acc["70"], TAX: acc["68.1"]},
        tax_accounts={"1111213": acc["69"]},
    )  # fmt: skip
    found = bank_settings(ledger, cid)
    assert {k.kind: (k.account_id, k.guess) for k in found.kinds} == {
        "supplier": (None, acc["60.1"]),
        "customer": (None, ledger.account_id(cid, "62.1")),
        "salary": (acc["70"], acc["70"]),
        "tax": (acc["68.1"], None),
    }
    assert found.taxes == [TaxRule("1111213", "", acc["69"])]
    ledger.bank.set_bank_settings(cid, {}, {}, kind_accounts={SALARY: None})
    assert kind_rule(ledger.conn, cid, SALARY) is None


def test_a_rule_takes_only_a_posting_account_of_the_company(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    with pytest.raises(ValidationError):
        ledger.bank.set_kind_account(cid, SUPPLIER, acc["60"])  # a group
    with pytest.raises(ValidationError):
        ledger.bank.set_kind_account(cid, "fee", acc["69"])  # the fee is a role, not a kind
    with pytest.raises(ValidationError):
        ledger.bank.set_tax_account(cid, " ", acc["69"])


DEBTS = [
    ("2026-08-03", "2001 / 601", "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
     "-1000", "-1000", "MT260800000001 e-qaimeye esasen"),
    ("2026-08-04", "2002 / 602", "AZ33UBAZ00000000000000000009 / QAMMA MMC / 3300000003",
     "-200", "-200", "xidmet haqqi"),
]  # fmt: skip


@pytest.fixture
def owing(ledger, firm, tmp_path):
    """Alfa and Gamma are owed on 60.5; nobody was paid through the bank yet."""
    cid, acc = firm["cid"], firm["acc"]
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    gamma = ledger.add_subconto_value(cid, counterparty, "Гамма")
    ledger.set_subconto_value_tax(cid, gamma, "3300000003")
    other = ledger.account_id(cid, "91.3")
    ledger.post_new(
        cid,
        "2026-08-01",
        [
            PostingInput(other, acc["60.5"], "1180", [], [alfa], invoice="MT260800000001"),
            PostingInput(other, acc["60.5"], "500", [], [gamma]),
        ],
    )
    path = kapital_file(tmp_path / "debts.xlsx", AZN_IBAN, "AZN", "5000", DEBTS)
    return {**firm, "files": [read_bank_file(path)], "alfa": alfa, "gamma": gamma}


def test_a_payment_goes_to_the_account_its_debt_lies_on(ledger, owing):
    cid, acc = owing["cid"], owing["acc"]
    rows = load(ledger, owing, FileSaid(confirmed=["3300000003|out"]))
    assert (rows["2001"].state, rows["2002"].state) == (POSTED, POSTED)
    assert lines(ledger, cid, "2001") == [("60.5", 100000)]
    assert lines(ledger, cid, "2002") == [("60.5", 20000)]
    # Dt − Kt on 60.5: −1 180.00 + 1 000.00 = −180.00; −500.00 + 200.00 = −300.00
    assert account_balance(ledger.conn, cid, acc["60.5"], owing["alfa"], "2026-08-05") == -18000
    assert account_balance(ledger.conn, cid, acc["60.5"], owing["gamma"], "2026-08-05") == -30000
    assert account_balance(ledger.conn, cid, acc["60.1"], None, "2026-08-05") == 0
    assert balance(ledger, owing) == 380000  # 5 000.00 − 1 000.00 − 200.00


def test_the_account_a_person_chose_is_over_the_debts(ledger, owing):
    cid, acc = owing["cid"], owing["acc"]
    said = FileSaid(accounts={"3300000003|out": acc["60.1"]}, confirmed=["3300000003|out"])
    load(ledger, owing, said)
    assert lines(ledger, cid, "2002") == [("60.1", 20000)]


def test_a_new_counterparty_goes_to_the_account_of_its_folder(ledger, firm):
    """D297: Beta is new — no debt, no last time. Put into «Xarici» whose rule for a
    supplier is 60.5, its advance of 300.00 goes there, not to 60.1 of the guess."""
    cid, acc = firm["cid"], firm["acc"]
    assert ledger.bank.set_party_group(cid, [("2200000002", "BETA MMC")], "Xarici") == 1
    [(group, name)] = party_groups(ledger.conn, cid)
    assert name == "Xarici"
    ledger.bank.set_group_account(cid, group, SUPPLIER, acc["60.5"])
    rows = load(ledger, firm, FileSaid(confirmed=[BETA]))
    assert rows["1003"].state == POSTED
    assert lines(ledger, cid, "1003") == [("60.5", 30000)]
    assert balance(ledger, firm) == 470000  # 5 000.00 − 300.00
    assert [(g.name, g.kind, g.account_id) for g in bank_settings(ledger, cid).groups] == [
        ("Xarici", "supplier", acc["60.5"]),
        ("Xarici", "customer", None),
    ]


def test_the_debt_is_before_the_folder_and_the_same_name_is_one_folder(ledger, owing):
    """Gamma is owed 500.00 on 60.5; its folder says 60.1 — the debt wins: 60.5."""
    cid, acc = owing["cid"], owing["acc"]
    ledger.bank.set_party_group(cid, [("3300000003", "QAMMA MMC")], "Yerli")
    ledger.bank.set_party_group(cid, [("1100000001", "ALFA MMC")], " yerli ")
    [(group, _)] = party_groups(ledger.conn, cid)  # one folder, however it is typed
    ledger.bank.set_group_account(cid, group, SUPPLIER, acc["60.1"])
    load(ledger, owing, FileSaid(confirmed=["3300000003|out"]))
    assert lines(ledger, cid, "2002") == [("60.5", 20000)]


def test_a_folder_rule_takes_only_a_folder_and_a_posting_account(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    ledger.bank.set_party_group(cid, [("2200000002", "BETA MMC")], "Xarici")
    [(group, _)] = party_groups(ledger.conn, cid)
    with pytest.raises(ValidationError):
        ledger.bank.set_group_account(cid, group, SUPPLIER, acc["60"])  # a group of accounts
    with pytest.raises(ValidationError):
        ledger.bank.set_group_account(cid, group, TAX, acc["69"])
    with pytest.raises(ValidationError):
        ledger.bank.set_group_account(cid, 10**6, SUPPLIER, acc["60.5"])
    assert ledger.bank.set_party_group(cid, [("", "NOBODY KNOWN")], group) == 0


def turnover(ledger, cid, code):
    """The debit turnover of an account (posted), minor units."""
    row = ledger.conn.execute(
        "SELECT COALESCE(SUM(p.amount), 0) AS dt FROM postings p "
        "JOIN documents d ON d.id = p.document_id AND d.status = 'posted' "
        "JOIN accounts a ON a.id = p.debit_account_id WHERE p.company_id = ? AND a.code = ?",
        (cid, code),
    ).fetchone()
    return row["dt"]


def test_a_rule_changed_after_the_load_moves_what_was_loaded(ledger, firm):
    """D298: both taxes were posted to 68.1 (52.00 + 30.00 = 82.00). The rule of the code
    is changed to 69: nothing moves by itself — 2 operations are said to stand elsewhere;
    moved: Дт 69 82.00, Дт 68.1 0.00; the bank's balance stays 5 000.00 − 82.00."""
    cid, acc = firm["cid"], firm["acc"]
    load(ledger, firm, FileSaid(accounts={BUDGET: acc["68.1"]}, confirmed=[BUDGET]))
    assert (turnover(ledger, cid, "68.1"), turnover(ledger, cid, "69")) == (8200, 0)
    assert bank_settings(ledger, cid).misfits == 0
    ledger.bank.set_tax_account(cid, "4121211", acc["69"])
    assert bank_settings(ledger, cid).misfits == 2
    assert (turnover(ledger, cid, "68.1"), turnover(ledger, cid, "69")) == (8200, 0)
    assert ledger.bank.move_to_rules(cid) == 2
    assert (turnover(ledger, cid, "68.1"), turnover(ledger, cid, "69")) == (0, 8200)
    assert lines(ledger, cid, "1005") == [("69", 5200)]
    assert bank_settings(ledger, cid).misfits == 0
    assert balance(ledger, firm) == 491800


def test_a_draft_that_waited_for_its_account_gets_it_and_stays_a_draft(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    load(ledger, firm)  # nobody answered: both taxes are drafts without an account
    assert lines(ledger, cid, "1005") == [(None, 5200)]
    ledger.bank.set_bank_settings(cid, {}, {}, tax_accounts={"4121211": acc["69"]}, move=True)
    assert lines(ledger, cid, "1005") == [("69", 5200)]
    assert lines(ledger, cid, "1006") == [("69", 3000)]
    assert turnover(ledger, cid, "69") == 0 and balance(ledger, firm) == 500000  # still drafts


def test_a_closed_period_and_a_suppliers_payment_are_not_moved(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    load(ledger, firm, FileSaid(accounts={BUDGET: acc["68.1"]}, confirmed=[BUDGET, BETA]))
    ledger.set_closed_through(cid, "2026-08-04")  # the tax of 04.08 closed, of 05.08 open
    ledger.bank.set_tax_account(cid, "4121211", acc["69"])
    ledger.bank.set_kind_account(cid, SUPPLIER, acc["60.5"])
    assert ledger.bank.move_to_rules(cid) == 1
    assert lines(ledger, cid, "1005") == [("68.1", 5200)]
    assert lines(ledger, cid, "1006") == [("69", 3000)]
    assert lines(ledger, cid, "1003") == [("60.1", 30000)]  # Beta's advance stays
