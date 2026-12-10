"""A new bank account in the browser (D78): a company made from the template has no bank
account yet; the form asks the kind, the IBAN, the currency — the GL account follows the
kind (by type, not by code), never typed."""

import json

import pytest

from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.web import get

KAPITAL_IBAN = "AZ12AIIB38070019441234567890"  # Kapital Bank's code: AIIB


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def fresh(tmp_path):
    folder = tmp_path / "data"
    Workspace(folder).create("Yeni MMC", tax_id="1234567891")
    companies = Companies(Workspace(folder))
    yield Site(companies, writable=True), folder / "Yeni MMC.gl"
    companies.close()


def add(site, body):
    reply = site.save("/api/c/Yeni/bank/new", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def accounts(file):
    conn = connect(file)
    try:
        return conn.execute(
            "SELECT v.name, a.code, d.kind, d.iban, c.code AS currency "
            "FROM bank_account_details d JOIN accounts a ON a.id = d.account_id "
            "JOIN subconto_values v ON v.id = d.value_id "
            "LEFT JOIN currencies c ON c.id = v.currency_id ORDER BY v.id"
        ).fetchall()
    finally:
        conn.close()


def usd(site):
    form = get(site, "/api/c/Yeni/bank")["newAccount"]
    return next(c["id"] for c in form["currencies"] if c["code"] == "USD")


def test_a_new_company_has_no_account_and_the_form_is_offered(fresh):
    site, _ = fresh
    page = get(site, "/api/c/Yeni/bank")
    assert page["groups"] == []
    kinds = [k["kind"] for k in page["newAccount"]["kinds"]]
    assert kinds == ["current", "currency", "vat_deposit", "card"]


def test_the_vat_deposit_goes_on_54_without_an_iban(fresh):
    site, file = fresh
    status, made = add(site, {"kind": "vat_deposit", "iban": "AZ00XXXX", "name": ""})
    assert status == 200, made
    assert [tuple(r) for r in accounts(file)] == [("ƏDV depozit", "54", "vat_deposit", "", None)]
    page = get(site, "/api/c/Yeni/bank")
    deposit = page["groups"][0]["accounts"][0]
    assert deposit["key"] == made["key"]
    assert get(site, f"/api/c/Yeni/bank/{made['key']}/portal")["account"]["title"] == "ƏDV depozit"


def test_a_manat_account_is_named_by_the_bank_of_its_iban(fresh):
    site, file = fresh
    status, _ = add(site, {"kind": "current", "iban": KAPITAL_IBAN, "currency": "", "name": ""})
    assert status == 200
    (row,) = accounts(file)
    assert (row["code"], row["kind"], row["iban"], row["currency"]) == (
        "51",
        "current",
        KAPITAL_IBAN,
        None,
    )
    assert row["name"].endswith(" AZN")


def test_a_currency_account_goes_on_52_with_its_currency(fresh):
    site, file = fresh
    body = {"kind": "currency", "iban": "", "currency": usd(site), "name": "Paşa USD"}
    status, made = add(site, body)
    assert status == 200, made
    assert [tuple(r) for r in accounts(file)] == [("Paşa USD", "52", "currency", "", "USD")]


def test_the_treasurys_iban_makes_the_vat_deposit(fresh):
    site, file = fresh
    iban = "AZ41CTRE00000000000000014001"
    status, _ = add(site, {"kind": "current", "iban": iban, "name": ""})
    assert status == 200
    assert accounts(file)[0]["kind"] == "vat_deposit" and accounts(file)[0]["code"] == "54"


def test_an_unknown_bank_needs_a_name(fresh):
    site, file = fresh
    status, answer = add(site, {"kind": "current", "iban": "", "name": " "})
    assert status == 400 and "название" in answer["error"]
    assert accounts(file) == []


def test_without_write_there_is_no_form(tmp_path):
    folder = tmp_path / "data"
    Workspace(folder).create("Yeni MMC")
    companies = Companies(Workspace(folder))
    try:
        assert "newAccount" not in get(Site(companies), "/api/c/Yeni/bank")
    finally:
        companies.close()
