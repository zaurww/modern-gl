"""«Проверить заново» over an account's statements (D300): the bank was loaded before the
e-qaimə. The firm and the file are `test_bank_parties`': three drafts, one of them — 118.00
to Beta — names «MT260800000007», which the books lack. The purchases come: that one is
posted by the program, two stay drafts (an advance to answer, a sender without a VÖEN)."""

from __future__ import annotations

import json

import pytest

from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.bank_parties import LINES, firm_of, purchases_of_beta
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file
from tests.helpers.web import get

AUGUST = "from=2026-08-01&to=2026-08-31"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def page_and_recheck(folder, key):
    companies = Companies(Workspace(folder))
    try:
        site = Site(companies, writable=True)
        before = get(site, f"/api/c/Firm/bank/{key}?{AUGUST}")
        reply = site.save(f"/api/c/Firm/bank/{key}/recheck", b"{}")
        assert reply.status == 200, reply.body
        after = get(site, f"/api/c/Firm/bank/{key}?{AUGUST}")
        return before, json.loads(reply.body)["message"], after
    finally:
        companies.close()


def test_the_list_says_what_waits_for_e_qaime_and_posts_it_when_they_come(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    firm = firm_of(ledger, "Firm")
    place = next(iter(firm["places"].values()))
    key = f"{place.account_id}-{place.value_id}"
    file = read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES))
    ledger.bank.import_bank_files(firm["cid"], [file], firm["places"])
    conn.close()

    before, said, after = page_and_recheck(folder, key)
    assert before["waiting"] == "Не проведено черновиков: 3. Остаток считается без них."
    assert before["lacking"].startswith("Из них 1 называют e-qaimə, которых в программе нет")
    assert said == "Нового нет: e-qaimə для этих строк ещё не загружены."
    # why they wait, each cause with how many: an advance?, an e-qaimə, nobody's money
    assert before["causes"] == [
        {"cause": "eqaime", "n": 1},
        {"cause": "advance", "n": 1},
        {"cause": "party", "n": 1},
    ]
    assert after["lacking"] == before["lacking"] and before["came"] == ""

    conn = connect(folder / "Firm.gl")
    purchases_of_beta(Ledger(conn), firm)
    conn.close()
    before, said, after = page_and_recheck(folder, key)
    assert before["lacking"] == ""  # the number is in the books now: nothing to load
    assert before["came"].startswith("E-qaimə для 1 черновиков уже в программе")
    assert said == "Проведено: 1"
    assert (after["came"], after["lacking"]) == ("", "")
    assert before["causes"][0] == {"cause": "came", "n": 1}
    assert after["causes"] == [{"cause": "spread", "n": 1}, {"cause": "party", "n": 1}]
    assert after["waiting"] == "Не проведено черновиков: 2. Остаток считается без них."
    # 03.08: 5 000.00 less the 118.00 posted; the 300.00 of the day is still a draft
    day = next(s for s in after["statements"] if s["from"] == "2026-08-03")
    assert (day["closing"], day["lines"], day["drafts"]) == ("4882.00", 1, 1)


def test_the_hint_of_a_cause_is_said_only_when_lines_wait_for_it(tmp_path):
    """No transfer waits for an own account in this file: no hint of it. The customer
    abroad names no VÖEN: the words of its purpose may say what it is (D305)."""
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    firm = firm_of(ledger, "Firm")
    place = next(iter(firm["places"].values()))
    file = read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES))
    ledger.bank.import_bank_files(firm["cid"], [file], firm["places"])
    conn.close()
    companies = Companies(Workspace(folder))
    try:
        site = Site(companies, writable=True)
        page = get(site, f"/api/c/Firm/bank/{place.account_id}-{place.value_id}/statement?{AUGUST}")
    finally:
        companies.close()
    assert list(page["hints"]) == ["party"]
    assert [x["cause"] for x in page["statement"]["lines"] if x["cause"]] == [
        "advance",
        "eqaime",
        "party",
    ]


def test_an_iban_that_is_no_bank_account_is_answered_over_its_lines(tmp_path):
    """D303, in the browser. A line of 40.00 to an IBAN the bank calls the company's own
    waits as a transfer: the hint names the IBAN; answered «it is 91.4», interest paid
    (the account keeps no subconto) — the line is posted there, the rule is in
    «Hesab bağlantı kodları»."""
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    firm = firm_of(ledger, "Firm")
    cid, place = firm["cid"], next(iter(firm["places"].values()))
    key = f"{place.account_id}-{place.value_id}"
    loan = "AZ26AIIB206600L9445348539104"
    line = ("2026-08-04", "1050 / 550", f"{loan} / Stороны выписки / {OWN_TIN}", "-40", "-40", "x")
    file = read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", [line]))
    done = ledger.bank.import_bank_files(cid, [file], firm["places"])
    target = ledger.account_id(cid, "91.4")
    conn.close()
    assert [r.reason for r in done.rows if loan in r.reason], [r.reason for r in done.rows]
    companies = Companies(Workspace(folder))
    try:
        site = Site(companies, writable=True)
        page = get(site, f"/api/c/Firm/bank/{key}/statement?{AUGUST}")
        assert page["hints"]["own"]["ibans"] == [{"iban": loan, "n": 1}]
        reply = site.save(
            f"/api/c/Firm/bank/{key}/iban", json.dumps({"iban": loan, "account": target}).encode()
        )
        assert reply.status == 200, reply.body
        assert json.loads(reply.body)["message"] == "Проведено: 1"
        after = get(site, f"/api/c/Firm/bank/{key}/statement?{AUGUST}")
        assert after["hints"] == {}
        assert after["statement"]["closing"] == "4960.00"  # 5 000.00 − 40.00
        rules = get(site, "/api/c/Firm/bindings")
    finally:
        companies.close()
    rows = [
        r for g in rules["blocks"][0]["groups"] for r in g["rows"] if r["key"] == f"iban:{loan}"
    ]
    assert [(r["label"], r["state"]) for r in rows] == [(loan, "set")]


def test_the_words_of_a_purpose_are_answered_over_the_lines(tmp_path):
    """D305, in the browser. 12.40 to a taxi that names no VÖEN waits — whose money, the
    directory does not say: the hint offers the words. «bolt» is 91.4 (the account keeps
    no subconto) — the line is posted there: 5 000.00 − 12.40 = 4 987.60; the rule is in
    «Hesab bağlantı kodları», and with its account cleared it is gone."""
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    firm = firm_of(ledger, "Firm")
    cid, place = firm["cid"], next(iter(firm["places"].values()))
    key = f"{place.account_id}-{place.value_id}"
    taxi = "AZ21NABZ01350100000000001944 / BOLT OPERATIONS OU / "
    line = ("2026-08-04", "1050 / 550", taxi, "-12.4", "-12.4", "Taxi BOLT 04.08")
    file = read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", [line]))
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    target = ledger.account_id(cid, "91.4")
    conn.close()
    companies = Companies(Workspace(folder))
    try:
        site = Site(companies, writable=True)
        page = get(site, f"/api/c/Firm/bank/{key}/statement?{AUGUST}")
        assert [x["cause"] for x in page["statement"]["lines"] if x["cause"]] == ["party"]
        assert page["hints"]["party"]["words"] is True
        short = site.save(
            f"/api/c/Firm/bank/{key}/text", json.dumps({"words": "bo", "account": target}).encode()
        )
        assert short.status == 400, short.body
        reply = site.save(
            f"/api/c/Firm/bank/{key}/text",
            json.dumps({"words": "Bolt", "account": target}).encode(),
        )
        assert reply.status == 200, reply.body
        assert json.loads(reply.body)["message"] == "Проведено: 1"
        after = get(site, f"/api/c/Firm/bank/{key}/statement?{AUGUST}")
        assert after["hints"] == {}
        assert after["statement"]["closing"] == "4987.60"
        rules = get(site, "/api/c/Firm/bindings")
        groups = rules["blocks"][0]["groups"]
        rows = [r for g in groups for r in g["rows"] if r["key"] == "text:bolt"]
        assert [(r["label"], r["state"]) for r in rows] == [("«Bolt»", "set")]
        cleared = site.save(
            "/api/c/Firm/bindings/bank", json.dumps({"rows": {"text:bolt": None}}).encode()
        )
        assert cleared.status == 200, cleared.body
        rules = get(site, "/api/c/Firm/bindings")
    finally:
        companies.close()
    assert not [
        r for g in rules["blocks"][0]["groups"] for r in g["rows"] if r["key"].startswith("text:")
    ]


def test_the_words_name_the_item_of_an_expense_account(tmp_path):
    """D306, in the browser. «bolt» is 26 with the item «Аренда» of the firm: the line of
    12.40 is posted at once — 4 987.60; the rule shows its item in «Hesab bağlantı
    kodları». A value that is no integer is refused."""
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    firm = firm_of(ledger, "Firm")
    cid, place = firm["cid"], next(iter(firm["places"].values()))
    key = f"{place.account_id}-{place.value_id}"
    taxi = "AZ21NABZ01350100000000001944 / BOLT OPERATIONS OU / "
    line = ("2026-08-04", "1050 / 550", taxi, "-12.4", "-12.4", "Taxi BOLT 04.08")
    file = read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", [line]))
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    conn.close()
    sent = {"words": "bolt", "account": firm["acc"]["26"], "value": firm["cost"]}
    companies = Companies(Workspace(folder))
    try:
        site = Site(companies, writable=True)
        bad = site.save(f"/api/c/Firm/bank/{key}/text", json.dumps(sent | {"value": "x"}).encode())
        assert bad.status == 400, bad.body
        reply = site.save(f"/api/c/Firm/bank/{key}/text", json.dumps(sent).encode())
        assert reply.status == 200, reply.body
        assert json.loads(reply.body)["message"] == "Проведено: 1"
        after = get(site, f"/api/c/Firm/bank/{key}/statement?{AUGUST}")
        assert after["statement"]["closing"] == "4987.60"
        rules = get(site, "/api/c/Firm/bindings")
    finally:
        companies.close()
    groups = rules["blocks"][0]["groups"]
    rows = [r for g in groups for r in g["rows"] if r["key"] == "text:bolt"]
    assert [(r["label"], r["hint"], r["state"]) for r in rows] == [("«bolt»", "Аренда", "set")]
