"""One filter by status — all, the drafts, the posted — in the lists of documents: the
journal (in its query), purchases and sales, the warehouse's documents. The bank's lines —
`test_bank_batch.py`."""

from __future__ import annotations

from datetime import date

import pytest

from modern_gl.application.catalog import Catalog
from modern_gl.application.inventory import STANDARD_VAT_RATE, ReceiptLine, SaleLine
from modern_gl.application.journal import JournalFilter, documents_before
from modern_gl.desktop.inventory_page import InventoryPage
from modern_gl.desktop.journal_page import JournalPage
from modern_gl.desktop.session import Session
from modern_gl.desktop.status_filter import ALL, DRAFTS, POSTED, StatusFilter
from modern_gl.desktop.trade_page import TradePage
from modern_gl.i18n import tr
from modern_gl.reporting.inventory import list_inventory_documents
from modern_gl.reporting.trade import SALE
from tests.helpers.sales import Shop, make_shop


@pytest.fixture
def shop(conn) -> Shop:
    return make_shop(conn, "classic")


def fill(shop: Shop) -> tuple[int, int, int]:
    """A purchase of 10 printers 120.00 + VAT 21.60, a sale of 3 for 60.00 + VAT 10.80 —
    both posted — and a sale draft of a service 25.00 without VAT."""
    purchase = shop.inventory.post_receipt(
        shop.company_id,
        "2026-01-10",
        [ReceiptLine(shop.item, shop.main, "10", "120", vat_amount="21.60")],
        shop.acc["60"],
        shop.supplier,
        vat_rate=STANDARD_VAT_RATE,
    )
    sale = shop.sale("2026-01-20", [SaleLine(shop.item, shop.main, "3", "60", "10.80")])
    draft = shop.inventory.create_sale_draft(
        shop.company_id,
        "2026-01-21",
        [SaleLine(None, None, None, "25", memo="Çatdırılma")],
        shop.acc["62"],
        [shop.customer, shop.contract],
    )
    return purchase, sale, draft


def test_the_button_names_its_choice_and_tells_of_a_change(qtbot):
    box = StatusFilter()
    qtbot.addWidget(box)
    assert box.text() == tr("Статус: все") and box.wanted is None
    assert box.keeps("draft") and box.keeps("posted")
    assert [item[0] for item in box._items() if item] == [
        tr("Статус: все"),
        tr("Черновики"),
        tr("Проведённые"),
    ]
    with qtbot.waitSignal(box.changed):
        box.choose(DRAFTS)
    assert box.text() == tr("Черновики") and box.wanted == "draft"
    assert box.keeps("draft") and not box.keeps("posted")
    box.choose(POSTED)
    assert box.keeps("posted") and not box.keeps("draft")
    with qtbot.assertNotEmitted(box.changed):
        box.choose(POSTED)  # the same again: nothing to read


def test_the_journal_is_filtered_in_its_query(shop, conn, qtbot):
    """A purchase and a sale posted (their GL documents), a sale draft of the module (no
    GL document yet) and a journal draft: the drafts — the one, the posted — the two."""
    fill(shop)
    cid = shop.company_id
    draft = shop.ledger.create_draft(cid, "2026-01-25", [], "Ждёт")
    every = documents_before(conn, JournalFilter(cid), None).docs
    posted = documents_before(conn, JournalFilter(cid, status="posted"), None).docs
    drafts = documents_before(conn, JournalFilter(cid, status="draft"), None).docs
    assert [d.id for d in drafts] == [draft]
    assert len(posted) == len(every) - 1 and {d.status for d in posted} == {"posted"}

    session = Session(conn, shop.ledger, cid, "Mağaza", Catalog(conn, cid))
    session.working_date = date(2026, 1, 31)
    page = JournalPage(session)
    qtbot.addWidget(page)
    assert page.model.rowCount() == len(every)
    page.status_filter.choose(DRAFTS)
    assert [d.id for d in page.model.docs] == [draft]
    page.status_filter.choose(POSTED)
    assert page.model.rowCount() == len(posted)
    shop.ledger.delete_document(cid, draft, "")
    page.status_filter.choose(DRAFTS)  # none left: the list, not «no documents yet»
    assert page.model.rowCount() == 0 and page.stack.currentWidget() is page.table


def test_sales_show_the_drafts_or_the_posted(shop, conn, qtbot):
    """The sale 70.80 posted and the draft 25.00: each alone by the filter; «Провести
    черновики» counts what the list shows."""
    _purchase, sale, draft = fill(shop)
    session = Session(conn, shop.ledger, shop.company_id, "Mağaza", Catalog(conn, shop.company_id))
    sales = TradePage(session, SALE)
    qtbot.addWidget(sales)
    assert [r.id for r in sales.model.rows] == [sale, draft]
    sales.status_filter.choose(DRAFTS)
    assert [r.id for r in sales.model.rows] == [draft]
    assert sales.post_button.text() == tr("Провести черновики: {n}", n=1)
    sales.status_filter.choose(POSTED)
    assert [r.id for r in sales.model.rows] == [sale]
    assert sales.drafts_to_post() == []
    sales.status_filter.choose(ALL)
    assert len(sales.model.rows) == 2
    purchases = TradePage(session, "receipt")
    qtbot.addWidget(purchases)
    purchases.status_filter.choose(DRAFTS)  # none: the empty list, not «no purchases yet»
    assert purchases.model.rows == [] and purchases.stack.currentWidget() is purchases.table


def test_warehouse_documents_by_status(shop, conn, qtbot):
    """A purchase of 10 printers and a sale of 3 posted, a sale of 1 more left a draft (the
    service draft has no goods: not the warehouse's)."""
    purchase, sale, _service = fill(shop)
    cid = shop.company_id
    draft = shop.inventory.create_sale_draft(
        cid,
        "2026-01-22",
        [SaleLine(shop.item, shop.main, "1", "20", "3.60")],
        shop.acc["62"],
        [shop.customer, shop.contract],
    )
    ids = lambda rows: [r.id for r in rows]  # noqa: E731
    assert ids(list_inventory_documents(conn, cid)) == [purchase, sale, draft]
    assert ids(list_inventory_documents(conn, cid, status="draft")) == [draft]
    assert ids(list_inventory_documents(conn, cid, status="posted")) == [purchase, sale]
    session = Session(conn, shop.ledger, cid, "Mağaza", Catalog(conn, cid))
    page = InventoryPage(session)
    qtbot.addWidget(page)
    assert not page.document_status.isVisibleTo(page)  # with «Документы» only
    page.documents_button.click()
    assert page.document_status.isVisibleTo(page)
    page.document_status.choose(POSTED)
    assert ids(page.documents_model.rows) == [purchase, sale]
    page.document_status.choose(DRAFTS)
    assert ids(page.documents_model.rows) == [draft]
