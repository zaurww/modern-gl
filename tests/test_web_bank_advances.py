"""Advances in the browser (D78): a payment before the e-qaimə is an advance, «Зачесть
авансы» sets it against the e-qaimə that came later. Kapital AZN on 51 has 5 000.00 from
01.08. By hand:
  02.08  1 000.00 out to Alfa, typed on 60.1 — nothing is owed yet: all of it an advance,
         60.2 Alfa Dt 1 000.00; Kapital 4 000.00
  05.08  Alfa's e-qaimə: MT…01 600.00 and MT…02 700.00 (Dt 26 Ct 60.1)
  the plan on 31.08: the advance 1 000.00 → MT…01 600.00, MT…02 400.00
  offset: MT…01 paid, 60.1 Alfa owes 300.00 (MT…02); 60.2 Alfa 0.00; Kapital still 4 000.00
"""

from __future__ import annotations

import json

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.advances import add_advance_accounts
from tests.helpers.web import get

A, B = "MT260800000001", "MT260800000002"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def firm(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    apply_chart_template(ledger, cid, "1c77", "ru")
    add_advance_accounts(ledger, cid)
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "80")}
    kapital = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current")
    parties = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, parties, "Альфа")
    beta = ledger.add_subconto_value(cid, parties, "Бета")
    owner = ledger.add_subconto_value(cid, parties, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(
        cid, "2026-08-01", [PostingInput(acc["51"], acc["80"], "5000", [kapital], [owner])]
    )
    ledger.post_new(
        cid,
        "2026-08-05",
        [
            PostingInput(acc["26"], acc["60.1"], "600", [cost], [alfa], invoice=A),
            PostingInput(acc["26"], acc["60.1"], "700", [cost], [alfa], invoice=B),
        ],
    )
    conn.close()
    ids = {"alfa": alfa, "beta": beta, "kapital": f"{acc['51']}-{kapital}", "60.1": acc["60.1"]}
    return data, ids


@pytest.fixture
def site(firm):
    companies = Companies(Workspace(firm[0]))
    yield Site(companies, writable=True)
    companies.close()


def save(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def unpaid(site, firm):
    ids = firm[1]
    query = f"counterparty={ids['alfa']}&account={ids['60.1']}&date=2026-08-31"
    items = get(site, f"/api/c/Firm/bank/{ids['kapital']}/invoices?{query}")["items"]
    return {i["label"]: i["amount"] for i in items}


def closing(site, firm):
    address = f"/api/c/Firm/bank/{firm[1]['kapital']}/statement?from=2026-08-01&to=2026-08-31"
    return get(site, address)["statement"]["closing"]


def card(site, firm, code):
    """Dt − Kt of Alfa on the account at the end of August."""
    address = f"/api/c/Firm/card?account={code}&from=2026-08-01&to=2026-08-31"
    return get(site, f"{address}&subconto=[{firm[1]['alfa']}]")["card"]["closing_balance"]


def owed_60_1(site, firm):
    return card(site, firm, "60.1")


@pytest.fixture
def paid_ahead(site, firm):
    ids = firm[1]
    line = {
        "date": "2026-08-02",
        "counterparty": ids["alfa"],
        "account": ids["60.1"],
        "out": "1000",
    }
    assert save(site, f"bank/{ids['kapital']}/line", line)[0] == 200


def test_a_payment_before_the_e_qaime_is_an_advance(site, firm, paid_ahead):
    assert closing(site, firm) == "4000.00"
    # what is left to pay counts the advance, oldest first (D206): 1 300.00 − 1 000.00
    assert unpaid(site, firm) == {B: "300.00"}
    assert (card(site, firm, "60.2"), owed_60_1(site, firm)) == ("1000.00", "-1300.00")


def test_the_advance_is_set_against_the_e_qaime_oldest_first(site, firm, paid_ahead):
    ask = {"counterparty": firm[1]["alfa"], "date": "2026-08-31"}
    status, plan = save(site, "bank/advances/check", ask)
    assert status == 200
    assert plan == {
        "offsets": [
            {
                "account": "Авансы выданные",  # by name, not number (D276)
                "amount": "1000.00",
                "parts": [{"invoice": A, "amount": "600.00"}, {"invoice": B, "amount": "400.00"}],
            }
        ],
        "can": True,
    }
    assert owed_60_1(site, firm) == "-1300.00"  # a look writes nothing
    status, done = save(site, "bank/advances", ask)
    assert (status, done["message"]) == (200, "Авансы зачтены")
    # 60.1 Alfa owes 300.00 — MT…02; the advance on 60.2 is used up
    assert owed_60_1(site, firm) == "-300.00"
    assert card(site, firm, "60.2") == "0.00"
    assert unpaid(site, firm) == {B: "300.00"}  # the advance used up does not pay again
    assert closing(site, firm) == "4000.00"  # the payment and its statement as they were
    # nothing is left to offset
    assert save(site, "bank/advances/check", ask)[1] == {"offsets": [], "can": False}
    status, said = save(site, "bank/advances", ask)
    assert (status, said["error"]) == (400, "нечего зачитывать")


def test_no_advance_nothing_to_offset(site, firm, paid_ahead):
    ask = {"counterparty": firm[1]["beta"], "date": "2026-08-31"}
    assert save(site, "bank/advances/check", ask) == (200, {"offsets": [], "can": False})
    # before the e-qaimə came: the advance is there, nothing to set it against
    early = {"counterparty": firm[1]["alfa"], "date": "2026-08-03"}
    plan = save(site, "bank/advances/check", early)[1]
    assert (plan["offsets"][0]["amount"], plan["offsets"][0]["parts"], plan["can"]) == (
        "1000.00",
        [],
        False,
    )
    assert save(site, "bank/advances/check", {"counterparty": "x", "date": "2026-08-31"})[0] == 400
    assert save(site, "bank/advances/check", {**early, "date": "31.08"})[0] == 400
