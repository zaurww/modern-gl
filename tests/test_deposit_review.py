"""What a person checks before the portal's ƏDV operations are loaded (D290).

The portal of `tests.helpers.vat_deposit`, 01–03.10.2026, by counterparty and way:
  Beta in 594.00 + 90.00 = 684.00 — a customer pays: nothing to check;
  the budget out 940.00; Alfa out 12.44 — a supplier: nothing to check;
  the company's own transfer in 200.00 — a draft, its bank account unknown: to check.
The rejected one is not there: 4 groups, 5 operations."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from modern_gl.application.bank import CUSTOMER, SUPPLIER
from modern_gl.application.bank.deposit_commands import deposit_known, deposit_review
from modern_gl.application.bank.deposit_import import parse_operation
from modern_gl.application.bank.statement import place_balance
from tests.helpers.vat_deposit import BETA, OWN_TIN, operations, raw

ALFA, BUDGET, GAMMA = "1100000001", "1602473621", "3333333333"
PERIOD = ("2026-10-01", "2026-10-03")


@pytest.fixture
def firm(deposit_firm):
    return deposit_firm


def groups(ledger, firm, ops, period=PERIOD, **said):
    cid, place = firm["cid"], firm["place"]
    seen = ledger.bank.preview_vat_deposit(cid, place, ops, 100000, period, **said)
    return deposit_review(seen.rows, deposit_known(ledger.conn, cid, place))


def load(ledger, firm, ops, period=PERIOD, **said):
    return ledger.bank.import_vat_deposit(firm["cid"], firm["place"], ops, 100000, period, **said)


def op(moment, income, expense, **more):
    return parse_operation(raw(moment, income, expense, receipt=f"26{moment}", **more), OWN_TIN)


def test_the_operations_are_few_decisions_and_the_doubtful_come_first(ledger, firm):
    found = groups(ledger, firm, operations())
    assert [(g.key, len(g.rows), g.amount) for g in found] == [
        (f"{OWN_TIN}|in", 1, 20000),
        (f"{BUDGET}|out", 1, 94000),
        (f"{BETA}|in", 2, 68400),
        (f"{ALFA}|out", 1, 1244),
    ]
    assert found[0].doubt.startswith("Станет черновиком")
    assert [g.doubt for g in found[1:]] == ["", "", ""]  # the first load: all are new


def test_operations_that_name_no_invoice_are_counted(ledger, firm):
    """Alfa: 12.44 by an e-qaimə and 5.00 that names none."""
    ops = [operations()[1], op("20261002100000", None, Decimal("5"))]
    (alfa,) = groups(ledger, firm, ops)
    assert (len(alfa.rows), alfa.amount, alfa.without_invoice) == (2, 1744, 1)


def test_a_firm_in_both_roles_is_asked_once(ledger, firm):
    """Alfa was paid 12.44 and pays 5.00 itself (D291): each way is a payment — out to a
    supplier (60.1), in from a customer (62.1), not «a supplier returned». One is asked,
    the one of less money — 5.00 < 12.44; loaded so, the next month asks nothing."""
    back = op("20261003090000", Decimal("5"), None)
    found = {g.key: g for g in groups(ledger, firm, [operations()[1], back])}
    assert found[f"{ALFA}|out"].doubt == ""
    assert (found[f"{ALFA}|out"].rows[0].kind, found[f"{ALFA}|out"].rows[0].lines[0][0]) == (
        SUPPLIER,
        "60.1",
    )
    assert (found[f"{ALFA}|in"].rows[0].kind, found[f"{ALFA}|in"].rows[0].lines[0][0]) == (
        CUSTOMER,
        "62.1",
    )
    assert found[f"{ALFA}|in"].doubt.startswith("Этой фирме вы и платите")
    load(ledger, firm, [operations()[1], back])
    november = [op("20261105090000", Decimal("7"), None)]
    (again,) = groups(ledger, firm, november, ("2026-11-01", "2026-11-30"))
    assert (again.rows[0].kind, again.doubt) == (CUSTOMER, "")


def test_the_other_role_in_a_later_load_is_asked(ledger, firm):
    """October: Alfa paid 12.44, a supplier. November: 7.00 comes from Alfa — a customer's
    payment (62.1), and asked: the books knew Alfa as a supplier only."""
    load(ledger, firm, [operations()[1]])
    november = [op("20261105090000", Decimal("7"), None)]
    (came,) = groups(ledger, firm, november, ("2026-11-01", "2026-11-30"))
    assert (came.rows[0].kind, came.rows[0].lines[0][0]) == (CUSTOMER, "62.1")
    assert came.doubt.startswith("Этой фирме вы и платите")


def test_a_refund_said_once_stays_a_refund_that_way(ledger, firm):
    """Alfa was paid 12.44; 5.00 back is said to be the supplier's refund (60.1). The
    next money in from Alfa, 7.00: as last time this way — a refund, 60.1, not asked."""
    back = op("20261003090000", Decimal("5"), None)
    load(ledger, firm, [operations()[1], back], kinds={f"{ALFA}|in": SUPPLIER})
    november = [op("20261105090000", Decimal("7"), None)]
    (again,) = groups(ledger, firm, november, ("2026-11-01", "2026-11-30"))
    assert (again.rows[0].kind, again.rows[0].lines[0][0], again.doubt) == (SUPPLIER, "60.1", "")


def test_a_kind_said_for_one_way_leaves_the_other(ledger, firm):
    """Alfa both buys and sells: in — a customer (62.1), out — a supplier (60.1)."""
    ops = [operations()[1], op("20261003090000", Decimal("5"), None)]
    said = {f"{ALFA}|in": CUSTOMER, f"{ALFA}|out": SUPPLIER}
    found = {g.key: g for g in groups(ledger, firm, ops, kinds=said)}
    assert {k: g.rows[0].lines[0][0] for k, g in found.items()} == {
        f"{ALFA}|in": "62.1",
        f"{ALFA}|out": "60.1",
    }
    # the way of less money (5.00 < 12.44) is asked; a kind chosen answers it on the page
    assert found[f"{ALFA}|out"].doubt == ""
    assert found[f"{ALFA}|in"].doubt.startswith("Этой фирме вы и платите")


def test_a_new_counterparty_is_news_only_after_the_first_load(ledger, firm):
    load(ledger, firm, operations())
    ops = [
        op("20261105090000", None, Decimal("7"), tin=GAMMA, name="QAMMA"),
        op("20261106090000", None, Decimal("9")),
    ]
    found = {g.key: g.doubt for g in groups(ledger, firm, ops, ("2026-11-01", "2026-11-30"))}
    assert found == {f"{GAMMA}|out": "Новый контрагент — проверьте вид", f"{ALFA}|out": ""}


def checked(ledger, firm):
    return {
        r["reference"]: r["is_checked"]
        for r in ledger.conn.execute("SELECT reference, is_checked FROM bank_operations")
    }


def test_what_a_person_looked_through_needs_no_second_check(ledger, firm):
    """Alfa 12.44 out is sure, 5.00 back is doubtful: not answered — it keeps its strip;
    the load nobody looked through (`confirmed` None) keeps every one."""
    back = op("20261003090000", Decimal("5"), None)
    load(ledger, firm, [operations()[1], back], confirmed=())
    assert checked(ledger, firm) == {"2619000000000002": 1, back.reference: 0}
    late = replace(back, receipt="2699", day="2026-11-03", moment="20261103090000")
    load(ledger, firm, [late], ("2026-11-01", "2026-11-30"))
    assert checked(ledger, firm)["2699"] == 0


def test_a_doubt_not_answered_waits_as_a_draft(ledger, firm):
    """D292: Alfa was paid 12.44 and 5.00 comes from it — asked, a firm in both roles. The
    person looked and did not answer: 12.44 is posted, 5.00 is not posted on a guess — a
    draft that says the question. The deposit in the books: −12.44, not −7.44."""
    back = op("20261003090000", Decimal("5"), None)
    done = load(ledger, firm, [operations()[1], back], confirmed=())
    assert (done.posted, [(o.reference, why[:23]) for o, why in done.drafts]) == (
        1,
        [(back.reference, "Этой фирме вы и платите")],
    )
    cid, place = firm["cid"], firm["place"]
    assert place_balance(ledger.conn, cid, place, "2026-10-31") == -1244
    note = ledger.conn.execute(
        "SELECT note FROM bank_operations WHERE reference = ?", (back.reference,)
    ).fetchone()[0]
    assert note.startswith("Этой фирме вы и платите")


def test_a_doubt_answered_or_a_load_nobody_looked_at_is_posted(ledger, firm):
    """The same 12.44 out and 5.00 in: answered — both posted, −12.44 + 5.00 = −7.44;
    nobody looked (`confirmed` None, a load without the page) — posted as before."""
    back = op("20261003090000", Decimal("5"), None)
    done = load(ledger, firm, [operations()[1], back], confirmed=[f"{ALFA}|in"])
    assert (done.posted, done.drafts) == (2, [])
    cid, place = firm["cid"], firm["place"]
    assert place_balance(ledger.conn, cid, place, "2026-10-31") == -744
    late = replace(back, receipt="2699", day="2026-11-03", moment="20261103090000")
    assert load(ledger, firm, [late], ("2026-11-01", "2026-11-30")).posted == 1


def test_a_doubt_answered_is_checked(ledger, firm):
    back = op("20261003090000", Decimal("5"), None)
    load(ledger, firm, [operations()[1], back], confirmed=[f"{ALFA}|in"])
    assert checked(ledger, firm) == {"2619000000000002": 1, back.reference: 1}


def test_a_budget_organisation_that_pays_is_itself(ledger, firm):
    """2026-12-11: two payers showed under one name — the tax's: the portal names the tax
    of a budget organisation's money too. 720.00 and 270.00 are two customers."""
    rows = [
        raw("20261001090000", Decimal(n), None, tin=tin, name=name, receipt=f"26{tin}")
        for n, tin, name in (("720", "1506112521", "MƏKTƏB"), ("270", "1309629671", "XƏSTƏXANA"))
    ]
    tax = {"taxCodeInfo": {"code": "114117", "description": "Büdcə təşkilatları üzrə ƏDV"}}
    ops = [parse_operation({**r, **tax}, OWN_TIN) for r in rows]
    assert [(g.key, g.amount) for g in groups(ledger, firm, ops)] == [
        ("1506112521|in", 72000),
        ("1309629671|in", 27000),
    ]
    assert ops[0].tax_name == ""
