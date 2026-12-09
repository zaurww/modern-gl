"""«ƏDV depozit с портала» in the browser (D272): the token the etaxes-ext extension hands
the page comes with the request, is taken only for the company's VÖEN (D113), never kept;
the check writes nothing, the load posts what was ticked. The portal of
tests/helpers/vat_deposit.py (01–03.10.2026, hand-calculated there): Beta's 594.00 →
62.1 by two e-qaimə (Beta added by its VÖEN), Alfa's 12.44 → 60.1, the budget's 940.00 →
68.2, Beta from its bank 90.00 → 62.1 — posted; the company's own 200.00 — a draft (which
account, by hand); the rejected 50.00 is not there. The portal 1 000.00, the books 0.00."""

from __future__ import annotations

import json

import pytest

from modern_gl.application.bank import BankPlace
from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.infrastructure.etaxes import EtaxesClient
from modern_gl.web.bank import portal
from modern_gl.web.site import Site
from tests.helpers.eqaime import fake_token
from tests.helpers.vat_deposit import OWN_TIN, PORTAL, FakeDepositPortal, as_json
from tests.helpers.web import get

PERIOD = {"from": "2026-10-01", "to": "2026-10-03"}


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
    acc55 = ledger.account_id(cid, "55")
    ledger.set_account_type(cid, acc55, "vat_deposit")
    deposit = ledger.bank.add_bank_account(cid, "ƏDV depozit", acc55, "vat_deposit")
    alfa = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "counterparty"), "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    conn.close()
    return (
        data,
        f"{acc55}-{deposit}",
        BankPlace(acc55, deposit, "ƏDV depozit", "55", None, "", "vat_deposit"),
    )


@pytest.fixture
def token():
    return fake_token(OWN_TIN)


@pytest.fixture
def site(folder, token, monkeypatch):
    fake = FakeDepositPortal(as_json(PORTAL), token=token)
    monkeypatch.setattr(portal, "EtaxesClient", lambda t: EtaxesClient(t, send=fake))
    companies = Companies(Workspace(folder[0]))
    yield Site(companies, writable=True)
    companies.close()


def post(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def documents(folder) -> int:
    conn = connect(folder[0] / "Firm.gl")
    try:
        return conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    finally:
        conn.close()


def by_reference(answer):
    return {row["reference"]: row for row in answer["rows"]}


def test_the_page_says_nothing_was_loaded_yet(site, folder):
    page = get(site, f"/api/c/Firm/bank/{folder[1]}/portal")
    assert page["loaded"] == "С портала в этот счёт ещё ничего не загружалось."
    assert page["again"] is False
    assert page["period"]["to"] >= page["period"]["from"]


def test_the_check_says_what_each_operation_becomes_and_writes_nothing(site, folder, token):
    before = documents(folder)
    status, seen = post(site, f"bank/{folder[1]}/portal/check", {**PERIOD, "token": token})
    assert status == 200, seen
    rows = by_reference(seen)
    assert rows["2619000000000001"]["becomes"] == (
        "62.1 · MT260411000001 540.00; 62.1 · MT260812000002 54.00"
    )
    assert rows["2619000000000002"]["becomes"] == "60.1 · MT261011000003"
    assert rows["2619000000000003"]["becomes"].startswith("68.2")
    assert rows["2619000000000001"]["state"] == "новая — будет проведена"  # Beta by VÖEN
    assert rows["id20261003100000"]["state"] == "новая — будет проведена"
    own = rows["id20261003110000"]  # from the company's own bank: which account — by hand
    assert (own["state"], own["tone"]) == ("черновик: строка 1: не указан счёт", "amber")
    assert "2619000000000004" not in rows  # rejected
    assert seen["balances"].startswith("На портале сейчас 1 000.00 ₼, в программе 0.00 ₼")
    assert seen["canWrite"] is True
    assert documents(folder) == before
    assert token not in json.dumps(seen)  # the token is never said back


def test_a_token_of_another_firm_is_refused(site, folder):
    other = fake_token("1999999999", name="BAŞQA MMC")
    status, seen = post(site, f"bank/{folder[1]}/portal/check", {**PERIOD, "token": other})
    assert status == 400
    assert "BAŞQA MMC" in seen["error"] and OWN_TIN in seen["error"]


def test_no_token_or_an_old_one_says_how_to_sign_in(site, folder):
    status, seen = post(site, f"bank/{folder[1]}/portal/check", PERIOD)
    assert status == 400 and "E-Taxes Reporter" in seen["error"]
    old = fake_token(OWN_TIN, lifetime=-10)
    status, seen = post(site, f"bank/{folder[1]}/portal/check", {**PERIOD, "token": old})
    assert status == 400 and "устарел" in seen["error"]


def test_the_load_posts_and_loading_again_adds_nothing(site, folder, token):
    before = documents(folder)
    status, done = post(site, f"bank/{folder[1]}/portal", {**PERIOD, "token": token})
    assert status == 200, done
    assert done["written"] is True and done["canWrite"] is False
    added = documents(folder) - before
    assert added == 5  # four posted, one draft
    page = get(site, f"/api/c/Firm/bank/{folder[1]}/portal")
    assert page["loaded"].startswith("Уже загружено с портала: 01.10–03.10.2026")
    status, again = post(site, f"bank/{folder[1]}/portal", {**PERIOD, "token": token})
    assert status == 200 and documents(folder) - before == added
    assert all(r["state"].startswith("уже есть") for r in again["rows"])


def test_only_the_ticked_are_loaded(site, folder, token):
    before = documents(folder)
    body = {**PERIOD, "token": token, "take": ["2619000000000002"]}
    status, done = post(site, f"bank/{folder[1]}/portal", body)
    assert status == 200, done
    assert documents(folder) - before == 1


def test_not_a_deposit_account_is_refused(site, folder, token):
    conn = connect(folder[0] / "Firm.gl")
    ledger = Ledger(conn)
    cid = conn.execute("SELECT id FROM companies").fetchone()[0]
    acc51 = ledger.account_id(cid, "51")
    bank = ledger.bank.add_bank_account(cid, "Kapital", acc51, "current")
    conn.close()
    status, seen = post(site, f"bank/{acc51}-{bank}/portal/check", {**PERIOD, "token": token})
    assert status == 400 and "депозит" in seen["error"]
