"""Findings of the code audit of 2026-12-08 in the warehouse: a return on the day of its
sale, partial returns that lose kopecks, the gross profit with returns. The numbers are
worked out by hand in each test."""

from __future__ import annotations

import pytest

from modern_gl.application.inventory import QUANTITY_FACTOR, SALE_RETURN, ReturnLine, SaleLine
from modern_gl.reporting.inventory import gross_profit, stock_balances
from tests.helpers.sales import Shop, make_shop

Q = QUANTITY_FACTOR


@pytest.fixture
def shop(conn) -> Shop:
    return make_shop(conn, "classic")


def first_line(shop: Shop, document_id: int) -> int:
    return shop.inventory.load_document(shop.company_id, document_id).lines[0].id


def back_from_customer(shop: Shop, day: str, sale: int, quantity: str, amount: str) -> int:
    return shop.inventory.post_return(
        shop.company_id,
        day,
        SALE_RETURN,
        [
            ReturnLine(
                shop.item,
                shop.main,
                quantity,
                amount,
                "3.60",
                returned_line_id=first_line(shop, sale),
            )
        ],
        shop.acc["62"],
        [shop.customer, shop.contract],
        vat_rate=1800,
    )


def test_a_return_on_the_day_of_its_sale_comes_after_the_sale(shop):
    """10.01 bought 10 for 120.00 (12.00 each); 20.01 sold 3 (cost 36.00) and on the same
    day one comes back from that sale at the sale's cost 36.00 / 3 = 12.00:
      41 / 46   12.00
    8 printers for 96.00 left. Posted again from the first day — the same."""
    shop.receipt("2026-01-10", "10", "120")
    sale = shop.sale("2026-01-20", [SaleLine(shop.item, shop.main, "3", "60", "10.80")])
    doc = back_from_customer(shop, "2026-01-20", sale, "1", "20")
    assert ("41", "46", 1_200, "Printer", None) in shop.postings(doc)
    (b,) = stock_balances(shop.ledger.conn, shop.company_id)
    assert (b.quantity // Q, b.amount) == (8, 9_600)
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


def test_partial_returns_give_back_the_whole_cost_of_the_sale(shop):
    """Bought 3 for 100.00, sold all 3: cost 100.00. They come back one by one: 100.00 / 3
    = 33.33, 66.67 − 33.33 = 33.34 (two of three: round(100.00 × 2 / 3) = 66.67), and the
    last one takes what is left: 100.00 − 66.67 = 33.33. In all 100.00 — the stock is
    3 for 100.00 again, not 99.99."""
    shop.receipt("2026-01-10", "3", "100")
    sale = shop.sale("2026-01-20", [SaleLine(shop.item, shop.main, "3", "60", "10.80")])
    costs = []
    for day in ("2026-01-21", "2026-01-22", "2026-01-23"):
        doc = back_from_customer(shop, day, sale, "1", "20")
        costs.append(shop.inventory.load_document(shop.company_id, doc).lines[0].inventory_amount)
    assert costs == [3_333, 3_334, 3_333]
    (b,) = stock_balances(shop.ledger.conn, shop.company_id)
    assert (b.quantity // Q, b.amount) == (3, 10_000)
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


def test_gross_profit_takes_away_the_returns_of_the_period(shop):
    """Bought 10 for 120.00; sold 3 for 60.00, cost 36.00; one came back: 20.00, cost
    12.00. Sold in the period: 2 printers for 60.00 − 20.00 = 40.00, cost 36.00 − 12.00 =
    24.00, profit 16.00. A delivery for the batch posted after the period (50.00, a part
    of it on the sold printers) is not in the period's cost."""
    first = shop.receipt("2026-01-10", "10", "120")
    sale = shop.sale("2026-01-20", [SaleLine(shop.item, shop.main, "3", "60", "10.80")])
    back_from_customer(shop, "2026-01-25", sale, "1", "20")
    shop.inventory.post_landed_cost(
        shop.company_id,
        "2026-02-05",
        [first_line(shop, first)],
        "50",
        shop.acc["60"],
        shop.supplier,
    )
    printer, total = gross_profit(shop.ledger.conn, shop.company_id, "2026-01-01", "2026-01-31")
    assert (printer.quantity // Q, printer.revenue, printer.cost) == (2, 4_000, 2_400)
    assert (total.revenue, total.cost, total.profit) == (4_000, 2_400, 1_600)
