"""Lines pasted from Excel into the browser's form (D-new2). The golden example's chart:
531 Поставщики (Контрагенты: Поставщик A, B), 221 Банк 1, 201 Материалы, 721 Адм. расходы."""

import json

import pytest

from modern_gl.application.catalog import Catalog
from modern_gl.application.journal.pasted import read_pasted
from modern_gl.i18n import set_language


@pytest.fixture(autouse=True)
def russian():
    set_language("ru")
    yield
    set_language("az")


@pytest.fixture
def catalog(demo):
    return Catalog(demo.ledger.conn, demo.company_id)


def test_in_the_form_s_order_an_account_takes_its_subconto_cells(catalog, demo):
    [line] = read_pasted(catalog, "531\tПоставщик B\t221\t300,00\tОплата B\n")
    assert line.debit.short == "531"
    assert line.debit_sc == [demo.supplier_b, None, None]
    assert line.credit.short == "221"
    assert (line.amount, line.memo, line.errors) == ("300.00", "Оплата B", [])


def test_an_account_without_subconto_takes_no_cell(catalog):
    [line] = read_pasted(catalog, "721\t201\t1 234,50")
    assert (line.debit.short, line.credit.short, line.amount) == ("721", "201", "1234.50")


def test_by_the_header_the_columns_go_by_their_names(catalog, demo):
    text = "Кредит\tСумма\tДебет\tСубконто\r\n221\t300\t531\tПоставщик A\r\n\r\n201\t50\t721\t\r\n"
    first, second = read_pasted(catalog, text)
    assert (first.debit.short, first.credit.short) == ("531", "221")
    assert first.debit_sc[0] == demo.supplier_a
    assert first.amount == "300"
    assert (second.debit.short, second.credit.short, second.amount) == ("721", "201", "50")


def test_what_is_not_found_stays_empty_with_why(catalog):
    [line] = read_pasted(catalog, "531\tНеизвестный\t999\tabc\tx\tлишнее")
    assert line.debit.short == "531"
    assert line.debit_sc == [None, None, None]
    assert line.credit is None
    assert len(line.errors) == 4  # the element, the account, the amount, the extra cell
    assert "Неизвестный" in line.errors[0]


def test_nothing_pasted_is_no_line(catalog):
    assert read_pasted(catalog, "\n\t\n") == []


def test_the_browser_gets_the_lines_as_the_form_keeps_them(site):
    reply = site.save(
        "/api/c/Alfa/doc/paste", json.dumps({"text": "531\tПоставщик B\t221\t300"}).encode()
    )
    assert reply.status == 200
    answer = json.loads(reply.body)
    [line] = answer["lines"]
    assert line["debit"]["account"]["short"] == "531"
    assert line["debit"]["subconto"][0]["label"] == "Поставщик B"
    assert (line["credit"]["account"]["short"], line["amount"]) == ("221", "300")
    assert answer["errors"] == []
