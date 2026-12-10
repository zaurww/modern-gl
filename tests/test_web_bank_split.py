"""A line of the bank split into parts (D283). Kapital AZN on 51 has 5 000.00;
we owe Alfa by two e-qaimə: MT…01 600.00 and MT…02 400.00 (Dt 26 Ct 60.1). Hand-calculated:
  03.08  out 1 000.00 to Alfa, 60.1, MT…01 — one line          → Kapital 4 000.00
  split: 600.00 for MT…01 + 400.00 for MT…02                    → both paid, 60.1 Alfa 0.00
  split: 600.00 + 300.00 — refused, «разница 100.00»; nothing changes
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
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "80")}
    kapital = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current")
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(
        cid,
        "2026-08-01",
        [
            PostingInput(acc["51"], acc["80"], "5000", [kapital], [owner]),
            PostingInput(acc["26"], acc["60.1"], "600", [cost], [alfa], invoice=A),
            PostingInput(acc["26"], acc["60.1"], "400", [cost], [alfa], invoice=B),
        ],
    )
    conn.close()
    return data, {"alfa": alfa, "kapital": f"{acc['51']}-{kapital}", "60.1": acc["60.1"]}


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


@pytest.fixture
def paid(site, firm):
    """The payment typed as one line for MT…01: its document's number."""
    ids = firm[1]
    line = {
        "from": "2026-08-01",
        "to": "2026-08-31",
        "date": "2026-08-03",
        "counterparty": ids["alfa"],
        "account": ids["60.1"],
        "invoice": A,
        "out": "1000",
    }
    assert save(site, f"bank/{ids['kapital']}/line", line)[0] == 200
    stmt = get(site, f"/api/c/Firm/bank/{ids['kapital']}/statement?from=2026-08-03&to=2026-08-03")
    [only] = stmt["statement"]["lines"]
    return only["number"]


def part(firm, invoice, amount):
    return {
        "account": firm[1]["60.1"],
        "bank": None,
        "analytics": None,
        "invoice": invoice,
        "amount": amount,
        "memo": "",
    }


def test_the_line_shows_its_total_and_parts(site, firm, paid):
    ids = firm[1]
    shown = get(site, f"/api/c/Firm/bank/{ids['kapital']}/parts?number={paid}")
    assert (shown["total"], shown["direction"], shown["counterparty"]["label"]) == (
        "1000.00",
        "out",
        "Альфа",
    )
    assert sum(float(p["amount"]) for p in shown["parts"]) == 1000.0
    assert shown["parts"][0]["account"]["account"] == ids["60.1"]


def test_split_pays_both_e_qaime(site, firm, paid):
    ids = firm[1]
    body = {"number": paid, "parts": [part(firm, A, "600"), part(firm, B, "400")]}
    assert save(site, f"bank/{ids['kapital']}/split", body) == (200, {"done": True})
    assert unpaid(site, firm) == {}
    shown = get(site, f"/api/c/Firm/bank/{ids['kapital']}/parts?number={paid}")
    assert [(p["invoice"], p["amount"]) for p in shown["parts"]] == [(A, "600.00"), (B, "400.00")]
    stmt = get(site, f"/api/c/Firm/bank/{ids['kapital']}/statement?from=2026-08-03&to=2026-08-03")
    [line] = stmt["statement"]["lines"]
    assert (line["number"], line["out"], line["balance"]) == (paid, "1000.00", "4000.00")


def test_parts_must_come_to_the_amount(site, firm, paid):
    ids = firm[1]
    before = unpaid(site, firm)
    body = {"number": paid, "parts": [part(firm, A, "600"), part(firm, B, "300")]}
    status, answer = save(site, f"bank/{ids['kapital']}/split", body)
    assert status == 400
    assert "100.00" in answer["error"]
    assert unpaid(site, firm) == before


def test_a_part_without_an_account_is_named(site, firm, paid):
    ids = firm[1]
    lost = {**part(firm, B, "400"), "account": None}
    body = {"number": paid, "parts": [part(firm, A, "600"), lost]}
    status, answer = save(site, f"bank/{ids['kapital']}/split", body)
    assert status == 400
    assert "Часть 2" in answer["error"]


def test_the_list_of_a_part_leaves_out_the_line_itself(site, firm, paid):
    """The typed line paid 1 000.00 for MT…01 (600.00): its 400.00 without a number pays
    MT…02 — split, the line's own money does not count: MT…02 is offered, 400.00."""
    ids = firm[1]
    query = f"counterparty={ids['alfa']}&account={ids['60.1']}&date=2026-08-31&number={paid}"
    items = get(site, f"/api/c/Firm/bank/{ids['kapital']}/invoices?{query}")["items"]
    assert {i["label"]: i["amount"] for i in items} == {B: "400.00"}
