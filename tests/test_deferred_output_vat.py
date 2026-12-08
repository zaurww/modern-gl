"""ƏDV of a sale waits on an account of its own until the money comes (D237):
the tax is owed by the receipt of money (D142), so the sale credits not «НДС к уплате»
(68.2) but the account chosen for «НДС продаж до оплаты».

The shop of the classic chart; 10 printers bought on 10.01.2026 for 120.00 (12.00 each).
The sale of 20.01, e-qaimə MT2601001: 3 printers for 60.00 + ƏDV 10.80 and a delivery for
25.00 + ƏDV 4.50 — ƏDV 15.30, the customer owes 100.30. The waiting account is 67 «ƏDV
ödənişədək», a liability with the counterparty. Every figure is worked out by hand."""

from __future__ import annotations

import pytest

from modern_gl.application.catalog import Catalog
from modern_gl.application.inventory import SALE_RETURN, STANDARD_VAT_RATE, ReturnLine, SaleLine
from modern_gl.application.invoices.book import book_invoices
from modern_gl.desktop.inventory_page import InventorySettingsDialog
from modern_gl.desktop.session import Session
from modern_gl.domain.accounts import DEFERRED_OUTPUT_VAT, OUTPUT_VAT, SALES_VAT
from modern_gl.domain.errors import ValidationError
from modern_gl.reporting.profit_loss import profit_and_loss
from tests.helpers.sales import Shop, make_shop, two_lines


@pytest.fixture
def shop(conn) -> Shop:
    shop = make_shop(conn, "classic")
    counterparty = shop.ledger.subconto_kind_id(shop.company_id, "counterparty")
    shop.acc["67"] = shop.ledger.add_account(
        shop.company_id,
        "67",
        "ƏDV ödənişədək",
        account_type="other_liability",
        subconto=[counterparty],
    )
    shop.receipt("2026-01-10", "10", "120")
    return shop


def wait_on_67(shop: Shop) -> None:
    shop.inventory.set_deferred_output_vat(shop.company_id, shop.acc["67"])


def january_sale(shop: Shop) -> int:
    return shop.sale("2026-01-20", two_lines(shop), invoice="MT2601001")


def test_the_vat_of_a_sale_waits_on_the_chosen_account(shop, conn):
    """The classic chart charges the ƏDV from the revenue account:
      62 / 46  70.80  Printer      62 / 46  29.50  Çatdırılma
      46 / 67  15.30  НДС  (10.80 + 4.50), 67 [Alfa]   — not 46 / 68.2
      46 / 41  36.00  (3 × 12.00)
    68.2 is not touched; 67 owes 15.30 for Alfa."""
    wait_on_67(shop)
    sale = january_sale(shop)
    assert shop.postings(sale) == [
        ("62", "46", 7_080, "Printer", "MT2601001"),
        ("62", "46", 2_950, "Çatdırılma", "MT2601001"),
        ("46", "67", 1_530, "НДС", "MT2601001"),
        ("46", "41", 3_600, "Printer", None),
    ]
    gl = shop.inventory.load_document(shop.company_id, sale).gl_document_id
    who = conn.execute(
        "SELECT ct_sc1 FROM postings WHERE document_id = ? AND credit_account_id = ?",
        (gl, shop.acc["67"]),
    ).fetchone()[0]
    assert who == shop.customer


def test_charged_from_the_customer_it_waits_too(shop):
    """No «НДС начисляется со счёта»: 62 / 46 60.00 and 25.00, 62 / 67 15.30."""
    shop.ledger.set_account_role(shop.company_id, SALES_VAT, None)
    wait_on_67(shop)
    sale = january_sale(shop)
    assert [p[:3] for p in shop.postings(sale)] == [
        ("62", "46", 6_000),
        ("62", "46", 2_500),
        ("62", "67", 1_530),
        ("46", "41", 3_600),
    ]


def test_the_e_qaime_keeps_its_amount_and_vat(shop, conn):
    """Whatever account the ƏDV waits on — even one of a settlement type with the
    counterparty, as 67 here — the e-qaimə of the books is the same: 100.30 in all, of
    it ƏDV 15.30; charged from the customer (62 / 67) just the same."""
    before = january_sale(shop)
    plain = book_invoices(conn, shop.company_id, outgoing=True)["MT2601001"]
    assert (plain.total, plain.vat) == (10_030, 1_530)
    shop.inventory.unpost_document(shop.company_id, before)

    wait_on_67(shop)
    shop.inventory.post_document(shop.company_id, before)
    waiting = book_invoices(conn, shop.company_id, outgoing=True)["MT2601001"]
    assert (waiting.total, waiting.vat, waiting.parties) == (10_030, 1_530, [shop.customer])

    shop.inventory.unpost_document(shop.company_id, before)
    shop.ledger.set_account_role(shop.company_id, SALES_VAT, None)
    shop.inventory.post_document(shop.company_id, before)
    direct = book_invoices(conn, shop.company_id, outgoing=True)["MT2601001"]
    assert (direct.total, direct.vat) == (10_030, 1_530)


def test_the_revenue_of_the_report_is_without_the_waiting_vat(shop, conn):
    """Profit and loss of January: revenue 85.00 (100.30 − 15.30 ƏDV on 67), cost of
    sales 36.00 — the same as with the ƏDV on 68.2."""

    def lines() -> dict[str, int]:
        report = profit_and_loss(conn, shop.company_id, "2026-01-01", "2026-01-31")
        return {line.title: line.amount[0] for line in report.lines if line.amount[0]}

    sale = january_sale(shop)
    plain = lines()
    assert (plain["Выручка"], plain["Себестоимость продаж"]) == (8_500, -3_600)
    shop.inventory.unpost_document(shop.company_id, sale)
    wait_on_67(shop)
    shop.inventory.post_document(shop.company_id, sale)
    assert lines() == plain


def test_choosing_the_account_posts_the_open_sales_again(shop, conn):
    """January is closed with its 46 / 68.2 15.30. February: 2 printers for 40.00 + 7.20.
    Then 67 is chosen: January stays, February moves — 46 / 67 7.20; cleared — back to
    46 / 68.2."""
    cid = shop.company_id
    january = january_sale(shop)
    closed = shop.postings(january)
    shop.ledger.set_closed_through(cid, "2026-01-31")
    february = shop.sale("2026-02-05", [SaleLine(shop.item, shop.main, "2", "40", "7.20")])
    assert ("46", "68.2", 720) in [p[:3] for p in shop.postings(february)]
    gl = shop.inventory.load_document(cid, february).gl_document_id

    wait_on_67(shop)

    assert shop.postings(january) == closed
    assert shop.inventory.load_document(cid, february).gl_document_id == gl
    assert [p[:3] for p in shop.postings(february)] == [
        ("62", "46", 4_720),
        ("46", "67", 720),
        ("46", "41", 2_400),
    ]
    shop.inventory.set_deferred_output_vat(cid, None)
    assert ("46", "68.2", 720) in [p[:3] for p in shop.postings(february)]
    assert shop.ledger.account_role(cid, DEFERRED_OUTPUT_VAT) is None
    assert shop.ledger.account_role(cid, OUTPUT_VAT) == shop.acc["68.2"]


def test_a_return_of_a_sale_takes_the_vat_back_from_the_waiting_account(shop):
    """1 printer back on 25.01 for 20.00 + 3.60 (cost 12.00):
    46 / 62  23.60     41 / 46  12.00     67 / 46  3.60."""
    wait_on_67(shop)
    january_sale(shop)
    back = shop.inventory.post_return(
        shop.company_id,
        "2026-01-25",
        SALE_RETURN,
        [ReturnLine(shop.item, shop.main, "1", "20", "3.60")],
        shop.acc["62"],
        [shop.customer, shop.contract],
        vat_rate=STANDARD_VAT_RATE,
        invoice="MT2601003",
    )
    assert [p[:3] for p in shop.postings(back)] == [
        ("46", "62", 2_360),
        ("41", "46", 1_200),
        ("67", "46", 360),
    ]


def test_a_stock_account_is_refused(shop):
    with pytest.raises(ValidationError):
        shop.inventory.set_deferred_output_vat(shop.company_id, shop.acc["41"])
    assert shop.ledger.account_role(shop.company_id, DEFERRED_OUTPUT_VAT) is None


def test_the_settings_window_chooses_the_account(shop, conn, qtbot):
    """Empty by default — «сразу в НДС к уплате»; 67 chosen and saved: the sale posted
    before moves to it."""
    sale = january_sale(shop)
    session = Session(conn, shop.ledger, shop.company_id, "Mağaza", Catalog(conn, shop.company_id))
    dialog = InventorySettingsDialog(session)
    qtbot.addWidget(dialog)
    waiting = dialog.sale_roles[DEFERRED_OUTPUT_VAT]
    assert waiting.currentData() is None
    waiting.setCurrentIndex(waiting.findData(shop.acc["67"]))
    dialog._save()
    assert shop.ledger.account_role(shop.company_id, DEFERRED_OUTPUT_VAT) == shop.acc["67"]
    assert ("46", "67", 1_530) in [p[:3] for p in shop.postings(sale)]
