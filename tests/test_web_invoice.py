"""E-qaimə numbers in the browser's form (D-new-web-invoice): a line on a settlement names
its e-qaimə, a blank companion line of the same supplier takes the number (one typed is
enough), the number is written as the portal does; a payment's cell offers the supplier's
e-qaimə still to pay. Figures by hand — a purchase from «Поставщик B» on 2026-03-05:
  Дт 201 / Кт 531 B 1 000.00 «mt 2410 123», Дт 721 / Кт 531 B 180.00 (no number typed):
  both on MT2410123, owed 1 180.00; paid 500 on it — 680.00 still to pay.
"""

import json

import pytest

from modern_gl.i18n import set_language
from tests.helpers.web import account, get, save, supplier_b


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def line(site, debit, credit, amount, invoice="", debit_sc=(), credit_sc=()):
    return {
        "debit": account(site, debit)["id"],
        "debit_subconto": list(debit_sc),
        "credit": account(site, credit)["id"],
        "credit_subconto": list(credit_sc),
        "amount": amount,
        "memo": "",
        "invoice": invoice,
    }


def purchase(site, second_invoice=""):
    b = supplier_b(site)
    return {
        "date": "2026-03-05",
        "memo": "Покупка у B",
        "lines": [
            line(site, "201", "531", "1000", "mt 2410 123", credit_sc=[b]),
            line(site, "721", "531", "180", second_invoice, credit_sc=[b]),
        ],
    }


def check(site, body):
    reply = site.save("/api/c/Alfa/doc/check", json.dumps(body).encode())
    assert reply.status == 200, reply.body
    return json.loads(reply.body)


def test_an_account_says_whether_its_lines_name_an_e_qaime(site):
    assert account(site, "531")["invoice"] is True  # the counterparty directory
    assert account(site, "201")["invoice"] is False


def test_one_number_typed_is_the_companion_lines_too(site):
    answer = check(site, purchase(site))
    assert answer["ok"] is True, answer
    assert [x and x.get("invoice") for x in answer["lines"]] == [None, "MT2410123"]


def test_posted_both_lines_keep_the_number_as_the_portal_writes_it(site):
    status, saved = save(site, {**purchase(site), "action": "draft"})
    assert status == 200, saved
    form = get(site, f"/api/c/Alfa/doc/{saved['number']}")["form"]
    assert [x["invoice"] for x in form["lines"]] == ["MT2410123", "MT2410123"]


def test_two_numbers_on_one_settlement_stay_each_its_own(site):
    answer = check(site, purchase(site, "MT2410999"))
    assert answer["lines"] == [None, None]


def test_a_number_on_a_line_without_a_settlement_is_not_kept(site):
    body = {**purchase(site), "lines": [line(site, "201", "221", "50", "MT1")]}
    status, saved = save(site, {**body, "action": "draft"})
    assert status == 200, saved
    [only] = get(site, f"/api/c/Alfa/doc/{saved['number']}")["form"]["lines"]
    assert only["invoice"] == ""


def test_a_too_long_number_is_said_at_its_cell(site):
    body = purchase(site)
    body["lines"][0]["invoice"] = "X" * 60
    answer = check(site, body)
    assert (answer["ok"], answer["line"], answer["cell"]) == (False, 1, "invoice"), answer


def unpaid(site, day):
    query = (
        f"what=invoice&side=debit&account={account(site, '531')['id']}"
        f"&subconto=[{supplier_b(site)}]&date={day}&q="
    )
    return get(site, f"/api/c/Alfa/choices?{query}")["items"]


def test_a_payment_offers_the_e_qaime_still_to_pay(site):
    assert save(site, {**purchase(site), "action": "post"})[0] == 200
    [found] = unpaid(site, "2026-03-10")
    assert (found["label"], found["owed"]) == ("MT2410123", "1180.00")
    b = supplier_b(site)
    payment = {
        "date": "2026-03-10",
        "memo": "Оплата",
        "lines": [line(site, "531", "221", "500", "MT2410123", debit_sc=[b])],
    }
    assert save(site, {**payment, "action": "post"})[0] == 200
    [left] = unpaid(site, "2026-03-11")
    assert left["owed"] == "680.00"
    assert unpaid(site, "2026-03-04") == []  # not yet bought
