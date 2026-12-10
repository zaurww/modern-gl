"""One line of a statement corrected where it stands (F2). Kapital AZN on 51, opening
5 000.00; the bank's file of 03.08 brings its fee — posted by the import, no person saw it
— and two lines left drafts (they move nothing); then a line is typed by hand:
  1003  −1.00 the bank's fee  → Kapital 5 000 − 1 = 4 999.00
  typed −250.00 to Alfa on 60.1 → 4 999 − 250 = 4 749.00
Hand-calculated:
  the typed line corrected: 300.00, 04.08, to Beta → 03.08 ends 4 999.00,
  03.08–04.08 ends 4 999 − 300 = 4 699.00
  the fee: its amount is the bank's — 2.00 is refused; its text changes, 4 749.00 stays
"""

from __future__ import annotations

import base64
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
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file
from tests.helpers.web import get

A, B = "MT260800000001", "MT260800000002"
DAY = "from=2026-08-03&to=2026-08-03"
LINES = [
    (
        "2026-08-03",
        "1001 / 501",
        "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
        "-700",
        "-700",
        "hesab uzre odenis",
    ),
    (
        "2026-08-03",
        "1002 / 502",
        "AZ55AIIB00000000000000000003 / QAMMA MMC / 3300000003",
        "2000",
        "2000",
        "mal ucun odenis",
    ),
    (
        "2026-08-03",
        "1003 / 501",
        "AZ96AIIB00000670130001944290 / KAPITAL / 9900003611",
        "-1",
        "-1",
        "501 saylı əməliyyat üzrə xidmət haqqı",
    ),
]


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
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "80")}
    kapital = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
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
    path = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES)
    sent = [{"name": "azn.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]
    companies = Companies(Workspace(data))
    loaded = Site(companies, writable=True).save(
        "/api/c/Firm/bank/file", json.dumps({"files": sent, "post": True}).encode()
    )
    companies.close()
    assert loaded.status == 200, loaded.body
    ids = {
        "company": cid,
        "kind": counterparty,
        "alfa": alfa,
        "kapital": f"{acc['51']}-{kapital}",
        "60.1": acc["60.1"],
    }
    return data, ids


@pytest.fixture
def site(firm):
    companies = Companies(Workspace(firm[0]))
    yield Site(companies, writable=True)
    companies.close()


def save(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def lines(site, firm):
    """The statement of 03.08: its closing balance and the lines by what the bank moved."""
    stmt = get(site, f"/api/c/Firm/bank/{firm[1]['kapital']}/statement?{DAY}")["statement"]
    return stmt["closing"], {x["out"] if x["in"] == "0.00" else x["in"]: x for x in stmt["lines"]}


def typed(site, firm):
    """250.00 to Alfa typed on 03.08; its number."""
    ids = firm[1]
    line = {
        "date": "2026-08-03",
        "from": "2026-08-03",
        "to": "2026-08-03",
        "counterparty": ids["alfa"],
        "account": ids["60.1"],
        "bank": None,
        "analytics": None,
        "invoice": "",
        "in": "",
        "out": "250",
        "memo": "аренда",
    }
    assert save(site, f"bank/{ids['kapital']}/line", line)[0] == 200
    return lines(site, firm)[1]["250.00"]["number"]


def fact(site, firm, number):
    return get(site, f"/api/c/Firm/bank/{firm[1]['kapital']}/fact?number={number}")


def change(site, firm, number, **changes):
    was = fact(site, firm, number)
    who = was["counterparty"]
    body = {
        "number": number,
        "date": was["date"],
        "memo": was["memo"],
        "counterparty": who and who["id"],
        "amount": "" if was["byBank"] else was["amount"],
        "from": "2026-08-03",
        "to": "2026-08-03",
        **changes,
    }
    return save(site, f"bank/{firm[1]['kapital']}/change", body)


def test_a_typed_line_says_what_it_is(site, firm):
    number = typed(site, firm)
    assert lines(site, firm)[0] == "4749.00"
    was = fact(site, firm, number)
    assert (was["date"], was["direction"], was["amount"]) == ("2026-08-03", "out", "250.00")
    assert (was["memo"], was["counterparty"]["label"]) == ("аренда", "Альфа")
    assert (was["byBank"], was["parts"], was["party"]) == (False, 1, True)


def test_a_typed_line_is_corrected_whole(site, firm):
    number = typed(site, firm)
    beta = save(site, "value", {"kind": firm[1]["kind"], "name": "Бета", "owner": None})[1]["id"]
    status, said = change(
        site,
        firm,
        number,
        date="2026-08-04",
        amount="300",
        memo="аренда за август",
        counterparty=beta,
    )
    assert (status, said) == (
        200,
        {"done": True, "message": f"Строка №{number} перенесена на 04.08.2026"},
    )
    assert lines(site, firm)[0] == "4999.00"  # it left 03.08
    key = firm[1]["kapital"]
    both = get(site, f"/api/c/Firm/bank/{key}/statement?from=2026-08-03&to=2026-08-04")
    stmt = both["statement"]
    assert stmt["closing"] == "4699.00"
    line = next(x for x in stmt["lines"] if x["number"] == number)
    assert (line["date"], line["out"], line["counterparty"]) == ("2026-08-04", "300.00", "Бета")
    assert (line["memo"], line["balance"]) == ("аренда за август", "4699.00")


def test_what_the_bank_said_stays(site, firm):
    _, found = lines(site, firm)
    fee = found["1.00"]
    assert fee["checked"] is False
    was = fact(site, firm, fee["number"])
    assert (was["byBank"], was["amount"]) == (True, "1.00")
    status, said = change(site, firm, fee["number"], amount="2")
    assert (status, said["error"]) == (400, "По банку 1.00 — сумма строки банка не меняется")
    status, said = change(site, firm, fee["number"], memo="комиссия за перевод")
    assert (status, said) == (200, {"done": True, "message": ""})
    closing, found = lines(site, firm)
    fee = found["1.00"]
    # a person corrected it: seen; the money is where it was
    assert (closing, fee["memo"], fee["checked"]) == ("4999.00", "комиссия за перевод", True)


def test_a_draft_corrected_stays_a_draft_with_its_question(site, firm):
    _, found = lines(site, firm)
    paid = found["700.00"]
    status, said = change(site, firm, paid["number"], memo="оплата по счёту")
    assert (status, said["message"]) == (200, "")
    closing, found = lines(site, firm)
    paid = found["700.00"]
    assert (closing, paid["balance"], paid["memo"]) == ("4999.00", None, "оплата по счёту")
    assert paid["note"] == "в назначении нет e-qaimə — разложено по старым"
    assert paid["answer"] == {"post": "Провести", "invoices": True}


def test_a_closed_period_keeps_the_line(site, firm):
    number = typed(site, firm)
    conn = connect(firm[0] / "Firm.gl")
    Ledger(conn).set_closed_through(firm[1]["company"], "2026-08-31")
    conn.close()
    status, said = change(site, firm, number, amount="300")
    assert status == 400, said
    closing, found = lines(site, firm)
    assert (closing, found["250.00"]["memo"]) == ("4749.00", "аренда")


def test_a_wrong_day_and_an_empty_amount_are_said(site, firm):
    number = typed(site, firm)
    status, said = change(site, firm, number, date="03.08.2026")
    assert (status, said["error"]) == (400, "Неверная дата")
    status, said = change(site, firm, number, amount="0")
    assert (status, said["error"]) == (400, "Впишите сумму")
    assert lines(site, firm)[0] == "4749.00"
