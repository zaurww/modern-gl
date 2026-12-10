"""The company of the browser's tests (tests/test_web*.py): the golden example of conftest
in a folder, «Alfa MMC» in the file Alfa.gl."""

import json

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.infrastructure.db import connect
from modern_gl.web.site import JSON, Site
from tests.conftest import build_demo

MARCH = "from=2026-03-01&to=2026-03-31"


@pytest.fixture
def web_folder(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    conn = connect(data / "Alfa.gl")
    build_demo(Ledger(conn), "Alfa MMC")
    conn.close()
    return data


@pytest.fixture
def site(web_folder):
    companies = Companies(Workspace(web_folder))
    yield Site(companies, writable=True)
    companies.close()


def get(site, target):
    reply = site.answer(target)
    assert (reply.status, reply.kind) == (200, JSON), reply.body
    return json.loads(reply.body)


def save(site, body):
    reply = site.save("/api/c/Alfa/doc", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def account(site, code):
    found = get(site, f"/api/c/Alfa/choices?what=account&q={code}")["items"]
    return next(a for a in found if a["code"] == code)


def supplier_b(site):
    kind = account(site, "531")["subconto"][0]["kind"]
    found = get(site, f"/api/c/Alfa/choices?what=value&kind={kind}&q=b")["items"]
    return next(v["id"] for v in found if v["label"] == "Поставщик B")


def payment(site, **extra):
    line = {
        "debit": account(site, "531")["id"],
        "debit_subconto": [supplier_b(site)],
        "credit": account(site, "221")["id"],
        "credit_subconto": [],
        "amount": "300,00",
        "memo": "",
    }
    return {"date": "2026-03-05", "memo": "Оплата B", "lines": [line], **extra}


def closing(site, code, subconto=""):
    query = f"&subconto=[{subconto}]" if subconto else ""
    return get(site, f"/api/c/Alfa/card?account={code}&{MARCH}{query}")["card"]["closing_balance"]


def journal(site):
    return [d["number"] for d in get(site, f"/api/c/Alfa/journal?{MARCH}")["documents"]]


def account_names(file) -> dict[str, str]:
    """The names of a company file's accounts by code: a page of the bank says an account
    by its name, never its number (D276)."""
    conn = connect(file)
    try:
        return {r["code"]: r["name"] for r in conn.execute("SELECT code, name FROM accounts")}
    finally:
        conn.close()
