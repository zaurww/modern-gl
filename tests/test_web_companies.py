"""«Все компании» and the company's card in the browser: a new company with its VÖEN, the
VÖEN of a company that has none — what the tax portal's pages need (D113, D273)."""

import json

import pytest

from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.domain.company import STOCK_ONLY
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import Site
from tests.helpers.web import get

TIN = "1234567891"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def post(site, target, body):
    reply = site.save(target, json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def company_row(folder, file):
    conn = connect(folder / file)
    try:
        return conn.execute("SELECT name, tax_id, mode FROM companies").fetchone()
    finally:
        conn.close()


def test_the_list_says_the_companies_and_that_one_can_be_added(site):
    found = get(site, "/api/companies")
    assert found["companies"] == [{"name": "Alfa MMC", "page": "osv"}]
    assert found["writable"] is True
    assert found["labels"]["newCompany"] == "Новая компания"
    assert site.answer("/companies").status == 200  # React draws it


def test_a_new_company_is_made_with_its_vöen(site, web_folder):
    status, made = post(site, "/api/companies", {"name": "Beta MMC", "tin": TIN, "mode": "full"})
    assert status == 200, made
    assert made == {"company": "Beta MMC", "page": "osv"}
    assert tuple(company_row(web_folder, "Beta MMC.gl")) == ("Beta MMC", TIN, "full")
    names = [c["name"] for c in get(site, "/api/companies")["companies"]]
    assert names == ["Alfa MMC", "Beta MMC"]
    assert get(site, "/api/c/Beta MMC/osv")["company"] == "Beta MMC"


def test_a_company_kept_for_stock_only(site, web_folder):
    status, _ = post(site, "/api/companies", {"name": "Anbar", "tin": "", "mode": STOCK_ONLY})
    assert status == 200
    assert tuple(company_row(web_folder, "Anbar.gl")) == ("Anbar", None, STOCK_ONLY)


@pytest.mark.parametrize(
    ("body", "said"),
    [
        ({"name": " ", "tin": ""}, "не может быть пустым"),
        ({"name": "alfa mmc", "tin": ""}, "уже есть"),
        ({"name": "Gamma", "tin": "12345"}, "10 цифр"),
    ],
)
def test_a_wrong_new_company_is_refused_and_nothing_is_made(site, web_folder, body, said):
    before = sorted(
        p.name for p in web_folder.glob("*.gl*") if not p.name.endswith(("-wal", "-shm"))
    )
    status, answer = post(site, "/api/companies", body)
    assert status == 400 and said in answer["error"]
    assert (
        sorted(p.name for p in web_folder.glob("*.gl*") if not p.name.endswith(("-wal", "-shm")))
        == before
    )


def test_without_write_no_company_is_made(web_folder):
    companies = Companies(Workspace(web_folder))
    try:
        reader = Site(companies)
        status, _ = post(reader, "/api/companies", {"name": "Beta", "tin": ""})
        assert status == 403
        assert get(reader, "/api/companies")["writable"] is False
    finally:
        companies.close()


def test_two_companies_open_on_the_list(site):
    post(site, "/api/companies", {"name": "Beta MMC", "tin": ""})
    reply = site.answer("/")
    assert (reply.status, reply.location) == (302, "/companies")


def test_the_card_says_the_name_and_the_vöen(site):
    card = get(site, "/api/c/Alfa/company")
    assert card["card"] == {"name": "Alfa MMC", "tin": "", "mode": "Полный учёт"}
    assert card["nav"][-1] == {
        "section": "company",
        "page": "company",
        "title": "Компания",
        "group": "settings",
    }


def test_the_vöen_is_set_on_the_card(site, web_folder):
    status, done = post(site, "/api/c/Alfa/company", {"name": "Alfa MMC", "tin": TIN})
    assert status == 200 and done == {"name": "Alfa MMC"}
    assert get(site, "/api/c/Alfa/company")["card"]["tin"] == TIN


def test_a_wrong_vöen_changes_neither_the_name_nor_the_vöen(site, web_folder):
    status, answer = post(site, "/api/c/Alfa/company", {"name": "Alfa Yeni", "tin": "12"})
    assert status == 400 and "10 цифр" in answer["error"]
    assert tuple(company_row(web_folder, "Alfa.gl"))[:2] == ("Alfa MMC", None)


def test_a_new_name_is_the_new_address(site):
    status, done = post(site, "/api/c/Alfa/company", {"name": "Alfa Yeni", "tin": ""})
    assert status == 200 and done == {"name": "Alfa Yeni"}
    assert get(site, "/api/c/Alfa Yeni/company")["card"]["name"] == "Alfa Yeni"
