"""The browser's form asks whether a document would post, and what (D-new-web-form): posting
itself, rolled back. Figures — the golden example of conftest, as `test_web_entry`: a
payment of 300 to «Поставщик B», Dt 531 (B) Ct 221 on 2026-03-05.
"""

import json

import pytest

from modern_gl.application.workspace import Workspace
from modern_gl.assistant.companies import Companies
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import set_language
from modern_gl.web.server import Site
from tests.helpers.web import closing, journal, payment, save


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def check(site, body):
    reply = site.save("/api/c/Alfa/doc/check", json.dumps(body).encode())
    assert reply.status == 200, reply.body
    return json.loads(reply.body)


def test_a_document_that_would_post_shows_its_postings_and_writes_nothing(site):
    answer = check(site, payment(site))
    assert answer["ok"] is True
    [posting] = answer["postings"]
    assert posting["debit"]["account"] == "531"
    assert posting["debit"]["subconto"] == ["Поставщик B"]
    assert posting["credit"]["account"] == "221"
    assert posting["amount"] == "300.00"
    assert journal(site) == []
    assert closing(site, "221") == "7000.00"  # February's Dt 7 000, nothing moved


def two_lines(site, second):
    body = payment(site)
    line = {**body["lines"][0], "amount": "100", **second}
    return {**body, "lines": [body["lines"][0], line]}


@pytest.mark.parametrize(
    ("second", "cell"),
    [
        ({"debit_subconto": []}, "debit_sc1"),  # 531 needs its counterparty
        ({"amount": "abc"}, "amount"),
        ({"amount": ""}, "amount"),
        ({"amount": "-5"}, "amount"),
        ({"credit": None}, "credit"),
    ],
)
def test_what_would_not_post_is_said_at_its_line_and_cell(site, second, cell):
    answer = check(site, two_lines(site, second))
    assert (answer["ok"], answer["line"], answer["cell"]) == (False, 2, cell)
    assert answer["problem"].startswith("строка 2")
    assert journal(site) == []


def test_a_refused_save_says_the_cell_too(site):
    status, answer = save(site, {**two_lines(site, {"debit_subconto": []}), "action": "post"})
    assert status == 400
    assert (answer["line"], answer["cell"]) == (2, "debit_sc1")


def test_a_validation_error_keeps_where_it_is():
    error = ValidationError("x", line=3, cell="amount")
    assert (str(error), error.line, error.cell) == ("x", 3, "amount")
    assert ValidationError("y").line is None


def test_check_is_part_of_writing_only(web_folder):
    companies = Companies(Workspace(web_folder))
    try:
        assert Site(companies).save("/api/c/Alfa/doc/check", b"{}").status == 403
    finally:
        companies.close()
