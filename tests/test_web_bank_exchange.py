"""A conversion in a statement's line, in the browser (D307).

PAŞA Bank, September 2026 (`tests/test_bank_pasha.py`): 02.09 the dollar account gives
1 000.00 USD, the current account gets 1 697.50 ₼ — the bank's rate 1 697.50 / 1 000.00 =
1.6975. The operator sees the exchange and the other account, not account 57."""

from __future__ import annotations

import pytest

from modern_gl.application.bank.file_accounts import file_account_offers
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.assistant.companies import Companies
from modern_gl.domain.currency import parse_rate
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.kapital import OWN_TIN
from tests.helpers.pasha import HC_IBAN, USD_IBAN, pasha_file
from tests.helpers.pasha_september import HC_LINES, USD_LINES
from tests.helpers.web import get

SEPTEMBER = "from=2026-09-01&to=2026-09-30"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def lines_of(tmp_path, names: tuple[str, ...]) -> dict[str, list[dict]]:
    """The statements' lines of the exchange N…CNV0001 by account name, the files of
    `names` loaded; both accounts are made from the two files' heads first."""
    folder = tmp_path / "data"
    folder.mkdir()
    conn = connect(folder / "Firm.gl")
    ledger = Ledger(conn)
    cid = ledger.create_company("Firm")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    ledger.set_rate(cid, "USD", "2026-09-02", parse_rate("1.7"))
    hc = read_bank_file(pasha_file(tmp_path / "hc.xlsx", HC_IBAN, "AZN", "1000", HC_LINES[:1]))
    usd = read_bank_file(pasha_file(tmp_path / "usd.xlsx", USD_IBAN, "USD", "5000", USD_LINES[:1]))
    places = file_account_offers(ledger, cid, [hc, usd])
    done = ledger.bank.import_bank_files(cid, [hc], places, take=[])  # the accounts only
    files = [f for name, f in (("hc", hc), ("usd", usd)) if name in names]
    ledger.bank.import_bank_files(cid, files, done.accounts)
    keys = {p.name: f"{p.account_id}-{p.value_id}" for p in done.accounts.values()}
    conn.close()
    companies = Companies(Workspace(folder))
    try:
        site = Site(companies, writable=True)
        return {
            name: get(site, f"/api/c/Firm/bank/{key}/statement?{SEPTEMBER}")["statement"]["lines"]
            for name, key in keys.items()
        }
    finally:
        companies.close()


def test_a_conversion_says_what_was_exchanged(tmp_path):
    found = lines_of(tmp_path, ("hc", "usd"))
    words = "1 000.00 USD → 1 697.50 AZN · курс 1.6975"
    [hc] = found["PAŞA Bank AZN"]
    assert (hc["kind"], hc["counterparty"], hc["account"]) == (
        "Обмен валюты",
        "PAŞA Bank USD",
        words,
    )
    assert (hc["in"], hc["status"]) == ("1697.50", "posted")
    [usd] = found["PAŞA Bank USD"]
    assert (usd["kind"], usd["counterparty"], usd["account"]) == (
        "Обмен валюты",
        "PAŞA Bank AZN",
        words,
    )
    assert usd["out"] == "1000.00"


def test_a_side_whose_statement_is_not_loaded_is_waited_for(tmp_path):
    """Only the current account's file: its side is a draft that names what it waits for."""
    found = lines_of(tmp_path, ("hc",))
    [hc] = found["PAŞA Bank AZN"]
    assert (hc["kind"], hc["status"]) == ("Обмен валюты", "draft")
    assert hc["account"] == "1 697.50 AZN — ждёт выписку второго счёта"
    assert found["PAŞA Bank USD"] == []
