"""«As the last time» and the recent elements in the browser's form (D-new2). The golden
example: 2026-01-10 Dt 201 Ct 531 (A) 1 200; 01-15 Dt 531 (A) Ct 221 1 000; 02-03 Dt 201
Ct 531 (B) 500. Then the form posts 2026-03-05 Dt 531 (B) Ct 221 300 «Оплата B»."""

import pytest

from modern_gl.i18n import set_language
from tests.helpers.web import account, get, payment, save, supplier_b


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def last(site, side, code, values):
    acc = account(site, code)["id"]
    return get(site, f"/api/c/Alfa/last?side={side}&account={acc}&subconto={values}")


def supplier_a(site):
    kind = account(site, "531")["subconto"][0]["kind"]
    found = get(site, f"/api/c/Alfa/choices?what=value&kind={kind}&q=a")["items"]
    return next(v["id"] for v in found if v["label"] == "Поставщик A")


def recent_first(site):
    kind = account(site, "531")["subconto"][0]["kind"]
    acc = account(site, "531")["id"]
    query = f"what=value&kind={kind}&account={acc}&pos=1&q="
    return [v["label"] for v in get(site, f"/api/c/Alfa/choices?{query}")["items"]]


def test_a_side_brings_the_other_side_of_its_last_posting(site):
    a = supplier_a(site)
    answer = last(site, "debit", "531", f"[{a}]")
    assert answer["found"] is True
    assert answer["other"]["account"]["short"] == "221"  # 01-15: Dt 531 (A) Ct 221
    answer = last(site, "credit", "531", f"[{supplier_b(site)}]")
    assert answer["other"]["account"]["short"] == "201"  # 02-03: Dt 201 Ct 531 (B)


def test_none_before_the_first_such_posting_then_the_form_s_own(site):
    b = supplier_b(site)
    assert last(site, "debit", "531", f"[{b}]") == {"found": False}  # B never paid yet
    assert save(site, payment(site, action="post"))[0] == 200
    answer = last(site, "debit", "531", f"[{b}]")
    assert answer["other"]["account"]["short"] == "221"
    assert answer["memo"] == "Оплата B"


def test_the_elements_the_account_had_lately_come_first(site):
    assert recent_first(site) == ["Поставщик B", "Поставщик A"]  # 02-03 B after 01-15 A
    body = payment(site, action="post")
    body["lines"][0]["debit_subconto"] = [supplier_a(site)]
    assert save(site, body)[0] == 200
    assert recent_first(site) == ["Поставщик A", "Поставщик B"]


@pytest.mark.parametrize(
    "query", ["side=both&account=1", "side=debit&account=x", 'side=debit&account=1&subconto=["x"]']
)
def test_a_wrong_question_is_said(site, query):
    assert site.answer(f"/api/c/Alfa/last?{query}").status == 400
