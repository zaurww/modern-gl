"""«Банк» in the browser, reading (D268): the accounts by group, the statements of
one by days, a statement's lines — what `application.bank` reads, shown. Kapital AZN on 51,
by hand (as `test_bank_statements`):
  01.03  in  10 000.00                  → 10 000.00
  02.03  out  1 200.00, in 300.00       →  9 100.00   bank says 9 100.00: agrees
  06.03  out     50.00                  →  9 050.00   bank says 9 040.00: −10.00
  07–09.03 out 100.00 on 09.03          →  8 950.00   bank not entered
The bank's balance typed in the browser: 06.03 corrected to 9 050.00 — agrees; 01.03 (a day
with no statement yet) 10 000.00 — agrees; 06.03 emptied — not entered again.
"""

from __future__ import annotations

import json

import pytest

from modern_gl.application.ledger import Ledger, PostingInput
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.web import get

YEAR = "from=2026-01-01&to=2026-12-31"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def site(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    apply_chart_template(ledger, cid, "1c77", "ru")
    banks = ledger.subconto_kind_id(cid, "bank_account")
    azn = ledger.add_subconto_value(cid, banks, "Kapital AZN")
    usd = ledger.add_subconto_value(cid, banks, "Kapital USD")
    ledger.set_subconto_value_currency(cid, usd, ledger.currency_id(cid, "USD"))
    owner = ledger.add_subconto_value(
        cid, ledger.subconto_kind_id(cid, "counterparty"), "Учредитель"
    )
    a51, a80 = ledger.account_id(cid, "51"), ledger.account_id(cid, "80")
    for day, amount, into in [
        ("2026-03-01", "10000", True),
        ("2026-03-02", "1200", False),
        ("2026-03-02", "300", True),
        ("2026-03-06", "50", False),
        ("2026-03-09", "100", False),
    ]:
        line = (
            PostingInput(a51, a80, amount, [azn], [owner])
            if into
            else PostingInput(a80, a51, amount, [owner], [azn])
        )
        ledger.post_new(cid, day, [line], memo=f"{'приход' if into else 'расход'} {amount}")
    ledger.bank.add_bank_statement(cid, a51, azn, "2026-03-07", "2026-03-09")
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-02", "2026-03-02", 910_000)
    ledger.bank.set_bank_closing(cid, a51, azn, "2026-03-06", "2026-03-06", 904_000)
    conn.close()
    companies = Companies(Workspace(folder))
    yield Site(companies, writable=True)
    companies.close()


def accounts(site):
    return get(site, "/api/c/Firm/bank?to=2026-03-31")


def kapital(site, name="Kapital AZN"):
    return next(
        a for group in accounts(site)["groups"] for a in group["accounts"] if a["title"] == name
    )


def test_the_accounts_by_group_with_their_balance(site):
    answer = accounts(site)
    assert [g["name"] for g in answer["groups"]] == ["Расчётные счета", "Валютные счета"]
    azn = kapital(site)
    assert "code" not in azn and (azn["currency"], azn["balance"]) == ("", "8950.00")
    assert (azn["last"], azn["unchecked"], azn["differences"]) == ("2026-03-09", 2, 1)
    assert azn["checks"] == "не сходится с банком: 1  ·  остаток банка не введён — выписок: 2"
    usd = kapital(site, "Kapital USD")
    assert (usd["currency"], usd["balance"]) == ("USD", "0.00")


def test_the_statements_of_an_account_newest_first(site):
    answer = get(site, f"/api/c/Firm/bank/{kapital(site)['key']}?{YEAR}")
    assert answer["account"]["title"] == "Kapital AZN"
    rows = [
        (s["from"], s["to"], s["opening"], s["in"], s["out"], s["closing"], s["status"])
        for s in answer["statements"]
    ]
    assert rows == [
        ("2026-03-07", "2026-03-09", "9050.00", "0.00", "100.00", "8950.00", "open"),
        ("2026-03-06", "2026-03-06", "9100.00", "0.00", "50.00", "9050.00", "diff"),
        ("2026-03-02", "2026-03-02", "10000.00", "300.00", "1200.00", "9100.00", "ok"),
        ("2026-03-01", "2026-03-01", "0.00", "10000.00", "0.00", "10000.00", "open"),
    ]
    assert answer["statements"][1]["difference"] == "-10.00"
    # in words (2026-12-10): the bank says 9 040.00, the program 9 050.00
    assert answer["statements"][1]["words"] == "в банке на 10.00 меньше, чем в программе"


def test_a_statement_with_its_lines_and_running_balance(site):
    key = kapital(site)["key"]
    answer = get(site, f"/api/c/Firm/bank/{key}/statement?from=2026-03-02&to=2026-03-02")
    s = answer["statement"]
    assert (s["opening"], s["closing"], s["bank_closing"], s["status"]) == (
        "10000.00",
        "9100.00",
        "9100.00",
        "ok",
    )
    rows = [(x["memo"], x["in"], x["out"], x["balance"]) for x in s["lines"]]
    assert rows == [
        ("расход 1200", "0.00", "1200.00", "8800.00"),
        ("приход 300", "300.00", "0.00", "9100.00"),
    ]
    assert s["lines"][0]["counterparty"] == "Учредитель"
    assert answer["before"] == {"from": "2026-03-01", "to": "2026-03-01"}
    assert answer["after"] == {"from": "2026-03-06", "to": "2026-03-06"}
    assert s["lines"][0]["number"] == 2


def test_no_such_account_is_said(site):
    assert (
        site.answer("/api/c/Firm/bank/999999/statement?from=2026-03-01&to=2026-03-01").status == 404
    )


def test_every_page_has_the_usual_periods_and_the_months(site):
    """The period window of the browser (D105): the same usual periods as the program's,
    the months short in its grid and long in the field."""
    page = get(site, "/api/c/Firm/bank")
    assert [p["caption"] for p in page["presets"]] == [
        "Этот месяц",
        "Прошлый месяц",
        "Этот квартал",
        "Прошлый квартал",
        "С начала года",
        "Этот год",
        "Прошлый год",
    ]
    assert page["calendar"]["monthsShort"][0] == "Jan"
    assert page["calendar"]["months"][9] == "Октябрь"


def closing(site, day, amount):
    key = kapital(site)["key"]
    body = json.dumps({"from": day, "to": day, "amount": amount}).encode()
    reply = site.save(f"/api/c/Firm/bank/{key}/closing", body)
    shown = get(site, f"/api/c/Firm/bank/{key}/statement?from={day}&to={day}")["statement"]
    return reply.status, json.loads(reply.body), (shown["status"], shown.get("bank_closing"))


def test_the_banks_balance_typed_checks_the_statement(site):
    assert closing(site, "2026-03-06", "9 050,00") == (200, {"done": True}, ("ok", "9050.00"))
    assert closing(site, "2026-03-01", "10000") == (200, {"done": True}, ("ok", "10000.00"))
    assert kapital(site)["checks"] == "остаток банка не введён — выписок: 1"  # 07–09.03
    assert closing(site, "2026-03-06", "") == (200, {"done": True}, ("open", None))


def test_a_balance_that_is_not_a_number_or_not_a_statement_is_refused(site):
    status, said, kept = closing(site, "2026-03-06", "девять")
    assert (status, kept) == (400, ("diff", "9040.00"))
    assert "не число" in said["error"]
    key = kapital(site)["key"]
    body = json.dumps({"from": "2026-03-03", "to": "2026-03-05", "amount": "1"}).encode()
    assert site.save(f"/api/c/Firm/bank/{key}/closing", body).status == 400  # no such statement
