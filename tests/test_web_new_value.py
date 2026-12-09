"""A new element from a cell of the browser's form (D-new-web-new-value): a name its
directory lacks is added and put into the cell; a counterparty entered already under
another spelling (case, İ/I, «MMC») is taken, not added twice."""

import json

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.server import Site
from tests.helpers.web import account, get


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def site(web_folder):
    conn = connect(web_folder / "Alfa.gl")
    ledger = Ledger(conn)
    cid = conn.execute("SELECT id FROM companies").fetchone()["id"]
    counterparties = conn.execute(
        "SELECT id FROM subconto_kinds WHERE code = 'counterparty'"
    ).fetchone()[0]
    ledger.add_subconto_value(cid, counterparties, "Abşeron Holdinq MMC")
    ledger.add_subconto_kind(cid, "contract", "Договоры", owner_kind_id=counterparties)
    conn.close()
    companies = Companies(Workspace(web_folder))
    yield Site(companies, writable=True)
    companies.close()


def add(site, **body):
    reply = site.save("/api/c/Alfa/value", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def counterparties(site):
    return account(site, "531")["subconto"][0]["kind"]


def listed(site, kind, text, owner=""):
    query = f"what=value&kind={kind}&q={text}&owner={owner}"
    return [v["label"] for v in get(site, f"/api/c/Alfa/choices?{query}")["items"]]


def test_a_new_counterparty_is_added_and_listed(site):
    status, answer = add(site, kind=counterparties(site), name="  Kaspi   Trade ")
    assert status == 200, answer
    assert (answer["label"], answer["added"]) == ("Kaspi Trade", True)
    assert listed(site, counterparties(site), "kaspi") == ["Kaspi Trade"]


def test_one_entered_already_under_another_spelling_is_taken(site):
    [known] = get(site, f"/api/c/Alfa/choices?what=value&kind={counterparties(site)}&q=abşeron")[
        "items"
    ]
    status, answer = add(site, kind=counterparties(site), name="ABSERON holdinq mmc")
    assert status == 200, answer
    assert (answer["id"], answer["label"], answer["added"]) == (
        known["id"],
        "Abşeron Holdinq MMC",
        False,
    )
    assert listed(site, counterparties(site), "holdinq") == ["Abşeron Holdinq MMC"]


def test_a_contract_is_added_to_its_counterparty(site):
    conn = connect(site.companies.workspace.folder / "Alfa.gl")
    kind = conn.execute("SELECT id FROM subconto_kinds WHERE code = 'contract'").fetchone()[0]
    conn.close()
    b = next(
        v["id"]
        for v in get(site, f"/api/c/Alfa/choices?what=value&kind={counterparties(site)}&q=b")[
            "items"
        ]
        if v["label"] == "Поставщик B"
    )
    status, answer = add(site, kind=kind, name="№ 5 от 01.03.2026", owner=b)
    assert status == 200, answer
    assert listed(site, kind, "5", owner=b) == ["№ 5 от 01.03.2026"]


@pytest.mark.parametrize(
    "body",
    [{"name": "   "}, {"name": "X", "kind": "1"}, {"name": "X", "kind": 999999}],
)
def test_what_cannot_be_added_is_refused(site, body):
    status, answer = add(site, **{"kind": counterparties(site), **body})
    assert status in (400, 404), answer
    assert answer["error"]
