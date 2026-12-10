"""A draft of a statement answered on its line (2026-12-10, the newcomer's walk). Kapital AZN
on 51, opening 5 000.00; we owe Alfa by two e-qaimə: MT…01 600.00 and MT…02 400.00. The
bank's file of 03.08 brings its fee — posted by the import, no person saw it — and two
lines that name no e-qaimə, both left drafts:
  1001  −700.00 to Alfa      → «разложено по старым»: MT…01 600.00 + MT…02 100.00
  1002  +2 000.00 from Gamma → «долга нет — аванс?»
  1003  −1.00 the bank's fee → posted: Kapital 5 000 − 1 = 4 999.00
Hand-calculated, each from 4 999.00:
  «Аванс — провести» on 1002: Kapital 4 999 + 2 000 = 6 999.00
  1001 answered «MT…02 400.00 + MT…01 300.00» and posted: Kapital 4 999 − 700 = 4 299.00;
  Alfa still owes MT…01 600 − 300 = 300.00, MT…02 is paid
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
    ids = {"company": cid, "alfa": alfa, "kapital": f"{acc['51']}-{kapital}", "60.1": acc["60.1"]}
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


def part(firm, invoice, amount):
    return {
        "account": firm[1]["60.1"],
        "bank": None,
        "analytics": None,
        "invoice": invoice,
        "amount": amount,
        "memo": "",
    }


def unpaid(site, firm):
    ids = firm[1]
    query = f"counterparty={ids['alfa']}&account={ids['60.1']}&date=2026-08-31"
    items = get(site, f"/api/c/Firm/bank/{ids['kapital']}/invoices?{query}")["items"]
    return {i["label"]: i["amount"] for i in items}


def test_a_draft_offers_its_answers(site, firm):
    closing, found = lines(site, firm)
    assert closing == "4999.00"  # the fee; the drafts move nothing
    paid, came = found["700.00"], found["2000.00"]
    assert paid["note"] == "в назначении нет e-qaimə — разложено по старым"
    assert paid["answer"] == {"post": "Провести", "invoices": True}
    assert came["note"] == "в назначении нет e-qaimə и долга нет — аванс?"
    assert came["answer"] == {"post": "Аванс — провести", "invoices": True}


def test_a_page_that_only_reads_offers_nothing(firm):
    companies = Companies(Workspace(firm[0]))
    try:
        _, found = lines(Site(companies), firm)
    finally:
        companies.close()
    assert {x["answer"] for x in found.values()} == {None}


def test_the_advance_is_posted_as_it_is(site, firm):
    _, found = lines(site, firm)
    body = {"action": "post", "numbers": [found["2000.00"]["number"]]}
    status, said = save(site, f"bank/{firm[1]['kapital']}/marked", body)
    assert (status, said["message"]) == (200, "Проведено: 1")
    closing, found = lines(site, firm)
    came = found["2000.00"]
    # the line stands before the fee in the day: 5 000 + 2 000, then − 1
    assert (closing, came["balance"]) == ("6999.00", "7000.00")
    assert (came["answer"], came["checked"], came["note"]) == (None, True, "")


def test_the_e_qaime_chosen_and_the_draft_is_posted(site, firm):
    _, found = lines(site, firm)
    number = found["700.00"]["number"]
    body = {"number": number, "post": True, "parts": [part(firm, B, "400"), part(firm, A, "300")]}
    status, said = save(site, f"bank/{firm[1]['kapital']}/split", body)
    assert (status, said) == (200, {"done": True, "message": ""})
    closing, found = lines(site, firm)
    paid = found["700.00"]
    # the line stands before the fee in the day: 5 000 − 700, then − 1
    assert (closing, paid["balance"]) == ("4299.00", "4300.00")
    # a person answered: seen, the import's question is gone
    assert (paid["answer"], paid["checked"], paid["note"]) == (None, True, "")
    assert unpaid(site, firm) == {A: "300.00"}  # 600 − 300; MT…02 is paid


def test_a_draft_the_books_refuse_keeps_the_answer_and_says_why(site, firm):
    conn = connect(firm[0] / "Firm.gl")
    Ledger(conn).set_closed_through(firm[1]["company"], "2026-08-31")
    conn.close()
    _, found = lines(site, firm)
    number = found["700.00"]["number"]
    body = {"number": number, "post": True, "parts": [part(firm, B, "400"), part(firm, A, "300")]}
    status, said = save(site, f"bank/{firm[1]['kapital']}/split", body)
    assert status == 200, said
    assert said["message"].startswith("Части сохранены, строка осталась черновиком: ")
    closing, found = lines(site, firm)
    assert (closing, found["700.00"]["balance"]) == ("4999.00", None)
    shown = get(site, f"/api/c/Firm/bank/{firm[1]['kapital']}/parts?number={number}")
    assert [(p["invoice"], p["amount"]) for p in shown["parts"]] == [(B, "400.00"), (A, "300.00")]


def test_a_line_the_import_posted_is_said_checked(site, firm):
    _, found = lines(site, firm)
    fee = found["1.00"]
    assert (fee["balance"], fee["checked"], fee["answer"]) == ("4999.00", False, None)
    body = {"action": "checked", "numbers": [fee["number"]]}
    status, said = save(site, f"bank/{firm[1]['kapital']}/marked", body)
    assert (status, said) == (200, {"message": "Проверено: 1"})
    closing, found = lines(site, firm)
    assert (closing, found["1.00"]["checked"]) == ("4999.00", True)
