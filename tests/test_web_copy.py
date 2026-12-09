"""Copying a document in the browser (D-new-web-doc-actions): a new form with its lines —
accounts, elements, amounts, memo — dated today; a module's document or the opening
balances are not copied here. The golden example: №2 — Dt 201 / Ct 531 A 1 200.00."""

from datetime import date

import pytest

from modern_gl.i18n import set_language
from tests.helpers.web import get, payment, save


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


def copy(site, number):
    return get(site, f"/api/c/Alfa/doc/new?copy={number}")["form"]


def test_a_posted_document_is_copied_into_a_new_form(site):
    form = copy(site, 2)
    assert (form["number"], form["date"]) == (None, date.today().isoformat())
    [line] = form["lines"]
    assert line["debit"]["account"]["short"] == "201"
    assert line["credit"]["account"]["short"] == "531"
    assert line["credit"]["subconto"][0]["label"] == "Поставщик A"
    assert line["amount"] == "1200.00"


def test_a_copy_saved_is_a_new_document(site):
    status, saved = save(site, {**payment(site), "action": "draft"})
    assert status == 200, saved
    form = copy(site, saved["number"])
    assert form["memo"] == "Оплата B"
    status, again = save(site, {**payment(site), "action": "post"})
    assert status == 200 and again["number"] != saved["number"]


def test_no_such_document_is_said(site):
    reply = site.answer("/api/c/Alfa/doc/new?copy=999")
    assert reply.status == 404
