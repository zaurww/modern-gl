"""The bank's block of «Коды привязки счетов» in the browser (D294; before — «Настройки
банка», D62, D184, D282). Kapital AZN on 51, opening 5 000.00;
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


def block(site):
    """The bank's block, and the account of each rule by its key."""
    page = get(site, "/api/c/Firm/bindings")
    [bank] = [b for b in page["blocks"] if b["section"] == "bank"]
    rows = [r for g in bank["groups"] for r in g["rows"]]
    return bank, {r["key"]: r["account"] and r["account"]["id"] for r in rows}


def test_the_block_says_the_rules_by_name(site, firm):
    bank, _ = block(site)
    assert bank["title"] == "Банк и касса"
    assert [g["title"] for g in bank["groups"]] == [
        "По виду операции",
        "По группе контрагентов",
        "Налоги — по коду бюджета",
        "Свои виды операций",
        "Счета, которые банк называет вашими",
        "По словам назначения",
    ]
    by_kind = bank["groups"][0]["rows"]
    assert [(r["key"], r["state"]) for r in by_kind] == [
        ("kind:supplier", "auto"),
        ("kind:customer", "auto"),
        ("kind:salary", "auto"),
        ("kind:tax", "ask"),  # which tax — only the user knows
        ("role:bank_fee", "set"),  # the chart's template names it
        ("role:advance_paid", "auto"),
        ("role:advance_received", "auto"),
        ("role:unidentified", "set"),  # the load made the account and keeps it
    ]
    # no rule yet: the cell says the account the program takes by itself
    supplier = by_kind[0]
    assert (supplier["label"], supplier["account"]) == ("Поставщик", None)
    assert supplier["nothing"] == "Расчёты с поставщиками и подрядчиками"
    assert by_kind[4]["label"] == "Комиссия банка"
    assert all(g["rows"] == [] for g in bank["groups"][1:])
    assert bank["offer"] is None


def test_the_fee_account_is_named_and_old_fees_are_moved(site, firm):
    """The fee of 1.00 was posted by the load where the last fee went; the company names
    44: the one operation is said to stand elsewhere, and moved when asked — Dt 44 1.00."""
    ids = firm[1]
    assert osv(firm, "44") == 0
    status, said = save(site, "bindings/bank", {"rows": {"role:bank_fee": ids["44"]}})
    assert (status, said["message"]) == (200, "Сохранено")
    text = "Уже загруженные операции открытого периода стоят не там, где говорят правила: 1."
    assert said["offer"]["text"] == text
    assert osv(firm, "44") == 0  # nothing moved yet
    bank, chosen = block(site)
    assert chosen["role:bank_fee"] == ids["44"] and bank["offer"]["text"] == text
    fee = next(r for r in bank["groups"][0]["rows"] if r["key"] == "role:bank_fee")
    assert fee["state"] == "set"
    status, said = save(site, "bindings/bank", {"rows": {}, "action": said["offer"]["action"]})
    assert (status, said["offer"]) == (200, None)
    assert said["message"] == "Операций перенесено: 1"
    assert osv(firm, "44") == 100  # Dt 44 1.00
    assert lines(site, firm)[0] == "4999.00"  # the bank's money is where it was


def test_a_kind_and_a_budget_code_get_their_accounts(site, firm):
    ids = firm[1]
    rows = {"kind:supplier": ids["60.1"], "tax:4121211": ids["26"]}
    assert save(site, "bindings/bank", {"rows": rows})[0] == 200
    bank, chosen = block(site)
    assert (chosen["kind:supplier"], chosen["tax:4121211"]) == (ids["60.1"], ids["26"])
    [tax] = bank["groups"][2]["rows"]
    assert (tax["label"], tax["nothing"]) == ("4121211", "— спросить при загрузке —")
    assert save(site, "bindings/bank", {"rows": {"tax:4121211": None}})[0] == 200
    assert block(site)[0]["groups"][2]["rows"] == []


def test_a_kind_of_the_companys_own_gets_its_account(site, firm):
    ids = firm[1]
    made = save(site, "bank/types", {"nature": "supplier", "name": "İcarə", "account": None})[1]
    kind = int(made["kind"][1:])
    bank, _ = block(site)
    [own] = bank["groups"][3]["rows"]
    assert (own["key"], own["label"], own["account"]) == (f"own:{kind}", "Поставщик · İcarə", None)
    assert save(site, "bindings/bank", {"rows": {f"own:{kind}": ids["26"]}})[0] == 200
    assert block(site)[1][f"own:{kind}"] == ids["26"]


def test_a_wrong_key_or_another_section_is_refused(site, firm):
    _, chosen = block(site)
    for path, rows in (
        ("bindings/bank", {"role:sales": firm[1]["44"]}),
        ("bindings/bank", {"what:x": firm[1]["44"]}),
        ("bindings/osv", {"role:bank_fee": firm[1]["44"]}),
    ):
        status, said = save(site, path, {"rows": rows})
        assert status == 400, said
    assert block(site)[1] == chosen


def test_without_write_the_rules_are_read_and_not_saved(firm):
    companies = Companies(Workspace(firm[0]))
    try:
        site = Site(companies)
        assert get(site, "/api/c/Firm/bindings")["blocks"][0]["section"] == "bank"
        reply = site.save("/api/c/Firm/bindings/bank", json.dumps({"rows": {}}).encode())
        assert reply.status != 200
    finally:
        companies.close()
