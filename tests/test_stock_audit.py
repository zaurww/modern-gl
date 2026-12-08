"""Findings of the code audit of 2026-12-08 in the warehouse: a return on the day of its
sale, partial returns that lose kopecks, the gross profit with returns. The numbers are
worked out by hand in each test."""

from __future__ import annotations

import pytest

from modern_gl.application.inventory import (
    PURCHASE_RETURN,
    QUANTITY_FACTOR,
    SALE_RETURN,
    ReceiptLine,
    ReturnLine,
    SaleLine,
    TransferLine,
    count_difference_value,
)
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


# ---- a late expense of a batch finds its goods (D-new-batch-queue-by-warehouse) ----------


def delivery(shop: Shop, day: str, receipt: int, amount: str) -> int:
    return shop.inventory.post_landed_cost(
        shop.company_id,
        day,
        [first_line(shop, receipt)],
        amount,
        shop.acc["60"],
        shop.supplier,
        memo="Çatdırılma",
    )


def balances(shop: Shop) -> dict[int, tuple[int, int]]:
    return {
        b.warehouse_id: (b.quantity // Q, b.amount)
        for b in stock_balances(shop.ledger.conn, shop.company_id)
        if b.quantity or b.amount
    }


def debited_warehouses(shop: Shop, doc: int) -> list[int]:
    """The warehouses (their subconto values) the expense's postings debit."""
    gl = shop.inventory.load_document(shop.company_id, doc).gl_document_id
    values = {
        row["subconto_value_id"]: row["id"]
        for row in shop.ledger.conn.execute(
            "SELECT id, subconto_value_id FROM warehouses WHERE company_id = ?",
            (shop.company_id,),
        )
    }
    return [
        values[value]
        for p in shop.ledger.conn.execute(
            "SELECT dt_sc1, dt_sc2, dt_sc3 FROM postings WHERE document_id = ?", (gl,)
        )
        for value in p
        if value in values
    ]


def test_a_late_expense_goes_to_the_warehouse_of_its_batch(shop):
    """R1: 10 on «Əsas anbar» for 100.00; R2: 10 on «B» for 100.00; all 10 of «B» sold. A
    delivery of R1 for 50.00 comes later: R1 lies untouched on «Əsas anbar», so all 50.00
    is its stock — Dt 41 [Əsas anbar] / Ct 60 50.00, nothing to the cost of the sale of
    R2. «Əsas anbar» 10 for 150.00, «B» empty."""
    other = shop.inventory.add_warehouse(shop.company_id, "B")
    first = shop.receipt("2026-01-10", "10", "100")
    shop.inventory.post_receipt(
        shop.company_id,
        "2026-01-11",
        [ReceiptLine(shop.item, other, "10", "100")],
        shop.acc["60"],
        shop.supplier,
    )
    shop.sale("2026-01-12", [SaleLine(shop.item, other, "10", "200", "36")])
    doc = delivery(shop, "2026-01-25", first, "50")
    assert [p[:3] for p in shop.postings(doc)] == [("41", "60", 5_000)]
    assert debited_warehouses(shop, doc) == [shop.main]
    assert balances(shop) == {shop.main: (10, 15_000)}
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


def test_a_late_expense_follows_the_goods_moved_to_another_warehouse(shop):
    """R1: 10 for 100.00 on «Əsas anbar»; 4 of them moved to «B» (40.00); 6 sold from
    «Əsas anbar» (cost 60.00). A delivery of R1 for 50.00: 5.00 a printer — the 4 on «B»
    take 20.00 (Dt 41 [B]), the 6 sold 30.00 (Dt 46 — the cost of the sale). «B» 4 for
    60.00."""
    other = shop.inventory.add_warehouse(shop.company_id, "B")
    first = shop.receipt("2026-01-10", "10", "100")
    shop.inventory.post_transfer(
        shop.company_id, "2026-01-11", [TransferLine(shop.item, shop.main, other, "4")]
    )
    shop.sale("2026-01-12", [SaleLine(shop.item, shop.main, "6", "120", "21.60")])
    doc = delivery(shop, "2026-01-25", first, "50")
    assert sorted(p[:3] for p in shop.postings(doc)) == [("41", "60", 2_000), ("46", "60", 3_000)]
    assert debited_warehouses(shop, doc) == [other]
    assert balances(shop) == {other: (4, 6_000)}
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


def test_goods_back_from_a_customer_take_their_late_expense_back_to_stock(shop):
    """R1: 10 for 100.00; 3 sold (30.00), 1 of them came back (10.00): 8 in stock. A
    delivery of R1 for 50.00: 5.00 a printer — 8 in stock 40.00, the 2 sold 10.00."""
    first = shop.receipt("2026-01-10", "10", "100")
    sale = shop.sale("2026-01-12", [SaleLine(shop.item, shop.main, "3", "60", "10.80")])
    back_from_customer(shop, "2026-01-15", sale, "1", "20")
    doc = delivery(shop, "2026-01-25", first, "50")
    assert sorted(p[:3] for p in shop.postings(doc)) == [("41", "60", 4_000), ("46", "60", 1_000)]
    assert balances(shop) == {shop.main: (8, 12_000)}
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


def test_a_late_expense_of_goods_back_to_the_supplier_is_a_loss_not_the_supplier(shop):
    """Bought 10 for 120.00; 4 of that purchase back to the supplier at their cost 48.00. A
    delivery of the purchase for 50.00: 5.00 a printer — the 6 in stock 30.00 (Dt 41), the
    4 returned 20.00 — had it come before the return, the return's cost would be 68.00
    against its price 48.00 and the 20.00 a loss on 80: so Dt 80, not Dt 60 / Ct 60."""
    first = shop.receipt("2026-01-10", "10", "120")
    shop.inventory.post_return(
        shop.company_id,
        "2026-01-20",
        PURCHASE_RETURN,
        [
            ReturnLine(
                shop.item, shop.main, "4", "48", "8.64", returned_line_id=first_line(shop, first)
            )
        ],
        shop.acc["60"],
        shop.supplier,
        vat_rate=1800,
        invoice="RT1",
    )
    doc = delivery(shop, "2026-01-25", first, "50")
    assert sorted(p[:3] for p in shop.postings(doc)) == [("41", "60", 3_000), ("80", "60", 2_000)]
    assert balances(shop) == {shop.main: (6, 10_200)}
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


def test_a_late_expense_does_not_spread_over_other_warehouses(shop):
    """R1: 10 on «Əsas anbar» for 100.00; another purchase: 90 on «B» for 900.00. A
    delivery of R1 for 100.00 is all R1's, all on «Əsas anbar»: 10 for 200.00 there, «B»
    90 for 900.00 as it was."""
    other = shop.inventory.add_warehouse(shop.company_id, "B")
    first = shop.receipt("2026-01-10", "10", "100")
    shop.inventory.post_receipt(
        shop.company_id,
        "2026-01-11",
        [ReceiptLine(shop.item, other, "90", "900")],
        shop.acc["60"],
        shop.supplier,
    )
    delivery(shop, "2026-01-25", first, "100")
    assert balances(shop) == {shop.main: (10, 20_000), other: (90, 90_000)}
    assert shop.inventory.rebuild_postings(shop.company_id, "2026-01-01") == []


# ---- a document dated back recalculates only what its goods reach ------------------------


def test_a_document_dated_back_recalculates_the_documents_its_goods_reach(shop):
    """Printers, paper and ink. After 10.01: a sale of printers and paper (20.01), a sale
    of paper (25.01), a sale of ink (25.01). A purchase of printers dated 05.01 reaches the
    first sale, through its paper the second — both posted again; the sale of ink is not
    touched (its stock rows stay the same). The average of printers: (100.00 + 120.00) /
    20 = 11.00 — the first sale's 3 printers cost 33.00, not 36.00."""
    inv, c = shop.inventory, shop.company_id
    unit, account = shop.ledger.conn.execute(
        "SELECT unit_id, inventory_account_id FROM inventory_items WHERE id = ?", (shop.item,)
    ).fetchone()
    paper = inv.add_item(c, "Kağız", unit, account)
    ink = inv.add_item(c, "Mürəkkəb", unit, account)
    for item in (shop.item, paper, ink):
        inv.post_receipt(
            c,
            "2026-01-10",
            [ReceiptLine(item, shop.main, "10", "120")],
            shop.acc["60"],
            shop.supplier,
        )
    both = shop.sale(
        "2026-01-20",
        [
            SaleLine(shop.item, shop.main, "3", "60", "10.80"),
            SaleLine(paper, shop.main, "1", "20", "3.60"),
        ],
    )
    paper_only = shop.sale("2026-01-25", [SaleLine(paper, shop.main, "1", "20", "3.60")])
    ink_only = shop.sale("2026-01-25", [SaleLine(ink, shop.main, "1", "20", "3.60")])

    def rows(doc: int) -> list[int]:
        return [
            r[0]
            for r in shop.ledger.conn.execute(
                "SELECT id FROM stock_movements WHERE company_id = ? AND document_id = ?",
                (c, doc),
            )
        ]

    before = {doc: rows(doc) for doc in (both, paper_only, ink_only)}
    shop.receipt("2026-01-05", "10", "100")
    assert rows(both) != before[both] and rows(paper_only) != before[paper_only]
    assert rows(ink_only) == before[ink_only]
    assert inv.load_document(c, both).lines[0].expense_amount == 3_300
    assert inv.rebuild_postings(c, "2026-01-01") == []


# ---- rules the windows took from the books -----------------------------------------------


def test_what_is_left_to_return_keeps_every_kopeck(shop):
    """Bought 3 for 100.00 + ƏDV 18.00. One back at 33.33 + 6.00: left 2 for 100.00 −
    33.33 = 66.67 + 12.00. Another at 33.33 + 6.00: the last one is 33.34 + 6.00 — the
    three returns 100.00 + 18.00, as bought."""
    inv, c = shop.inventory, shop.company_id
    purchase = inv.post_receipt(
        c,
        "2026-01-10",
        [ReceiptLine(shop.item, shop.main, "3", "100", vat_amount="18")],
        shop.acc["60"],
        shop.supplier,
        vat_rate=1800,
    )
    line = first_line(shop, purchase)

    def back(day: str, invoice: str) -> None:
        inv.post_return(
            c,
            day,
            PURCHASE_RETURN,
            [ReturnLine(shop.item, shop.main, "1", "33.33", "6", returned_line_id=line)],
            shop.acc["60"],
            shop.supplier,
            vat_rate=1800,
            invoice=invoice,
        )

    back("2026-01-20", "RT1")
    (rest,) = inv.return_lines(c, purchase)
    assert (rest.quantity // Q, rest.amount, rest.vat_amount) == (2, 6_667, 1_200)
    assert (rest.returned_line_id, rest.offset_account_id) == (line, shop.acc["60"])
    back("2026-01-21", "RT2")
    (rest,) = inv.return_lines(c, purchase)
    assert (rest.quantity // Q, rest.amount, rest.vat_amount) == (1, 3_334, 600)


def test_a_count_difference_is_valued_by_the_books_rule():
    """7 on hand for 100.00: one more is 100.00 / 7 = 14.29, two less −28.57; a typed
    amount prices a surplus; nothing on hand — a surplus has no price."""
    assert count_difference_value(7 * Q, 10_000, Q) == 1_429
    assert count_difference_value(7 * Q, 10_000, -2 * Q) == -2_857
    assert count_difference_value(7 * Q, 10_000, Q, 1_500) == 1_500
    assert count_difference_value(0, 0, Q) is None
    assert count_difference_value(7 * Q, 10_000, 0) == 0
