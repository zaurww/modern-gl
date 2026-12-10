"""A line of a bank's file split before it is loaded, and the split offered (D283). Kapital
AZN on 51, 5 000.00; we owe Alfa by e-qaimə MT…01 600.00 (01.08), MT…02 400.00 (02.08),
MT…03 250.00 (03.08). The file: 05.08 −650.00 to Alfa, no e-qaimə named. Hand-calculated:
  the import lays it out by the oldest: MT…01 600.00 + MT…02 50.00 (a draft)
  offered — exact: MT…02 400.00 + MT…03 250.00 = 650.00 (600 + 400, 600 + 250 do not fit)
  loaded with it: MT…01 600.00 still unpaid, the others paid
  a split of 400.00 + 200.00: the check says «разница 50.00», the load refuses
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

A, B, C = "MT260800000001", "MT260800000002", "MT260800000003"
LINES = [
    (
        "2026-08-05",
        "1001 / 501",
        "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001",
        "-650",
        "-650",
        "mallarin deyeri",
    ),
]


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def folder(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "80")}
    azn = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(cid, "2026-08-01", [PostingInput(acc["51"], acc["80"], "5000", [azn], [owner])])
    for day, number, amount in (("01", A, "600"), ("02", B, "400"), ("03", C, "250")):
        ledger.post_new(
            cid,
            f"2026-08-{day}",
            [PostingInput(acc["26"], acc["60.1"], amount, [cost], [alfa], invoice=number)],
        )
    conn.close()
    return data, {"key": f"{acc['51']}-{azn}", "alfa": alfa, "60.1": acc["60.1"]}


@pytest.fixture
def site(folder):
    companies = Companies(Workspace(folder[0]))
    yield Site(companies, writable=True)
    companies.close()


@pytest.fixture
def sent(tmp_path):
    path = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES)
    return [{"name": "azn.xlsx", "data": base64.b64encode(path.read_bytes()).decode()}]


def post(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def row_of(answer):
    [row] = [r for r in answer["rows"] if r["reference"] == "1001"]
    return row


def unpaid(site, folder):
    ids = folder[1]
    query = f"counterparty={ids['alfa']}&account={ids['60.1']}&date=2026-08-31"
    items = get(site, f"/api/c/Firm/bank/{ids['key']}/invoices?{query}")["items"]
    return {i["label"]: i["amount"] for i in items}


def parts(folder, *pairs):
    return [
        {
            "account": folder[1]["60.1"],
            "bank": None,
            "analytics": None,
            "invoice": n,
            "amount": a,
            "memo": "",
        }
        for n, a in pairs
    ]


def test_the_check_offers_the_oldest_e_qaime_that_fit(site, sent):
    status, seen = post(site, "bank/file/check", {"files": sent})
    assert status == 200, seen
    row = row_of(seen)
    offer = row["offer"]
    assert [(p["invoice"], p["amount"]) for p in offer["parts"]] == [(B, "400.00"), (C, "250.00")]
    assert offer["text"] == f"650.00 — это 2 e-qaimə: {B} 400.00 + {C} 250.00"
    assert [p["amount"] for p in row["split"]["parts"]] == ["600.00", "50.00"]  # the oldest
    assert row["split"]["total"] == "650.00"
    assert row["split"]["counterparty"]["label"] == "Альфа"
    assert row["splitBy"] is False


def test_the_line_loaded_as_split(site, folder, sent):
    splits = {"1001": parts(folder, (B, "400"), (C, "250"))}
    _, seen = post(site, "bank/file/check", {"files": sent, "splits": splits})
    row = row_of(seen)
    assert (row["splitBy"], "offer" in row) == (True, False)
    assert [p["invoice"] for p in row["split"]["parts"]] == [B, C]
    status, done = post(site, "bank/file", {"files": sent, "splits": splits, "post": True})
    assert status == 200, done
    assert row_of(done)["state"] == "проведена"
    assert unpaid(site, folder) == {A: "600.00"}


def test_a_split_that_does_not_fit(site, folder, sent):
    splits = {"1001": parts(folder, (B, "400"), (C, "200"))}
    _, seen = post(site, "bank/file/check", {"files": sent, "splits": splits})
    assert "разница 50.00" in row_of(seen)["state"]
    status, answer = post(site, "bank/file", {"files": sent, "splits": splits, "post": True})
    assert status == 400
    assert "разница 50.00" in answer["error"]
