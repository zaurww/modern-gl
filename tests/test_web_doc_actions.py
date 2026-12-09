"""Unposting, editing in place and deleting a document in the browser (D-new-web-doc-actions):
one `Ledger` scenario each, with the reason kept in the journal of actions. Figures —
the golden example: «Банк 1» (221) at the end of March is 7 000.00 (10 000 − 1 000 to A
− 2 000 moved to «Банк 2» in №5 on 2026-02-04).
  №5 deleted: 221 = 9 000.00.  №5 edited to 1 500: 221 = 10 000 − 1 000 − 1 500 = 7 500.00.
"""

import json

import pytest

from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from tests.helpers.web import closing, get, save


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def act(site, what, **body):
    reply = site.save(f"/api/c/Alfa/doc/{what}", json.dumps(body).encode())
    return reply.status, json.loads(reply.body)


def doc(site, number):
    return get(site, f"/api/c/Alfa/doc/{number}")


def reasons(site, action):
    conn = connect(site.companies.workspace.folder / "Alfa.gl")
    found = [
        json.loads(r["details"]).get("reason")
        for r in conn.execute(
            "SELECT details FROM audit_events WHERE entity = 'document' AND action = ?",
            (action,),
        )
    ]
    conn.close()
    return found


def test_a_posted_document_of_an_open_period_opens_in_the_form(site):
    answer = doc(site, 5)
    assert answer["document"]["status"] == "posted"
    assert answer["form"]["number"] == 5
    assert answer["actions"] == {"copy": True, "unpost": True, "delete": True}


def test_unposted_it_is_a_draft_and_the_money_comes_back(site):
    status, answer = act(site, "unpost", number=5, reason="перепутал банк")
    assert status == 200, answer
    assert doc(site, 5)["document"]["status"] == "draft"
    assert doc(site, 5)["actions"]["unpost"] is False
    assert closing(site, "221") == "9000.00"
    assert "перепутал банк" in reasons(site, "unpost")


def test_deleted_its_postings_leave_the_reports(site):
    status, answer = act(site, "delete", number=5, reason="дубль")
    assert status == 200, answer
    assert closing(site, "221") == "9000.00"
    assert site.answer("/api/c/Alfa/doc/5").status == 404
    assert "дубль" in reasons(site, "delete")


def test_edited_in_place_it_keeps_its_number_and_stays_posted(site):
    form = doc(site, 5)["form"]
    [line] = form["lines"]
    side = lambda s: [v and v["id"] for v in s["subconto"]]  # noqa: E731
    body = {
        "number": 5,
        "date": form["date"],
        "memo": form["memo"],
        "action": "post",
        "lines": [
            {
                "debit": line["debit"]["account"]["id"],
                "debit_subconto": side(line["debit"]),
                "credit": line["credit"]["account"]["id"],
                "credit_subconto": side(line["credit"]),
                "amount": "1500",
                "memo": line["memo"],
            }
        ],
    }
    status, answer = save(site, body)
    assert (status, answer) == (200, {"number": 5})
    assert doc(site, 5)["document"]["status"] == "posted"
    assert closing(site, "221") == "7500.00"


def test_a_posted_document_is_not_put_back_as_a_draft_by_the_form(site):
    form = doc(site, 5)["form"]
    status, answer = save(site, {**form, "action": "draft", "lines": []})
    assert status == 400, answer


def test_what_is_not_there_is_said(site):
    status, answer = act(site, "unpost", number=999)
    assert status == 404, answer
    status, answer = act(site, "delete", number="5")
    assert status == 400, answer
