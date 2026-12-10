"""«Курсы валют» in the browser. A company with USD and EUR and no rate yet; the Central
Bank (here — a fake) gives USD 1.7000 and EUR 1.9500 every day but Sunday 04.10.2026.
Hand-calculated: 01.10–05.10 is five days, the bank has rates of four → «за 4 дн.»;
the Sunday stays to load; a rate typed by hand for it — USD 1.7100 — is the latest of USD.
"""

from __future__ import annotations

import json

import pytest

from modern_gl.application.currencies import list_currencies
from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.cbar import RatesUnavailableError
from modern_gl.infrastructure.db import connect
from modern_gl.web.bank import rates
from modern_gl.web.site import Site
from tests.helpers.web import get

PERIOD = "from=2026-10-01&to=2026-10-05"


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
    apply_chart_template(ledger, cid, "1c77", "ru")
    for c in list_currencies(conn, cid):  # the template's other currencies — hidden
        ledger.set_currency_active(cid, c.id, c.code in ("USD", "EUR"))
    ids = {code: ledger.currency_id(cid, code) for code in ("USD", "EUR")}
    conn.close()
    return data, ids


@pytest.fixture
def asked(monkeypatch):
    """The days the fake Central Bank was asked for."""
    days = []

    def fetch(day):
        days.append(day.isoformat())
        if day.isoformat() == "2026-10-04":
            raise RatesUnavailableError("ЦБА: нет курсов на 04.10.2026 (404)")
        return {"USD": (1_700_000, 1), "EUR": (1_950_000, 1), "GBP": (2_200_000, 1)}

    monkeypatch.setattr(rates, "FETCH", fetch)
    return days


@pytest.fixture
def site(folder):
    companies = Companies(Workspace(folder[0]))
    yield Site(companies, writable=True)
    companies.close()


def post(site, path, body):
    reply = site.save(f"/api/c/Firm/{path}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def shown(site):
    page = get(site, f"/api/c/Firm/bank/rates?{PERIOD}")
    return page, {c["code"]: (c["rate"], c["date"], c["source"]) for c in page["currencies"]}


def test_no_rate_yet_and_five_days_to_load(site, asked):
    page, found = shown(site)
    assert found == {"EUR": ("", "", ""), "USD": ("", "", "")}
    assert (page["toLoad"], page["needed"]) == (5, 0)
    assert asked == []  # the page asks the bank for nothing


def test_the_period_is_loaded_and_a_day_without_rates_is_skipped(site, asked):
    status, said = post(site, "bank/rates", {"from": "2026-10-01", "to": "2026-10-05"})
    assert (status, said["loaded"], said["message"]) == (200, 4, "Загружены курсы ЦБА за 4 дн.")
    assert len(asked) == 5
    page, found = shown(site)
    assert found == {
        "EUR": ("1.9500", "2026-10-05", "ЦБА (cbar.az)"),
        "USD": ("1.7000", "2026-10-05", "ЦБА (cbar.az)"),
    }
    assert page["toLoad"] == 1  # the Sunday
    asked.clear()
    post(site, "bank/rates", {"from": "2026-10-01", "to": "2026-10-03"})
    assert asked == []  # every day of it is known: the bank is not asked again


def test_the_days_a_file_lacks_are_loaded_by_name(site, asked):
    status, said = post(site, "bank/rates", {"days": ["2026-10-02", "2026-10-02", "2026-10-01"]})
    assert (status, said["loaded"]) == (200, 2)
    assert asked == ["2026-10-01", "2026-10-02"]


def test_a_rate_typed_by_hand(site, folder, asked):
    usd = folder[1]["USD"]
    status, said = post(
        site, "bank/rates/set", {"currency": usd, "date": "2026-10-04", "rate": "1,71"}
    )
    assert (status, said["message"]) == (200, "Курс на 04.10.2026 записан")
    assert shown(site)[1]["USD"] == ("1.7100", "2026-10-04", "вручную")
    status, said = post(site, "bank/rates/set", {"currency": usd, "date": "2026-10-04", "rate": ""})
    assert (status, said["error"]) == (400, "Впишите курс")
    status, said = post(
        site, "bank/rates/set", {"currency": usd, "date": "2026-10-04", "rate": "0"}
    )
    assert status == 400


def test_no_connection_is_said_once(site, monkeypatch):
    calls = []

    def fetch(day):
        calls.append(day)
        raise RatesUnavailableError("Не удалось связаться с сайтом ЦБА (cbar.az): timeout")

    monkeypatch.setattr(rates, "FETCH", fetch)
    status, said = post(site, "bank/rates", {"from": "2026-10-01", "to": "2026-10-05"})
    assert status == 400 and "cbar.az" in said["error"]
    assert len(calls) == 1
    assert shown(site)[0]["toLoad"] == 5


def test_a_period_too_long_or_backwards_is_refused(site, asked):
    status, said = post(site, "bank/rates", {"from": "2025-01-01", "to": "2026-10-05"})
    assert (status, said["error"]) == (400, "Слишком длинный период: не больше 366 дней")
    status, said = post(site, "bank/rates", {"from": "2026-10-05", "to": "2026-10-01"})
    assert (status, said["error"]) == (400, "начало периода позже конца")
    assert asked == []
