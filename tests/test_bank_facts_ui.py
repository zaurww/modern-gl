"""What the bank says is a fact (D243), in the windows: a deleted line of the bank stays
among the statement's «Удалённые» — red, crossed out, restored by a right click — a
deletion asks nothing and is taken back by «Undo», and the form of a bank's line shows the
bank's amount. Out of «Удалённые» the deleted lines are not listed, and nothing turns red
(D-new-bank-marked-menu).

Kapital AZN: 10 000.00 from 01.03; 03.03 — 452.00 to ALFA by the bank (reference R1) and
30.00 typed by hand. Both posted: 10 000.00 − 452.00 − 30.00 = 9 518.00.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont

from modern_gl.application.bank import (
    OUT,
    BankLine,
    BankOperationInput,
    StatementLine,
    place_balance,
)
from modern_gl.application.catalog import Catalog
from modern_gl.desktop.bank_operation_page import BankOperationPage
from modern_gl.desktop.bank_page import BankPage
from modern_gl.desktop.session import Session
from modern_gl.desktop.status_filter import ALL, REMOVED
from modern_gl.desktop.theme import P
from tests.helpers.bank_ui import acc, setup_company, type_text, value

DAY = "2026-03-03"


@pytest.fixture
def bank_session(conn, ledger) -> Session:
    cid = setup_company(ledger)
    return Session(conn, ledger, cid, "ООО Банк", Catalog(conn, cid), notify=lambda m: None)


def pay(session, amount: int, *, bank: bool) -> int:
    """A payment to ALFA; `bank` — a line of the bank's statement, else typed by hand."""
    data = BankOperationInput(
        doc_date=DAY,
        direction=OUT,
        account_id=acc(session, "51"),
        subconto=(value(session, "Kapital AZN"),),
        counterparty_id=value(session, "ALFA MMC"),
        lines=(BankLine(acc(session, "60.1"), amount),),
        memo="Аванс",
        reference="R1" if bank else "",
        bank_amount=amount if bank else None,
    )
    return session.ledger.bank.save_bank_operation(
        session.company_id, data, post=True, checked=True
    )


def statement_page(qtbot, session) -> BankPage:
    """The statement of the day; the toasts with «Undo» go to `session.undone`."""
    session.undone = []
    session.notify_undo = lambda text, back: session.undone.append((text, back))
    page = BankPage(session)
    qtbot.addWidget(page)
    account = next(a for a in page.accounts if a.place.name == "Kapital AZN")
    page.open_account(account.place.key)
    page.open_statement(DAY, DAY)
    return page


def balance(session, page: BankPage) -> int:
    place = page.place
    assert place is not None
    return place_balance(session.conn, session.company_id, place, DAY)


def tick_all(page: BankPage) -> None:
    key = page.model.tick_key
    assert key is not None
    page.model.ticked = {key(row) for row in page.model.rows}


def removed_rows(page: BankPage) -> list[StatementLine]:
    """The statement's «Удалённые»: the deleted lines are seen there only."""
    page.status_filter.choose(REMOVED)
    rows = list(page.model.rows)
    assert all(r.status == "removed" for r in rows)
    return rows


def cell(page: BankPage, row: object, role: Qt.ItemDataRole, column: int = 1):
    return page.model.data(page.model.index(page.model.rows.index(row), column), role)


def test_deleting_asks_nothing_and_a_bank_line_stays_crossed_out(qtbot, bank_session):
    """Both lines deleted with Del: 10 000.00 again; the bank's 452.00 stays in the
    statement — red, crossed out, «Удалена» — the hand-typed 30.00 is gone."""
    s = bank_session
    pay(s, 45200, bank=True)
    pay(s, 3000, bank=False)
    page = statement_page(qtbot, s)
    assert balance(s, page) == 951800
    tick_all(page)
    page.delete_selected()  # a question would fail the test: modal dialogs are refused
    assert balance(s, page) == 1000000
    assert page.model.rows == []  # not in the statement's lines: no red there
    assert "удалено строк банка: 1" in page.header.subtitle.text()
    (row,) = removed_rows(page)
    assert (row.status, row.money_out, row.counterparty) == ("removed", 45200, "ALFA MMC")
    texts = [page.model.data(page.model.index(0, c)) for c in range(page.model.columnCount())]
    assert "Удалена" in texts
    assert any("правый щелчок: восстановить" in str(t) for t in texts)
    font = cell(page, row, Qt.ItemDataRole.FontRole)
    assert isinstance(font, QFont) and font.strikeOut() and not font.italic()
    assert cell(page, row, Qt.ItemDataRole.ForegroundRole) == QColor(P.red)
    assert page.reconcile.verdict.objectName() == "warning"  # waiting: amber, not red
    assert "Удалено строк банка: 1 на 452.00" in page.reconcile.verdict.text()
    text, _ = s.undone[-1]
    assert "Удалено операций: 2" in text and "строк банка 1 — в «Удалённых» выписки" in text


def test_undo_brings_both_back(qtbot, bank_session):
    s = bank_session
    pay(s, 45200, bank=True)
    pay(s, 3000, bank=False)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_selected()
    _, back = s.undone[-1]
    back()
    assert balance(s, page) == 951800
    assert [r.status for r in page.model.rows] == ["posted", "posted"]
    assert page.reconcile.verdict.objectName() != "error"


def test_a_right_click_restores_a_removed_line(qtbot, bank_session):
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_selected()
    (row,) = removed_rows(page)
    names = [a[0] for a in page.menu_actions(row) if a is not None]
    assert names == ["Восстановить", "Это дубль — не нужна", "Не этот счёт — убрать"]
    restore = next(a[1] for a in page.menu_actions(row) if a is not None)
    assert callable(restore)
    restore()
    assert removed_rows(page) == []
    assert balance(s, page) == 954800  # 10 000.00 − 452.00


def test_a_duplicate_is_quiet(qtbot, bank_session):
    """Marked a duplicate: grey, not red; the statement says nothing of it."""
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_selected()
    (row,) = removed_rows(page)
    assert row.removal_id is not None
    page.mark_duplicates([row.removal_id], True)
    (row,) = removed_rows(page)
    assert row.duplicate
    assert cell(page, row, Qt.ItemDataRole.ForegroundRole) == QColor(P.secondary)
    assert "Удалено строк банка" not in page.reconcile.verdict.text()
    names = [a[0] for a in page.menu_actions(row) if a is not None]
    assert names == [
        "Восстановить",
        "Не дубль: вернуть в недостающие",
        "Не этот счёт — убрать",
    ]


def test_a_removed_line_opens_no_document(qtbot, bank_session):
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_selected()
    opened: list[int] = []
    page.open_document.connect(opened.append)
    page.drill(removed_rows(page)[0])
    assert opened == []
    assert page.row_postings() is None
    tick_all(page)
    assert page.marked() == ([], 0)  # nothing of it to post, move or delete again


def test_viewing_offers_nothing_to_change(qtbot, bank_session):
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_selected()
    s.read_only = True
    assert page.menu_actions(removed_rows(page)[0]) == []


def test_the_form_shows_the_amount_by_the_bank(qtbot, bank_session):
    """The bank's line: its number and its way are the bank's; 450.00 typed instead of
    452.00 turns the total red and is refused with the bank's amount."""
    s = bank_session
    page = BankOperationPage(s, pay(s, 45200, bank=True))
    qtbot.addWidget(page)
    assert page.reference.isReadOnly()
    assert not page.btn_in.isEnabled() and not page.btn_out.isEnabled()
    assert "по банку 452.00" in page.total.text()
    assert page.total.objectName() != "error"
    type_text(page.line_rows[0].amount, "450")
    assert page.total.objectName() == "error"
    assert not page.save(post=True)
    assert "по банку 452.00, в операции 450.00" in page.error.text()


def test_a_hand_typed_line_has_no_bank_amount_in_the_form(qtbot, bank_session):
    s = bank_session
    page = BankOperationPage(s, pay(s, 3000, bank=False))
    qtbot.addWidget(page)
    assert not page.reference.isReadOnly()
    assert page.btn_in.isEnabled()
    assert "по банку" not in page.total.text()


def test_deleting_in_the_form_is_undone_from_the_toast(qtbot, bank_session):
    s = bank_session
    undo: list = []
    s.notify_undo = lambda text, back: undo.append((text, back))
    page = BankOperationPage(s, pay(s, 45200, bank=True))
    qtbot.addWidget(page)
    page.delete()
    count = "SELECT COUNT(*) FROM bank_operations"
    assert s.conn.execute(count).fetchone()[0] == 0
    text, back = undo[-1]
    assert "строк банка 1 — в «Удалённых» выписки" in text
    back()
    assert s.conn.execute(count).fetchone()[0] == 1


# ---- loaded into the wrong account (D248) --------------------------------------------------


def test_lines_not_of_this_account_go_with_no_trace(qtbot, bank_session):
    """«⋯ → Не этот счёт»: the bank's line is gone, nothing crossed out; «Undo» brings it."""
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    titles = [item[0] for item in page.more_items() if item]
    assert "Не этот счёт — убрать отмеченные" in titles
    tick_all(page)
    page.not_this_account()
    assert page.model.rows == []
    assert balance(s, page) == 1000000
    text, back = s.undone[-1]
    assert text.startswith("Убрано строк банка: 1")
    back()
    assert [r.status for r in page.model.rows] == ["posted"]
    assert balance(s, page) == 954800


def test_a_crossed_out_line_goes_by_its_right_click(qtbot, bank_session):
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_selected()
    (row,) = removed_rows(page)
    action = next(a for a in page.menu_actions(row) if a and a[0] == "Не этот счёт — убрать")
    assert callable(action[1])
    action[1]()
    assert removed_rows(page) == []
    assert "Удалено строк банка" not in page.reconcile.verdict.text()


# ---- the marked lines: one menu, deleted as duplicates (D-new-bank-marked-menu) ------------


def test_the_marked_lines_have_a_menu(qtbot, bank_session):
    """Two lines ticked: «Отмечено: 2» shows, its menu has deleting; a right click on a
    line gives the same; nothing ticked — no button."""
    s = bank_session
    pay(s, 45200, bank=True)
    pay(s, 3000, bank=False)
    page = statement_page(qtbot, s)
    assert page.marked_button.isHidden()
    tick_all(page)
    page.show_post_button()
    assert not page.marked_button.isHidden()
    assert page.marked_button.text() == "Отмечено: 2"
    titles = [item[0] for item in page.marked_items() if item]
    assert "Удалить отмеченные  Del" in titles
    assert "Удалить как дубли — загружены дважды" in titles
    clicked = [a[0] for a in page.menu_actions(page.model.rows[0]) if a]
    assert clicked == titles
    s.read_only = True
    page.show_post_button()
    assert page.marked_button.isHidden()


def test_deleted_as_duplicates_nothing_turns_red(qtbot, bank_session):
    """A file loaded twice: the 452.00 deleted as a duplicate — 10 000.00 again; the
    statement is not waiting for it, its line is grey among «Удалённые»."""
    s = bank_session
    pay(s, 45200, bank=True)
    page = statement_page(qtbot, s)
    tick_all(page)
    page.delete_duplicates()
    assert balance(s, page) == 1000000
    assert "Удалено строк банка" not in page.reconcile.verdict.text()
    text, _ = s.undone[-1]
    assert "строк банка 1 — дубли" in text
    (row,) = removed_rows(page)
    assert row.duplicate
    assert cell(page, row, Qt.ItemDataRole.ForegroundRole) == QColor(P.secondary)
    page.status_filter.choose(ALL)
    assert page.model.rows == []
