"""Entering a journal document in the browser (D-new, a trial): `modern-gl-web --write`.

Figures — the golden example of conftest: in February 531 «Поставщик B» closes at Ct 500
(Ct 500 on 02-03), 221 «Банк 1» at Dt 7 000. A payment of 300 to B on 2026-03-05,
Dt 531 (B) Ct 221: B closes March at Ct 500 − 300 = Ct 200, 221 at Dt 6 700.
"""

import http.client
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

import pytest

from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.i18n import set_language
from modern_gl.web.server import JSON, Site, make_handler

MARCH = "from=2026-03-01&to=2026-03-31"


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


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
    return next(a for a in found if a["short"] == code)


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


def test_the_lists_offer_accounts_with_their_subconto_and_the_elements(site):
    assert account(site, "531")["subconto"][0]["name"] == "Контрагенты"
    assert account(site, "221")["subconto"] == []
    assert all(
        a["short"] != "22" for a in get(site, "/api/c/Alfa/choices?what=account&q=2")["items"]
    )
    assert supplier_b(site)


def test_a_new_document_is_posted_with_the_hand_calculated_effect(site):
    status, answer = save(site, payment(site, action="post"))
    assert status == 200
    assert journal(site) == [answer["number"]]
    assert closing(site, "531", supplier_b(site)) == "-200.00"
    assert closing(site, "221") == "6700.00"
    assert get(site, f"/api/c/Alfa/doc/{answer['number']}")["form"] is None  # posted


def test_a_draft_is_saved_then_edited_and_posted(site):
    status, answer = save(site, payment(site, action="draft"))
    assert status == 200
    number = answer["number"]
    assert closing(site, "221") == "7000.00"  # a draft moves nothing
    form = get(site, f"/api/c/Alfa/doc/{number}")["form"]
    assert form["lines"][0]["amount"] == "300.00"
    assert form["lines"][0]["debit"]["subconto"][0]["label"] == "Поставщик B"
    body = payment(site, action="post", number=number)
    body["lines"][0]["amount"] = "250.00"
    assert save(site, body)[0] == 200
    assert journal(site) == [number]
    assert closing(site, "221") == "6750.00"


def test_a_document_that_does_not_post_leaves_nothing(site):
    body = payment(site, action="post")
    body["lines"][0]["debit_subconto"] = []  # 531 needs its counterparty
    status, answer = save(site, body)
    assert status == 400
    assert answer["error"]
    assert journal(site) == []


@pytest.mark.parametrize(
    "change",
    [
        {"date": "31.02.2026"},
        {"lines": []},
        {"lines": [{"debit": "531", "credit": 1, "amount": "1"}]},
        {"lines": [{"debit": 1, "credit": 2, "amount": "1", "debit_subconto": ["x"]}]},
        {"number": "7"},
    ],
)
def test_wrong_form_data_is_explained(site, change):
    status, answer = save(site, {**payment(site, action="post"), **change})
    assert status == 400
    assert answer["error"]
    assert journal(site) == []


def test_a_posted_document_cannot_be_changed_from_the_form(site):
    number = save(site, payment(site, action="post"))[1]["number"]
    assert save(site, payment(site, action="post", number=number))[0] == 400


def test_without_write_nothing_is_written(web_folder):
    companies = Companies(Workspace(web_folder))
    try:
        reply = Site(companies).save("/api/c/Alfa/doc", b"{}")
        assert reply.status == 403
        assert Site(companies).answer("/api/c/Alfa/doc/new").status == 404
    finally:
        companies.close()


@pytest.fixture
def port(site):
    reader = ThreadPoolExecutor(max_workers=1)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(site, reader))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()
    reader.submit(site.companies.close).result()
    reader.shutdown()


def post(port, origin, kind="application/json"):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(
        "POST",
        "/api/c/Alfa/doc",
        body=b"{}",
        headers={"Host": f"127.0.0.1:{port}", "Origin": origin, "Content-Type": kind},
    )
    response = conn.getresponse()
    response.read()
    conn.close()
    return response.status


def test_only_the_form_of_this_site_may_write(port):
    """Another site's page can post a form, not JSON, and from its own origin."""
    assert post(port, "http://evil.example") == 403
    assert post(port, f"http://127.0.0.1:{port}", "text/plain") == 403
    assert post(port, f"http://127.0.0.1:{port}") == 400  # it reaches the form: no lines
