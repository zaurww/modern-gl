"""«Настройки банка» in the browser (D62, D184, D282). Kapital AZN on 51, opening 5 000.00;
the bank's file of 03.08 brings its fee 1.00 — posted by the import to the fee account the
chart has — and two drafts. Hand-calculated:
  the fee account named 44: the fee of 1.00 stays where it went — «на другом счёте: 1»;
  moved: Dt 44 1.00 instead of the former account; Kapital stays 5 000 − 1 = 4 999.00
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
    acc = {c: ledger.account_id(cid, c) for c in ("26", "44", "51", "60.1", "80")}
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
        "44": acc["44"],
        "26": acc["26"],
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


def osv(firm, code):
    """The debit turnover of an account in August, minor units."""
    conn = connect(firm[0] / "Firm.gl")
    try:
        row = conn.execute(
            "SELECT COALESCE(SUM(p.amount), 0) AS dt FROM postings p "
            "JOIN accounts a ON a.id = p.debit_account_id WHERE a.code = ?",
            (code,),
        ).fetchone()
        return row["dt"]
    finally:
        conn.close()


def roles(site):
    page = get(site, "/api/c/Firm/bank/settings")
    return page, {r["role"]: r["account"] and r["account"]["id"] for r in page["roles"]}


def test_the_settings_say_the_accounts_by_name(site, firm):
    page, _ = roles(site)
    assert [r["role"] for r in page["roles"]] == [
        "bank_fee",
        "advance_paid",
        "advance_received",
        "unidentified",
    ]
    assert page["roles"][0]["label"] == "Счёт комиссии банка"
    assert page["kinds"] == [] and page["feesElsewhere"] == 0


def test_the_fee_account_is_named_and_old_fees_are_moved(site, firm):
    ids = firm[1]
    assert osv(firm, "44") == 0
    _, chosen = roles(site)
    status, said = save(site, "bank/settings", {"roles": {**chosen, "bank_fee": ids["44"]}})
    assert (status, said["message"], said["feesElsewhere"]) == (200, "Настройки банка сохранены", 1)
    assert osv(firm, "44") == 0  # nothing moved yet
    _, chosen = roles(site)
    assert chosen["bank_fee"] == ids["44"]
    status, said = save(site, "bank/settings", {"roles": chosen, "moveFees": True})
    assert (status, said["feesElsewhere"]) == (200, 0)
    assert said["message"] == "Настройки банка сохранены. Комиссий перенесено: 1"
    assert osv(firm, "44") == 100  # Dt 44 1.00
    assert lines(site, firm)[0] == "4999.00"  # the bank's money is where it was


def test_a_kind_of_the_companys_own_gets_its_account(site, firm):
    ids = firm[1]
    made = save(site, "bank/types", {"nature": "supplier", "name": "İcarə", "account": None})[1]
    kind = int(made["kind"][1:])
    page, chosen = roles(site)
    assert page["kinds"] == [{"id": kind, "label": "Поставщик · İcarə", "account": None}]
    status, _ = save(site, "bank/settings", {"roles": chosen, "kinds": {str(kind): ids["26"]}})
    assert status == 200
    assert roles(site)[0]["kinds"][0]["account"]["id"] == ids["26"]


def test_a_wrong_role_or_a_group_is_refused(site, firm):
    _, chosen = roles(site)
    status, said = save(site, "bank/settings", {"roles": {"sales": firm[1]["44"]}})
    assert status == 400, said
    assert roles(site)[1] == chosen


def test_without_write_there_are_no_settings(firm):
    companies = Companies(Workspace(firm[0]))
    try:
        reply = Site(companies).answer("/api/c/Firm/bank/settings")
        assert reply.status != 200
    finally:
        companies.close()
