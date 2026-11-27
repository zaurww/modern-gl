"""D211: a service of a purchase that waits on 15 goes into a batch's cost with one tick; the
amounts below are counted by hand."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox

from modern_gl.application.catalog import Catalog
from modern_gl.application.inventory import (
    Inventory,
    LandedCostCharge,
    LandedCostTarget,
    ReceiptLine,
)
from modern_gl.application.ledger import Ledger, PostingInput
from modern_gl.desktop.landed_cost_page import ChargeRow, LandedCostPage
from modern_gl.desktop.landed_cost_page import page as page_module
from modern_gl.desktop.landed_cost_page.waiting_expenses import WaitingExpensesDialog
from modern_gl.desktop.session import Session
from modern_gl.desktop.widgets import money
from modern_gl.domain.errors import ValidationError
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection, connect
from modern_gl.reporting.inventory import waiting_expenses, waiting_lines
from modern_gl.reporting.inventory.costs import expenses_waiting_a_batch, imports_without_costs
from modern_gl.reporting.reports import trial_balance


@dataclass
class Shop:
    conn: Connection
    ledger: Ledger
    inventory: Inventory
    cid: int
    goods: int  # the purchase of a declaration: 10 pieces for 1 000.00
    goods_line: int
    service_doc: int  # the broker's e-qaimə: 640.00 and 30.00 of another declaration
    service_line: int
    other_line: int
    procurement: int
    payable: int
    customs: int
    main: int
    item: int
    supplier: int


@pytest.fixture
def shop():
    conn = connect(":memory:")
    ledger = Ledger(conn, actor="test")
    cid = ledger.create_company("Firma")
    item_kind = ledger.add_subconto_kind(cid, "item", "Mallar")
    warehouse_kind = ledger.add_subconto_kind(cid, "warehouse", "Anbarlar")
    party_kind = ledger.add_subconto_kind(cid, "counterparty", "Kontragentlər")
    stock = ledger.add_account(
        cid,
        "41",
        "Mallar",
        subconto=[item_kind, warehouse_kind],
        account_class="asset",
        account_type="inventory",
    )
    procurement = ledger.add_account(
        cid, "15", "Tədarük", account_class="asset", account_type="inventory"
    )
    payable = ledger.add_account(
        cid, "60", "Malsatan", subconto=[party_kind], account_class="liability"
    )
    supplier = ledger.add_subconto_value(cid, party_kind, "Vial Kas")
    broker = ledger.add_subconto_value(cid, party_kind, "UNİTED CUSTOMS")
    customs = ledger.add_subconto_value(cid, party_kind, "Gömrük")
    inventory = Inventory(conn, actor="test")
    unit = inventory.add_unit(cid, "ədəd", "ədəd")
    item = inventory.add_item(cid, "Datçik", unit, stock)
    main = inventory.add_warehouse(cid, "Əsas anbar")
    goods = inventory.post_receipt(
        cid,
        "2026-09-21",
        [ReceiptLine(item, main, "10", "1000")],
        payable,
        [supplier],
        invoice="01261000379327",
        invoice_kind="customs",
    )
    service_doc = inventory.post_receipt(
        cid,
        "2026-09-28",
        [
            ReceiptLine(
                None,
                None,
                None,
                "640",
                "Xidmət YGB №01261000379327",
                expense_account_id=procurement,
            ),
            ReceiptLine(
                None,
                None,
                None,
                "30",
                "Xidmət YGB №11265000255540",
                expense_account_id=procurement,
            ),
        ],
        payable,
        [broker],
    )
    goods_line = inventory.load_document(cid, goods).lines[0].id
    service, other = inventory.load_document(cid, service_doc).lines
    yield Shop(
        conn,
        ledger,
        inventory,
        cid,
        goods,
        goods_line,
        service_doc,
        service.id,
        other.id,
        procurement,
        payable,
        customs,
        main,
        item,
        supplier,
    )
    conn.close()


def balance(shop: Shop, account_code: str) -> tuple[int, int]:
    """(debit, credit) of an account's closing balance."""
    osv = trial_balance(shop.conn, shop.cid, date(2026, 1, 1), date(2026, 12, 31))
    row = next(r for r in osv.rows if r.code == account_code)
    return row.closing_dt, row.closing_ct


def batch(shop: Shop, day: str, *charges: LandedCostCharge) -> int:
    return shop.inventory.create_landed_cost_draft(
        shop.cid, day, [LandedCostTarget(shop.goods_line)], list(charges)
    )


def test_the_service_moves_from_15_to_the_goods_and_no_new_debt_comes(shop):
    """60: 1 000.00 + 670.00 = 1 670.00 before and after. 15: 670.00 - 640.00 = 30.00, what
    is left of the other declaration. 41: 1 000.00 + 640.00 = 1 640.00."""
    assert balance(shop, "60") == (0, 167_000)
    assert balance(shop, "15") == (67_000, 0)
    doc = batch(shop, "2026-09-28", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    assert balance(shop, "60") == (0, 167_000)
    assert balance(shop, "15") == (3_000, 0)
    assert balance(shop, "41") == (164_000, 0)
    left = [(row.line_id, row.left) for row in waiting_lines(shop.conn, shop.cid)]
    assert left == [(shop.other_line, 3_000)]


def test_a_taken_service_says_in_its_posting_what_it_is(shop):
    """No cost item on the line: the card of 15 shows the service's own words."""
    doc = batch(shop, "2026-09-28", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    gl = shop.inventory.load_document(shop.cid, doc).gl_document_id
    memos = shop.conn.execute("SELECT memo FROM postings WHERE document_id = ?", (gl,)).fetchall()
    assert [row["memo"] for row in memos] == ["Xidmət YGB №01261000379327"]


def test_a_service_cannot_be_taken_beyond_what_it_is(shop):
    first = batch(shop, "2026-09-28", LandedCostCharge("600", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, first)
    second = batch(shop, "2026-09-28", LandedCostCharge("41", source_line_id=shop.service_line))
    with pytest.raises(ValidationError, match=r"40.00"):  # 640.00 - 600.00
        shop.inventory.post_document(shop.cid, second)


def test_a_batch_may_be_earlier_than_the_service_and_is_rebuilt(shop):
    """The goods on 21.09, the broker's e-qaimə on 28.09. Posted again from the start, the
    batch comes first, with the purchase out of the sequence: nothing changes. 15: 30.00."""
    doc = batch(shop, "2026-09-21", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    assert balance(shop, "15") == (3_000, 0)
    assert shop.inventory.rebuild_postings(shop.cid, "2026-01-01") == []
    assert balance(shop, "41") == (164_000, 0)


def test_a_purchase_is_not_unposted_from_under_an_earlier_batch(shop):
    doc = batch(shop, "2026-09-21", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    with pytest.raises(ValidationError, match="№"):
        shop.inventory.unpost_document(shop.cid, shop.service_doc)
    assert balance(shop, "41") == (164_000, 0)


def test_a_posted_batch_edited_in_place_takes_a_later_service(shop):
    """A batch typed on 15 and posted on 21.09 takes the service of 28.09 afterwards: its
    postings stay, the service no longer waits."""
    doc = batch(shop, "2026-09-21", LandedCostCharge("640", shop.procurement))
    shop.inventory.post_document(shop.cid, doc)
    line = shop.inventory.load_document(shop.cid, doc).lines[0]
    with shop.inventory.reposting(shop.cid, doc):
        shop.inventory.update_landed_cost_draft(
            shop.cid,
            doc,
            "2026-09-21",
            [LandedCostTarget(shop.goods_line, line_id=line.id)],
            [LandedCostCharge("640", source_line_id=shop.service_line)],
        )
    assert balance(shop, "15") == (3_000, 0)
    assert [row.line_id for row in waiting_lines(shop.conn, shop.cid)] == [shop.other_line]


def test_only_a_service_of_a_purchase_can_be_taken(shop):
    with pytest.raises(ValidationError):
        batch(shop, "2026-09-28", LandedCostCharge("1", source_line_id=shop.goods_line))


def test_a_taken_service_stays_in_its_purchase(shop):
    """Its line cannot go, not even from a draft of the batch."""
    batch(shop, "2026-09-28", LandedCostCharge("640", source_line_id=shop.service_line))
    with pytest.raises(ValidationError):
        shop.inventory.delete_document(shop.cid, shop.service_doc)


def test_a_purchase_posted_again_keeps_the_batch(shop):
    """The purchase is edited in place: a new line before the service renumbers its postings;
    the batch follows the line. 15: 30 + 5 = 35.00 left."""
    doc = batch(shop, "2026-09-30", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    lines = shop.inventory.load_document(shop.cid, shop.service_doc).lines
    new = ReceiptLine(None, None, None, "5", "Əlavə", expense_account_id=shop.procurement)
    kept = [
        ReceiptLine(
            None,
            None,
            None,
            Decimal(line.amount) / 100,
            line.memo,
            line_id=line.id,
            expense_account_id=shop.procurement,
        )
        for line in lines
    ]
    credit = shop.inventory.load_document(shop.cid, shop.service_doc)
    with shop.inventory.reposting(shop.cid, shop.service_doc):
        shop.inventory.update_receipt_draft(
            shop.cid,
            shop.service_doc,
            "2026-09-28",
            [new, *kept],
            shop.payable,
            [credit.lines[0].offset_subconto[0]],
        )
    assert balance(shop, "15") == (3_500, 0)
    assert balance(shop, "41") == (164_000, 0)


def retype_services(shop: Shop, first: str, second: str = "30") -> None:
    """The broker's purchase edited in place: its two services cost `first` and `second`."""
    lines = shop.inventory.load_document(shop.cid, shop.service_doc).lines
    with shop.inventory.reposting(shop.cid, shop.service_doc):
        shop.inventory.update_receipt_draft(
            shop.cid,
            shop.service_doc,
            "2026-09-28",
            [
                ReceiptLine(
                    None,
                    None,
                    None,
                    amount,
                    line.memo,
                    line_id=line.id,
                    expense_account_id=shop.procurement,
                )
                for line, amount in zip(lines, (first, second), strict=True)
            ],
            shop.payable,
            [lines[0].offset_subconto[0]],
        )


def test_a_service_taken_whole_and_made_smaller_takes_its_batch_along(shop):
    """The batch of 30.09 took the whole 640.00; the e-qaimə is corrected to 100.00 (and the
    other service to 100.00): the batch takes 100.00. 41: 1 000 + 100 = 1 100.00; 15: the
    other 100.00; 60: 1 000 + 200 = 1 200.00."""
    doc = batch(shop, "2026-09-30", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    retype_services(shop, "100", "100")
    assert balance(shop, "41") == (110_000, 0)
    assert balance(shop, "15") == (10_000, 0)
    assert balance(shop, "60") == (0, 120_000)


def test_an_earlier_batch_follows_a_service_corrected_later(shop):
    """The user, 2026-11-27: a batch of 10.10 took the whole 33.83 of a broker's purchase of
    30.10; the purchase was corrected to 33.81, the batch kept 33.83, and a sale typed
    before them was refused. Here: the batch of 21.09 took 640.00 of the purchase of 28.09,
    corrected to 638.00. 41: 1 000 + 638 = 1 638.00; 15: 30.00; 60: 1 000 + 668 = 1 668.00;
    posting everything again changes nothing."""
    doc = batch(shop, "2026-09-21", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    retype_services(shop, "638")
    assert balance(shop, "41") == (163_800, 0)
    assert balance(shop, "15") == (3_000, 0)
    assert balance(shop, "60") == (0, 166_800)
    assert shop.inventory.rebuild_postings(shop.cid, "2026-01-01") == []


def test_a_service_grown_leaves_the_rest_waiting_only_if_taken_in_part(shop):
    """Taken whole (640.00) and grown to 650.00 — the batch takes 650.00: 41 = 1 650.00,
    15 = 30.00."""
    doc = batch(shop, "2026-09-21", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    retype_services(shop, "650")
    assert balance(shop, "41") == (165_000, 0)
    assert balance(shop, "15") == (3_000, 0)


@pytest.mark.parametrize("day", ["2026-09-21", "2026-09-30"])
def test_a_service_made_smaller_than_its_taken_part_is_refused(shop, day):
    """600.00 of the 640.00 went into the batch — the user's own figure, it does not follow:
    500.00 is refused, whether the batch is before the purchase or after; the error names
    what the batch takes. 41 stays 1 000 + 600 = 1 600.00, 15 — 40 + 30 = 70.00."""
    doc = batch(shop, day, LandedCostCharge("600", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    with pytest.raises(ValidationError, match=r"600\.00"):
        retype_services(shop, "500")
    assert balance(shop, "41") == (160_000, 0)
    assert balance(shop, "15") == (7_000, 0)
    retype_services(shop, "620")  # still enough: the part stays 600.00, 20 + 30 wait
    assert balance(shop, "41") == (160_000, 0)
    assert balance(shop, "15") == (5_000, 0)


def test_a_purchase_with_a_taken_service_is_not_unposted_under_the_batch(shop):
    doc = batch(shop, "2026-09-30", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    with pytest.raises(ValidationError):
        shop.inventory.unpost_document(shop.cid, shop.service_doc)
    assert balance(shop, "41") == (164_000, 0)


def test_rebuilding_changes_nothing(shop):
    doc = batch(shop, "2026-09-28", LandedCostCharge("640", source_line_id=shop.service_line))
    shop.inventory.post_document(shop.cid, doc)
    assert shop.inventory.rebuild_postings(shop.cid, "2026-01-01") == []


def test_bu_gun_tells_what_waits(shop):
    (row,) = expenses_waiting_a_batch(shop.conn, shop.cid, "2026-10-01")
    assert (row.count, row.amount) == (2, 67_000)
    assert expenses_waiting_a_batch(shop.conn, shop.cid, "2026-09-01") == []


def test_bu_gun_names_an_import_no_expense_has_reached(shop):
    """The declaration of 21.09 has no «Расходы по партии»: «Bu gün» shows 1 import from its
    day on (the user found a December import by chance: its broker's e-qaimə came in
    January). A draft of the batch changes nothing; posted with the 640.00 — silence. The
    broker's own purchase is not an import: never counted."""
    assert imports_without_costs(shop.conn, shop.cid, "2026-09-20") == []
    (row,) = imports_without_costs(shop.conn, shop.cid, "2026-09-21")
    assert (row.count, row.amount, row.place) == (1, None, ("inventory",))
    doc = batch(shop, "2026-09-28", LandedCostCharge("640", source_line_id=shop.service_line))
    assert [r.count for r in imports_without_costs(shop.conn, shop.cid, "2026-10-01")] == [1]
    shop.inventory.post_document(shop.cid, doc)
    assert imports_without_costs(shop.conn, shop.cid, "2026-10-01") == []


def test_a_local_purchase_is_not_an_import(shop):
    """A second purchase of goods by e-qaimə, no declaration: only the import is counted."""
    shop.inventory.post_receipt(
        shop.cid,
        "2026-09-22",
        [ReceiptLine(shop.item, shop.main, "1", "100")],
        shop.payable,
        [shop.supplier],
        invoice="MT2609000001",
    )
    assert [r.count for r in imports_without_costs(shop.conn, shop.cid, "2026-10-01")] == [1]


def test_bu_gun_and_the_button_count_what_came_outside_a_purchase(shop, qtbot):
    """Purchases wait with 640.00 + 30.00; a posting on 15 adds 200.00: 3 rows, 870.00."""
    shop.ledger.post_new(
        shop.cid,
        "2026-09-29",
        [PostingInput(shop.procurement, shop.payable, "200", (), [shop.customs])],
        "Gömrük yığımı",
    )
    (row,) = expenses_waiting_a_batch(shop.conn, shop.cid, "2026-10-01")
    assert (row.count, row.amount) == (3, 87_000)
    page = LandedCostPage(session_of(shop))
    qtbot.addWidget(page)
    assert page.btn_from_gl.text() == tr(
        "+ Ждущие расходы · {n} · {amount}", n=3, amount=money(87_000, blank_zero=False)
    )


def session_of(shop: Shop) -> Session:
    session = Session(
        shop.conn,
        shop.ledger,
        shop.cid,
        "Firma",
        Catalog(shop.conn, shop.cid),
        notify=lambda _message: None,
    )
    session.working_date = date(2026, 9, 30)
    return session


def test_the_window_ticks_what_names_the_declaration(shop, qtbot):
    rows = waiting_expenses(shop.conn, shop.cid)
    dialog = WaitingExpensesDialog(rows, {"01261000379327"})
    qtbot.addWidget(dialog)
    assert [row.line_id for row in dialog.chosen()] == [shop.service_line]
    at = [row.line_id for row in dialog.model.rows].index(shop.other_line)
    dialog.model.setData(
        dialog.model.index(at, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole
    )
    assert {row.line_id for row in dialog.chosen()} == {shop.service_line, shop.other_line}


def test_the_page_takes_a_ticked_service_and_posts_it(shop, qtbot, monkeypatch):
    monkeypatch.setattr(WaitingExpensesDialog, "exec", lambda _self: QDialog.DialogCode.Accepted)
    page = LandedCostPage(session_of(shop))
    qtbot.addWidget(page)
    page.add_waiting({"01261000379327"})
    taken = [row for row in page.charges.rows if row.taken]
    assert [row.amount for row in taken] == [64_000]
    assert not page.charges.editable(page.charges.rows.index(taken[0]), "account")


def test_a_typed_twin_of_a_waiting_service_is_caught(shop, qtbot, monkeypatch):
    """640.00 typed on 60 would be owed twice: taken instead, the debt stays 1 670.00."""
    monkeypatch.setattr(
        page_module.QMessageBox if hasattr(page_module, "QMessageBox") else QMessageBox,
        "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )
    page = LandedCostPage(session_of(shop))
    qtbot.addWidget(page)
    page.targets.add(
        [
            line
            for line in page_module.receipt_line_choices(shop.conn, shop.cid)
            if line.id == shop.goods_line
        ]
    )
    page.charges.rows[:] = [ChargeRow(account_id=shop.payable, amount=64_000)]
    assert page.save(True), page.error.text()
    assert balance(shop, "60") == (0, 167_000)
    assert balance(shop, "15") == (3_000, 0)


def test_the_window_sums_what_is_ticked_and_sorts(qtbot):
    """Ticked 100.00 + 36.20 = 136.20 is shown before it is taken; the oldest comes first,
    a click on «Сумма» sorts by it, another click — the other way (the user, 2026-11-26)."""
    from modern_gl.desktop.landed_cost_page.waiting_expenses import AMOUNT
    from modern_gl.reporting.inventory import WaitingExpense

    def expense(day: str, memo: str, amount: int, line: int) -> WaitingExpense:
        return WaitingExpense(
            day, "SR LOGISTICS", memo, "", 1, (None, None, None), amount, 0, True, line
        )

    rows = [
        expense("2025-12-03", "Terminal", 10_000, 1),
        expense("2025-10-30", "Xidmət haqqı", 3_383, 2),
        expense("2025-12-03", "Qısa idxal", 3_620, 3),
    ]
    dialog = WaitingExpensesDialog(rows)
    qtbot.addWidget(dialog)
    model = dialog.model
    assert [r.memo for r in model.rows] == ["Xidmət haqqı", "Terminal", "Qısa idxal"]
    assert dialog.total.text() == ""
    for row in (1, 2):
        model.setData(model.index(row, 0), Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    assert dialog.total.text() == "Отмечено: 2 на 136.20"
    header = dialog.table.horizontalHeader()
    header.sectionClicked.emit(AMOUNT)
    assert [r.left for r in model.rows] == [3_383, 3_620, 10_000]
    header.sectionClicked.emit(AMOUNT)
    assert [r.left for r in model.rows] == [10_000, 3_620, 3_383]
    assert dialog.total.text() == "Отмечено: 2 на 136.20"
