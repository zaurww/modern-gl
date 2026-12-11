"""A statement's line typed in the browser (D270), by the rules of the program's line
(`application.bank.entry_line`). Kapital AZN and PAŞA AZN on 51; Alfa owes nothing, we
owe Alfa 1 180.00 by e-qaimə MT260800000001 (Dt 26 Ct 60.1). Hand-calculated:
  03.08  out 1 000.00 to Alfa, 60.1, MT260800000001  → Kapital 4 000.00, unpaid 180.00
  04.08  out   200.00 to PAŞA AZN (a transfer, alone) → Kapital 4 800.00, PAŞA +200.00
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

AUG = "from=2026-08-01&to=2026-08-31"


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
    pasha = ledger.bank.add_bank_account(cid, "PAŞA AZN", acc["51"], "current")
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(
        cid,
        "2026-08-01",
        [
            PostingInput(acc["51"], acc["80"], "5000", [kapital], [owner]),
            PostingInput(acc["26"], acc["60.1"], "1180", [cost], [alfa], invoice="MT260800000001"),
        ],
    )
    conn.close()
    ids = {"alfa": alfa, "kapital": f"{acc['51']}-{kapital}", "pasha": f"{acc['51']}-{pasha}"}
    return data, {**ids, "51": acc["51"], "60.1": acc["60.1"], "pasha_value": pasha}


@pytest.fixture
def site(firm):
    companies = Companies(Workspace(firm[0]))
    yield Site(companies, writable=True)
    companies.close()


def post_line(site, key, **line):
    body = {"from": "2026-08-01", "to": "2026-08-31", **line}
    reply = site.save(f"/api/c/Firm/bank/{key}/line", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def statement(site, key, day):
    return get(site, f"/api/c/Firm/bank/{key}/statement?from={day}&to={day}")["statement"]


def unpaid(site, firm, day="2026-08-31"):
    ids = firm[1]
    query = f"counterparty={ids['alfa']}&account={ids['60.1']}&date={day}"
    return get(site, f"/api/c/Firm/bank/{ids['kapital']}/invoices?{query}")["items"]


def test_the_line_offers_the_accounts_and_the_other_bank(site, firm):
    ids = firm[1]
    items = get(site, f"/api/c/Firm/bank/{ids['kapital']}/accounts?q=")["items"]
    assert not [
        a for a in items if a["account"] == ids["51"] and a["bank"] is None
    ]  # alone — never
    pasha = next(a for a in items if a["bank"] == ids["pasha_value"])
    assert (pasha["id"], pasha["label"]) == (-ids["pasha_value"], "51  PAŞA AZN")
    supplier = next(a for a in items if a["account"] == ids["60.1"])
    assert (supplier["invoice"], supplier["direction"], supplier["analytics"]) == (
        True,
        "out",
        None,
    )


def test_the_unpaid_e_qaime_of_the_counterparty(site, firm):
    assert unpaid(site, firm) == [
        {"id": 0, "label": "MT260800000001", "date": "2026-08-01", "amount": "1180.00"}
    ]


def test_a_payment_typed_pays_the_e_qaime_and_is_the_last_time(site, firm):
    ids = firm[1]
    status, done = post_line(
        site,
        ids["kapital"],
        date="2026-08-03",
        counterparty=ids["alfa"],
        account=ids["60.1"],
        invoice="MT260800000001",
        out="1000",
    )
    assert (status, done) == (200, {"done": True})
    [line] = statement(site, ids["kapital"], "2026-08-03")["lines"]
    assert (line["out"], line["counterparty"], line["corr"]) == ("1000.00", "Альфа", "60.1")
    # what the person decided is seen in the statement: the kind, the account by its name
    assert line["kind"] == "Оплата поставщику"  # as the load says it (D299)
    assert line["account"] and line["account"] != "60.1"
    assert statement(site, ids["kapital"], "2026-08-03")["closing"] == "4000.00"
    assert unpaid(site, firm)[0]["amount"] == "180.00"
    last = get(site, f"/api/c/Firm/bank/{ids['kapital']}/last?counterparty={ids['alfa']}")
    assert last["last"]["account"]["account"] == ids["60.1"]


def test_a_transfer_to_the_other_bank(site, firm):
    ids = firm[1]
    line = {"date": "2026-08-04", "account": ids["51"], "bank": ids["pasha_value"], "out": "200"}
    status, _ = post_line(site, ids["kapital"], **line)
    assert status == 200
    assert statement(site, ids["kapital"], "2026-08-04")["closing"] == "4800.00"  # 5 000 − 200
    [line] = statement(site, ids["pasha"], "2026-08-04")["lines"]
    assert line["in"] == "200.00"


@pytest.mark.parametrize(
    ("line", "error"),
    [
        ({"in": "5", "out": "5"}, "Сумма — либо в приходе, либо в расходе, не в обоих"),
        ({}, "Впишите сумму"),
        ({"account": None, "out": "5"}, "Выберите счёт: куда ушли деньги или откуда пришли"),
        ({"counterparty": None, "out": "5"}, "Для счёта 60.1 нужен контрагент"),
        ({"date": "2026-09-01", "out": "5"}, "Дата — в пределах выписки"),
    ],
)
def test_what_to_fix_is_said(site, firm, line, error):
    ids = firm[1]
    base = {"date": "2026-08-03", "counterparty": ids["alfa"], "account": ids["60.1"]}
    status, answer = post_line(site, ids["kapital"], **{**base, **line})
    assert (status, answer["error"]) == (400, error)
    assert statement(site, ids["kapital"], "2026-08-03")["lines"] == []


def test_the_statement_says_how_to_type_a_line(site, firm):
    shown = get(site, f"/api/c/Firm/bank/{firm[1]['kapital']}/statement?{AUG}")
    assert shown["entry"]["counterpartyName"] == "Контрагенты"


def test_nothing_is_typed_without_writing(firm):
    companies = Companies(Workspace(firm[0]))
    try:
        site = Site(companies)
        key = firm[1]["kapital"]
        assert post_line(site, key, date="2026-08-03", out="5")[0] == 403
        assert site.answer(f"/api/c/Firm/bank/{key}/accounts?q=").status == 404
        assert "entry" not in get(site, f"/api/c/Firm/bank/{key}/statement?{AUG}")
    finally:
        companies.close()
