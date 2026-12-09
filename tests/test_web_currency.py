"""The browser's form with currency and quantity (D-new-web-currency): the manat amount of
a currency line is counted on the server — at the rate typed, or the document day's; the
quantity of a counted account is passed on. Figures by hand:
USD on 2026-03-01 — 1.7000: 1 000.00 USD = 1 700.00; at 1.6995 — 1 699.50;
333.33 USD × 1.7 = 566.661 → 566.66. Three chairs on 01 for 450.00.
"""

import json

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.domain.currency import CURRENCY_ONLY
from modern_gl.i18n import set_language
from modern_gl.infrastructure.db import connect
from modern_gl.web.server import Site
from tests.helpers.web import account, get, journal, save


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
    usd = ledger.currency_id(cid, "USD")  # a new company has it
    ledger.set_rate(cid, usd, "2026-03-01", 1_700_000)
    ledger.add_account(cid, "52", "Валютный счёт", account_class="asset", currency=CURRENCY_ONLY)
    objects = ledger.add_subconto_kind(cid, "objects", "Объекты", per_line=True)
    ledger.add_subconto_value(cid, objects, "Стул")
    ledger.add_account(cid, "01", "Основные средства", account_class="asset", subconto=[objects])
    conn.close()
    companies = Companies(Workspace(web_folder))
    yield Site(companies, writable=True)
    companies.close()


def check(site, body):
    reply = site.save("/api/c/Alfa/doc/check", json.dumps(body).encode())
    assert reply.status == 200, reply.body
    return json.loads(reply.body)


def usd(site):
    [found] = get(site, "/api/c/Alfa/choices?what=currency&q=usd")["items"]
    return found


def in_dollars(site, **line):
    return {
        "date": "2026-03-05",
        "memo": "Взнос",
        "lines": [
            {
                "debit": account(site, "52")["id"],
                "debit_subconto": [],
                "credit": account(site, "301")["id"],
                "credit_subconto": [],
                "amount": "",
                "memo": "",
                "currency": usd(site)["id"],
                "currency_amount": "1000",
                **line,
            }
        ],
    }


def chairs(site, **line):
    kind = account(site, "01")["subconto"][0]["kind"]
    [chair] = get(site, f"/api/c/Alfa/choices?what=value&kind={kind}&q=стул")["items"]
    supplier = account(site, "531")["subconto"][0]["kind"]
    found = get(site, f"/api/c/Alfa/choices?what=value&kind={supplier}&q=b")["items"]
    b = next(v["id"] for v in found if v["label"] == "Поставщик B")
    return {
        "date": "2026-03-05",
        "memo": "Стулья",
        "lines": [
            {
                "debit": account(site, "01")["id"],
                "debit_subconto": [chair["id"]],
                "credit": account(site, "531")["id"],
                "credit_subconto": [b],
                "amount": "450",
                "memo": "",
                "quantity": "3",
                **line,
            }
        ],
    }


def test_an_account_says_its_currency_and_whether_it_counts(site):
    assert (account(site, "52")["currency"], account(site, "52")["counted"]) == (1, False)
    assert (account(site, "01")["currency"], account(site, "01")["counted"]) == (0, True)
    assert (account(site, "221")["currency"], account(site, "221")["counted"]) == (0, False)
    assert usd(site)["label"] == "USD"


def test_the_manat_amount_is_counted_at_the_day_rate(site):
    answer = check(site, in_dollars(site))
    assert answer["ok"] is True, answer
    assert answer["lines"] == [{"amount": "1700.00", "rate": "1.7000"}]
    assert answer["postings"][0]["amount"] == "1 700.00"


def test_a_typed_rate_and_a_rounded_amount(site):
    answer = check(site, in_dollars(site, rate="1,6995"))
    assert answer["lines"] == [{"amount": "1699.50", "rate": "1.6995"}]
    answer = check(site, in_dollars(site, currency_amount="333.33"))
    assert answer["lines"][0]["amount"] == "566.66"


def test_a_typed_manat_amount_is_kept(site):
    answer = check(site, in_dollars(site, amount="1650"))
    assert answer["ok"] is True
    assert answer["postings"][0]["amount"] == "1 650.00"
    assert answer["lines"] == [{"amount": None, "rate": "1.7000"}]


@pytest.mark.parametrize(
    ("line", "cell"),
    [
        ({"currency_amount": ""}, "currency_amount"),
        ({"currency_amount": "abc"}, "currency_amount"),
        ({"rate": "-1"}, "rate"),
        ({"currency": None, "amount": "1700"}, "currency"),  # 52: in currency only
    ],
)
def test_what_is_wrong_with_the_currency_is_said_at_its_cell(site, line, cell):
    answer = check(site, in_dollars(site, **line))
    assert (answer["ok"], answer["line"], answer["cell"]) == (False, 1, cell), answer


def test_no_rate_on_the_day_is_said_at_the_rate(site):
    answer = check(site, {**in_dollars(site), "date": "2026-02-27"})
    assert (answer["ok"], answer["cell"]) == (False, "rate")
    assert "USD" in answer["problem"]


def test_a_currency_draft_comes_back_to_the_form(site):
    status, answer = save(site, {**in_dollars(site), "action": "draft"})
    assert status == 200, answer
    [line] = get(site, f"/api/c/Alfa/doc/{answer['number']}")["form"]["lines"]
    assert line["currency"] == {"id": usd(site)["id"], "label": "USD"}
    assert (line["currency_amount"], line["rate"]) == ("1000.00", "")
    assert line["amount"] == ""  # at the day's rate: it follows the rate again


def test_a_draft_with_a_manat_amount_of_its_own_keeps_it(site):
    status, answer = save(site, {**in_dollars(site, amount="1650"), "action": "draft"})
    assert status == 200, answer
    [line] = get(site, f"/api/c/Alfa/doc/{answer['number']}")["form"]["lines"]
    assert line["amount"] == "1650.00"


def test_posted_in_dollars(site):
    status, answer = save(site, {**in_dollars(site), "action": "post"})
    assert status == 200, answer
    assert answer["number"] in journal(site)
    card = get(site, "/api/c/Alfa/card?account=52&from=2026-03-01&to=2026-03-31")["card"]
    assert card["closing_balance"] == "1700.00"


def test_the_quantity_is_posted_on_a_counted_account(site):
    answer = check(site, chairs(site))
    assert answer["ok"] is True, answer
    status, saved = save(site, {**chairs(site), "action": "draft"})
    assert status == 200, saved
    [line] = get(site, f"/api/c/Alfa/doc/{saved['number']}")["form"]["lines"]
    assert line["quantity"] == "3"


@pytest.mark.parametrize("quantity", ["abc", "-3"])
def test_a_wrong_quantity_is_said_at_its_cell(site, quantity):
    answer = check(site, chairs(site, quantity=quantity))
    assert (answer["ok"], answer["cell"]) == (False, "quantity"), answer
