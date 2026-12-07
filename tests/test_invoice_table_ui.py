"""The table of unpaid e-qaimə under a payment's field (desktop/invoice_box.py): what the
payment agrees with is green, rows are ticked, the payment is spread over the ticked.

ALFA is owed two e-qaimə, the figures counted by hand:
  MT260300000001 of 01.03: 1 000.00 + ƏDV 180.00 = 1 180.00
  MT260300000002 of 02.03:   500.00 + ƏDV  90.00 =   590.00
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings, Qt

from modern_gl.application.bank import load_bank_operation
from modern_gl.application.invoices import open_invoices
from modern_gl.application.ledger import PostingInput
from modern_gl.desktop.bank_page import BankPage
from modern_gl.desktop.bank_page.entry import TWO
from modern_gl.desktop.invoice_box import COLUMN, NUMBER
from modern_gl.desktop.theme import P
from modern_gl.i18n import set_language
from tests.helpers.bank_ui import (
    acc,
    choose,
    invoice_table,
    key,
    shown_page,
    type_text,
    typed,
    value,
)
from tests.helpers.uniform_entry import shown

FIRST, SECOND = "MT260300000001", "MT260300000002"
NET, VAT, TOTAL = COLUMN["net"], COLUMN["vat"], COLUMN["total"]


@pytest.fixture
def session(bank_session):
    """ALFA's two e-qaimə with their ƏDV, both unpaid."""
    s = bank_session
    set_language("ru")
    ledger, cid = s.ledger, s.company_id
    alfa, contract = value(s, "ALFA MMC"), value(s, "Договор 1")
    rent = (ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда"),)
    for day, net, vat, number in (
        ("2026-03-01", "1000", "180", FIRST),
        ("2026-03-02", "500", "90", SECOND),
    ):
        supplier = (alfa, contract)
        ledger.post_new(
            cid,
            day,
            [
                PostingInput(acc(s, "26"), acc(s, "60.1"), net, rent, supplier, invoice=number),
                PostingInput(
                    acc(s, "19.4"), acc(s, "60.1"), vat, (alfa,), supplier, invoice=number
                ),
            ],
        )
    s.catalog.reload()
    return s


def payment(qtbot, session, amount: str, memo: str = ""):
    """A payment to ALFA of 05.03 with its amount and purpose known — as a line of a
    bank's file is — and the table open under «Номер e-qaimə»."""
    page = shown_page(qtbot, session)
    choose(page.sc[0], "Kapital AZN")
    typed("alfa")
    key(qtbot, Qt.Key.Key_Return)
    invoice_table(qtbot, page)
    key(qtbot, Qt.Key.Key_Escape)  # opened before the amount was typed
    type_text(page.amount, amount)
    page.memo.setText(memo)
    page.invoice._open("", everything=True)
    assert page.invoice.panel_shown()
    return page


def left(session) -> list[tuple[str, int, int]]:
    alfa = value(session, "ALFA MMC")
    unpaid = open_invoices(session.conn, session.company_id, alfa, True, "2026-03-05")
    return [(i.invoice, i.amount, i.vat) for i in unpaid]


def test_the_three_sums_of_each_e_qaime(qtbot, session):
    page = payment(qtbot, session, "777")
    assert page.invoice.shown_rows() == [
        [FIRST, "01.03.2026", "1 000.00", "180.00", "1 180.00", ""],
        [SECOND, "02.03.2026", "500.00", "90.00", "590.00", ""],
    ]
    assert page.invoice.green_cells() == {}  # 777.00 is none of the sums
    assert page.invoice.summary_text() == "Пробел — отметить · Enter — выбрать"


def test_the_number_the_purpose_names_is_green_first_and_ticked(qtbot, session):
    """500.00 paid, the purpose names the second e-qaimə: its number and its sum without
    ƏDV agree. Enter takes it; 590.00 − 500.00 = 90.00 is left, its ƏDV."""
    page = payment(qtbot, session, "500", "MT2603 00000002 nomreli e-qaime uzre odenis")
    assert [row[0] for row in page.invoice.shown_rows()] == [SECOND, FIRST]
    assert page.invoice.shown_rows()[0][5] == "в назначении"
    assert page.invoice.green_cells() == {SECOND: {NUMBER, NET}}
    assert page.invoice.ticked == [SECOND]
    assert page.invoice.summary_text() == (
        f'Отмечено: 1 · <span style="color:{P.green}">500.00</span> + ƏDV 90.00 = 590.00'
        "<br>Оплата 500.00 — сумма без ƏDV · останется ƏDV 90.00"
    )
    key(qtbot, Qt.Key.Key_Return)
    assert not page.invoice.panel_shown()
    assert (page.invoice.text(), page.amount.text()) == (SECOND, "500")
    assert page.save(post=True), page.error.text()
    assert left(session) == [(FIRST, 118_000, 18_000), (SECOND, 9_000, 9_000)]
    # the next payment, 90.00: nothing but the ƏDV is left of the second — the cell agrees
    page = payment(qtbot, session, "90")
    assert page.invoice.shown_rows()[0] == [SECOND, "02.03.2026", "", "90.00", "90.00", ""]
    assert page.invoice.green_cells() == {SECOND: {VAT}}
    page.invoice.toggle(0)
    assert page.invoice.summary_text() == (
        f'Отмечено: 1 · ƏDV <span style="color:{P.green}">90.00</span><br>Оплата 90.00 — ƏDV'
    )


def test_the_sum_the_payment_equals_is_green(qtbot, session):
    """1 180.00 is the first one in all, 90.00 the ƏDV of the second: the cell is green,
    and the only row that agrees has the cursor — Enter takes it."""
    page = payment(qtbot, session, "1180")
    assert page.invoice.green_cells() == {FIRST: {TOTAL}}
    assert page.invoice.ticked == []
    key(qtbot, Qt.Key.Key_Return)
    assert page.invoice.text() == FIRST
    page.invoice._close()

    page = payment(qtbot, session, "90")
    assert page.invoice.green_cells() == {SECOND: {VAT}}
    assert [row[0] for row in page.invoice.shown_rows()] == [SECOND, FIRST]  # what agrees first


def test_ticked_e_qaime_are_paid_without_their_vat(qtbot, session):
    """1 500.00 = 1 000.00 + 500.00, the two without their ƏDV: a line for each; the ƏDV
    180.00 and 90.00 is left to the deposit account."""
    page = payment(qtbot, session, "1500")
    key(qtbot, Qt.Key.Key_Down)
    key(qtbot, Qt.Key.Key_Space)
    key(qtbot, Qt.Key.Key_Down)
    key(qtbot, Qt.Key.Key_Space)
    assert page.invoice.ticked == [FIRST, SECOND]
    assert page.invoice.summary_text() == (
        f'Отмечено: 2 · <span style="color:{P.green}">1 500.00</span> + ƏDV 270.00 = 1 770.00'
        "<br>Оплата 1 500.00 — сумма без ƏDV · останется ƏDV 270.00"
    )
    key(qtbot, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: len(page.line_rows) == 2)
    assert [(r.invoice.text(), r.amount.text(), r.vat.isChecked()) for r in page.line_rows] == [
        (FIRST, "1 000.00", False),
        (SECOND, "500.00", False),
    ]
    assert page.save(post=True), page.error.text()
    assert left(session) == [(FIRST, 18_000, 18_000), (SECOND, 9_000, 9_000)]


def test_the_vat_alone_goes_to_the_suppliers_deposit(qtbot, session):
    """270.00 = 180.00 + 90.00, the ƏDV of the two: each line is marked «ƏDV» (D145);
    1 000.00 and 500.00 are left, with no ƏDV in them."""
    page = payment(qtbot, session, "270")
    for row in (0, 1):
        page.invoice.toggle(row)
    assert page.invoice.summary_text() == (
        f'Отмечено: 2 · 1 500.00 + ƏDV <span style="color:{P.green}">270.00</span> = 1 770.00'
        "<br>Оплата 270.00 — ƏDV · останется без ƏDV 1 500.00"
    )
    key(qtbot, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: len(page.line_rows) == 2)
    assert [(r.invoice.text(), r.amount.text(), r.vat.isChecked()) for r in page.line_rows] == [
        (FIRST, "180.00", True),
        (SECOND, "90.00", True),
    ]
    assert page.save(post=True), page.error.text()
    assert page.doc is not None and all(line.pays_vat for line in page.doc.lines)
    assert left(session) == [(FIRST, 100_000, 0), (SECOND, 50_000, 0)]


def test_more_than_they_owe_is_an_advance_and_esc_takes_nothing(qtbot, session):
    """2 000.00 − 1 770.00 = 230.00 over; Esc leaves the field as it was."""
    page = payment(qtbot, session, "2000")
    for row in (0, 1):
        page.invoice.toggle(row)
    assert page.invoice.summary_text().endswith("<br>Оплата 2 000.00 · аванс 230.00")
    page.invoice.toggle(1)
    assert page.invoice.summary_text().endswith("<br>Оплата 2 000.00 · аванс 820.00")
    key(qtbot, Qt.Key.Key_Escape)
    assert not page.invoice.panel_shown()
    assert page.invoice.text() == "" and len(page.line_rows) == 1


def test_a_number_typed_narrows_the_table_and_an_unknown_one_is_kept(qtbot, session):
    page = payment(qtbot, session, "590")
    type_text(page.invoice, "0002")
    assert [row[0] for row in page.invoice.shown_rows()] == [SECOND]
    type_text(page.invoice, "MT999")  # not in the list: an advance, one not loaded yet
    assert not page.invoice.panel_shown()
    key(qtbot, Qt.Key.Key_Return)
    assert page.line_rows[0].invoice.text() == "MT999"


def test_the_entry_line_of_a_statement_pays_the_ticked_the_same_way(qtbot, session):
    """The line under the statement of 02.03: two ticked, 1 500.00 typed — 1 000.00 and
    500.00 on their numbers, the ƏDV left; then 270.00 — their ƏDV, marked."""
    QSettings().setValue("bank/amounts", TWO)
    page = shown(qtbot, BankPage(session))
    azn = next(r for r in page.model.rows if getattr(r, "title", "") == "Kapital AZN")
    page.open_account(azn.place.key)
    page.new_statement()
    line = page.entry

    def pay(amount: str) -> list[tuple[str, int, bool]]:
        choose(
            line.counterparty_box,
            next(
                line.counterparty_box.itemText(i)
                for i in range(line.counterparty_box.count())
                if "ALFA" in line.counterparty_box.itemText(i)
            ),
        )
        choose(line.account, session.catalog.by_code["60.1"].label)
        line.invoice.setFocus()
        line.invoice._open("", everything=True)
        for row in (0, 1):
            line.invoice.toggle(row)
        assert line.invoice.accept()
        type_text(line.money_out, amount)
        assert line.save(), line.error.text()
        newest = session.conn.execute(
            "SELECT MAX(id) AS id FROM bank_operations WHERE company_id = ?", (session.company_id,)
        ).fetchone()["id"]
        op = load_bank_operation(session.conn, session.company_id, newest)
        return [(x.invoice, x.amount, x.pays_vat) for x in op.lines]

    assert pay("1500") == [(FIRST, 100_000, False), (SECOND, 50_000, False)]
    assert pay("270") == [(FIRST, 18_000, True), (SECOND, 9_000, True)]


def test_a_field_with_a_number_opens_the_table_too(qtbot, session):
    """A line of a bank's file comes with its e-qaimə written: entering the field shows
    what there is to check it against, the number ticked; Enter goes on as it was."""
    page = payment(qtbot, session, "1180.00")
    key(qtbot, Qt.Key.Key_Return)  # the cursor is on the row the amount equals
    assert page.invoice.text() == FIRST
    taken: list[object] = []
    page.invoice.activated.connect(taken.append)

    page.invoice.setFocus()
    invoice_table(qtbot, page)

    assert [r[NUMBER] for r in page.invoice.shown_rows()] == [FIRST, SECOND]
    assert page.invoice.ticked == [FIRST]
    key(qtbot, Qt.Key.Key_Return)
    assert not page.invoice.panel_shown()
    assert page.invoice.text() == FIRST and taken == []  # nothing chosen anew


def test_a_number_not_in_the_table_stays_when_passed_by(qtbot, session):
    """A number typed that is not among the unpaid (paid already, not loaded): the table
    opens with no row to take — Enter keeps what is written."""
    page = payment(qtbot, session, "1180.00")
    key(qtbot, Qt.Key.Key_Escape)
    page.invoice.setText("MT269900000009")
    page.amount.setFocus()

    page.invoice.setFocus()
    invoice_table(qtbot, page)

    assert len(page.invoice.shown_rows()) == 2
    key(qtbot, Qt.Key.Key_Return)
    assert page.invoice.text() == "MT269900000009"
