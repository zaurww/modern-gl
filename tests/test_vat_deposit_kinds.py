"""ƏDV depozit from the portal: the user says what a counterparty's operations are (D282).

The portal's operations of `tests.helpers.vat_deposit` (01–03.10.2026). Hand-calculated:

  Alfa 02.10 out 12.44 — the portal says «to a supplier» (60.1); the user says «a refund
  to a customer»: Дт 62.1 Кт 55 12.44, the operation's kind — customer.

  Beta 01.10 in 594.00 loaded first as the portal says: a customer, 62.1. Then Beta's
  03.10 in 90.00, the user says «a supplier returns ƏDV»: last time's 62.1 is not a
  supplier's account — Дт 55 Кт 60.1 90.00 (the first account of the suppliers' type).

  Not said: Alfa's 90.00 coming in after it was paid as a supplier — the portal says
  «a customer», last time says «a supplier»: Дт 55 Кт 60.1, kind supplier.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from modern_gl.application.bank import CUSTOMER, SUPPLIER, TAX, load_bank_operation
from modern_gl.application.bank.deposit_import import parse_operation
from modern_gl.application.bank.operation_types import operation_types
from modern_gl.domain.errors import ValidationError
from tests.helpers.vat_deposit import BETA, OWN_TIN, operations, raw

ALFA = "1100000001"


@pytest.fixture
def firm(deposit_firm):
    return deposit_firm


def _posted(ledger, cid, reference):
    row = ledger.conn.execute(
        "SELECT id, kind FROM bank_operations WHERE company_id = ? AND reference = ?",
        (cid, reference),
    ).fetchone()
    op = load_bank_operation(ledger.conn, cid, row["id"])
    codes = {r["id"]: r["code"] for r in ledger.conn.execute("SELECT id, code FROM accounts")}
    return row["kind"], [(codes[x.account_id], x.amount) for x in op.lines]


def test_the_kind_said_for_a_counterparty_takes_its_account(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    done = ledger.bank.import_vat_deposit(cid, place, operations(), 100000, kinds={ALFA: CUSTOMER})
    row = next(r for r in done.rows if r.op.reference == "2619000000000002")
    assert (row.kind, row.op.kind) == (CUSTOMER, CUSTOMER)
    assert row.accounts == (firm["acc"]["62.1"],)
    assert _posted(ledger, cid, "2619000000000002") == (CUSTOMER, [("62.1", 1244)])


def test_last_time_of_another_kind_is_not_taken(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    ops = operations()
    ledger.bank.import_vat_deposit(cid, place, ops[:1], 100000)  # Beta 594.00 → 62.1
    assert _posted(ledger, cid, "2619000000000001")[0] == CUSTOMER
    ledger.bank.import_vat_deposit(cid, place, [ops[3]], 100000, kinds={BETA: SUPPLIER})
    assert _posted(ledger, cid, "id20261003100000") == (SUPPLIER, [("60.1", 9000)])


def test_without_a_word_money_the_other_way_is_a_payment(ledger, firm):
    """D291: Alfa was paid 12.44 as a supplier (60.1); 90.00 in from Alfa is a customer's
    payment (62.1) — a firm sells and buys; a refund is what the person says."""
    cid, place = firm["cid"], firm["place"]
    ops = operations()
    ledger.bank.import_vat_deposit(cid, place, [ops[1]], 100000)  # Alfa paid 12.44 → 60.1
    back = replace(ops[3], tin=ALFA, name=ops[1].name)  # 90.00 in from Alfa's bank
    assert back.kind == CUSTOMER  # as the portal says
    ledger.bank.import_vat_deposit(cid, place, [back], 100000)
    assert _posted(ledger, cid, "id20261003100000") == (CUSTOMER, [("62.1", 9000)])


def test_a_kind_the_deposit_has_not_is_refused(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    with pytest.raises(ValidationError):
        ledger.bank.preview_vat_deposit(cid, place, operations(), 100000, kinds={ALFA: "salary"})
    seen = ledger.bank.preview_vat_deposit(cid, place, operations(), 100000, kinds={ALFA: TAX})
    row = next(r for r in seen.rows if r.op.reference == "2619000000000002")
    assert (row.kind, row.accounts) == (TAX, (firm["acc"]["68.2"],))


# The company's own kinds (D282): «Kapital xərclər» under the suppliers, posting to 76.3.
#   Alfa 02.10 out 12.44 said «Kapital xərclər»: Дт 76.3 Кт 55 12.44, kind supplier.
#   Alfa's next 12.44 (another receipt), nothing said: last time's kind and its 76.3.
#   A kind with no account of its own: the suppliers' first account, 60.1.


def _typed(ledger, cid, reference):
    row = ledger.conn.execute(
        "SELECT t.type_id FROM bank_operations o JOIN bank_operation_typed t "
        "ON t.company_id = o.company_id AND t.operation_id = o.id "
        "WHERE o.company_id = ? AND o.reference = ?",
        (cid, reference),
    ).fetchone()
    return row["type_id"] if row else None


def test_the_companys_own_kind_posts_to_its_account(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    capex = ledger.bank.add_operation_type(
        cid, SUPPLIER, " Kapital  xərclər ", ledger.account_id(cid, "76.3")
    )
    ops = operations()
    done = ledger.bank.import_vat_deposit(cid, place, [ops[1]], 100000, kinds={ALFA: capex})
    assert (done.rows[0].kind, done.rows[0].type_id) == (SUPPLIER, capex)
    assert _posted(ledger, cid, "2619000000000002") == (SUPPLIER, [("76.3", 1244)])
    assert _typed(ledger, cid, "2619000000000002") == capex
    again = replace(ops[1], receipt="2619000000000009", day="2026-10-05", moment="20261005")
    ledger.bank.import_vat_deposit(cid, place, [again], 100000)
    assert _posted(ledger, cid, "2619000000000009") == (SUPPLIER, [("76.3", 1244)])
    assert _typed(ledger, cid, "2619000000000009") == capex


def test_a_kind_without_its_account_takes_the_natures(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    rent = ledger.bank.add_operation_type(cid, SUPPLIER, "İcarə")
    ledger.bank.import_vat_deposit(cid, place, [operations()[1]], 100000, kinds={ALFA: rent})
    assert _posted(ledger, cid, "2619000000000002") == (SUPPLIER, [("60.1", 1244)])
    ledger.bank.set_operation_type_account(cid, rent, ledger.account_id(cid, "76.3"))
    assert [(t.name, t.account_id) for t in operation_types(ledger.conn, cid)] == [
        ("İcarə", ledger.account_id(cid, "76.3"))
    ]


def test_an_operation_of_a_kind_is_deleted(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    rent = ledger.bank.add_operation_type(cid, SUPPLIER, "İcarə")
    ledger.bank.import_vat_deposit(cid, place, [operations()[1]], 100000, kinds={ALFA: rent})
    operation = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE reference = '2619000000000002'"
    ).fetchone()["id"]
    ledger.bank.delete_bank_operation(cid, operation)
    assert _typed(ledger, cid, "2619000000000002") is None


def test_a_kind_is_named_once_under_a_nature(ledger, firm):
    cid = firm["cid"]
    ledger.bank.add_operation_type(cid, SUPPLIER, "İcarə")
    with pytest.raises(ValidationError):
        ledger.bank.add_operation_type(cid, SUPPLIER, "İcarə")
    with pytest.raises(ValidationError):
        ledger.bank.add_operation_type(cid, "nothing", "X")
    with pytest.raises(ValidationError):
        ledger.bank.add_operation_type(cid, SUPPLIER, "  ")
    ledger.bank.add_operation_type(cid, CUSTOMER, "İcarə")  # a customer's rent: another


# Other taxes from the deposit (D282): the portal names the tax of a payment to the budget
# by its budget code. 02.10 out 940.00 — 114117 (ƏDV): 68.2 by its role; 02.10 out 20.88
# — 114114 (a non-resident's ƏDV), the user's own kind «Qeyri-rezident ƏDV» → 68.1:
# Дт 68.1 Кт 55 20.88. The next 114114 (10.00), nothing said: 68.1 and the kind again.

NONRESIDENT = {"code": "114114", "description": "Qeyri-rezidentin əlavə dəyər vergisi"}


def _budget(moment, amount, receipt, tax):
    row = raw(
        moment,
        None,
        Decimal(amount),
        tin="1602473621",
        name="MİLLİ GƏLİRLƏR BAŞ İDARƏSİ",
        kind="SUB_TO_BUDGET",
        destination="BUDGET",
        receipt=receipt,
    )
    return parse_operation({**row, "taxCodeInfo": tax}, OWN_TIN)


def test_each_tax_by_its_budget_code(ledger, firm):
    cid, place = firm["cid"], firm["place"]
    vat = {"code": "114117", "description": "Digər hüquqi şəxslər üzrə ƏDV"}
    ops = [
        _budget("20261002120000", "940", "2619000000000003", vat),
        _budget("20261002130000", "20.88", "2619000000000005", NONRESIDENT),
    ]
    assert (ops[1].kind, ops[1].tax_code) == (TAX, "114114")
    own = ledger.bank.add_operation_type(
        cid, TAX, "Qeyri-rezident ƏDV", ledger.account_id(cid, "68.1")
    )
    ledger.bank.import_vat_deposit(cid, place, ops, 100000, kinds={"tax:114114": own})
    assert _posted(ledger, cid, "2619000000000003") == (TAX, [("68.2", 94000)])
    assert _posted(ledger, cid, "2619000000000005") == (TAX, [("68.1", 2088)])
    later = [
        _budget("20261010120000", "10", "2619000000000006", NONRESIDENT),
        _budget("20261010130000", "30", "2619000000000007", vat),
    ]
    ledger.bank.import_vat_deposit(cid, place, later, 100000)
    assert _posted(ledger, cid, "2619000000000006") == (TAX, [("68.1", 1000)])
    assert _typed(ledger, cid, "2619000000000006") == own
    assert _posted(ledger, cid, "2619000000000007") == (TAX, [("68.2", 3000)])
    assert _typed(ledger, cid, "2619000000000007") is None


def test_a_payment_goes_to_the_account_its_debt_lies_on(ledger, firm):
    """D295: Alfa is owed 100.00 on 60.5, not on 60.1 the program would guess. Its ƏDV of
    12.44 paid from the deposit: Дт 60.5 Кт 55 12.44; 100.00 − 12.44 = 87.56 still owed."""
    from modern_gl.application.bank.balance import account_balance
    from modern_gl.application.ledger.inputs import PostingInput

    cid, place, alfa = firm["cid"], firm["place"], firm["alfa"]
    services = ledger.add_account(
        cid, "60.5", "Поставщики услуг", parent=ledger.account_id(cid, "60"),
        account_type="payable", subconto=[ledger.subconto_kind_id(cid, "counterparty")],
    )  # fmt: skip
    expense = ledger.account_id(cid, "91.3")
    ledger.post_new(cid, "2026-10-01", [PostingInput(expense, services, "100", [], [alfa])])
    ledger.bank.import_vat_deposit(cid, place, [operations()[1]], 100000)
    assert _posted(ledger, cid, "2619000000000002") == (SUPPLIER, [("60.5", 1244)])
    assert account_balance(ledger.conn, cid, services, alfa, "2026-10-03") == -8756
