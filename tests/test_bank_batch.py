"""The marked drafts of a bank statement posted at once, and the status filter of the lists.

Kapital AZN has 10 000.00 from 01.03. On it:
  posted before: 50.00 out to 70                      → 9 950.00
  draft A, 02.03: 100.00 out to 70 (the import's note «ждёт»)
  draft B, 03.03: 250.00 out to 70
  draft C, 03.03:  40.00 out, no account — cannot post
A and B posted at once: 9 950.00 − 100.00 − 250.00 = 9 600.00; C stays a draft, with why.
«Undo»: A and B are drafts again, A with its note; the balance is 9 950.00 again.
"""

from __future__ import annotations

from datetime import date

import pytest
from PySide6.QtCore import Qt

from modern_gl.application.bank import (
    OUT,
    BankLine,
    BankOperationInput,
    bank_places,
    load_bank_operation,
    place_balance,
    statement,
)
from modern_gl.application.catalog import Catalog
from modern_gl.desktop.bank_page import BankPage
from modern_gl.desktop.bank_page.actions import ACCOUNTS
from modern_gl.desktop.session import Session
from modern_gl.desktop.status_filter import ALL, DRAFTS, POSTED
from modern_gl.i18n import tr
from tests.helpers.bank_ui import acc, setup_company, value
from tests.helpers.uniform_entry import shown

pytestmark = pytest.mark.questions("Yes")


@pytest.fixture
def bank(conn, ledger) -> Session:
    cid = setup_company(ledger)
    s = Session(conn, ledger, cid, "ООО Банк", Catalog(conn, cid), notify=lambda m: None)
    s.working_date = date(2026, 3, 5)
    return s


def out(session: Session, day: str, amount: int, account: str | None, *, post: bool) -> int:
    data = BankOperationInput(
        doc_date=day,
        direction=OUT,
        account_id=acc(session, "51"),
        subconto=(value(session, "Kapital AZN"),),
        lines=(BankLine(acc(session, account) if account else None, amount),),
        memo="выплата",
    )
    return session.ledger.bank.save_bank_operation(session.company_id, data, post=post)


def place(session: Session):
    places = bank_places(session.conn, session.company_id)
    return next(p for p in places if p.value_id == value(session, "Kapital AZN"))


def balance(session: Session) -> int:
    return place_balance(session.conn, session.company_id, place(session), "2026-03-31")


def note(session: Session, operation_id: int) -> str:
    return session.conn.execute(
        "SELECT note FROM bank_operations WHERE id = ?", (operation_id,)
    ).fetchone()["note"]


@pytest.fixture
def drafts(bank) -> tuple[int, int, int, int]:
    before = out(bank, "2026-03-02", 5_000, "70", post=True)
    a = out(bank, "2026-03-02", 10_000, "70", post=False)
    b = out(bank, "2026-03-03", 25_000, "70", post=False)
    c = out(bank, "2026-03-03", 4_000, None, post=False)
    bank.ledger.bank._set_note(bank.company_id, a, "ждёт")
    return before, a, b, c


def test_marked_drafts_post_at_once_and_go_back(bank, drafts):
    before, a, b, c = drafts
    cid, module = bank.company_id, bank.ledger.bank
    assert balance(bank) == 995_000
    done = module.post_bank_operations(cid, [c, b, a, before])
    assert done.posted == [a, b]  # earliest first; the posted one is not touched
    [(number, why)] = done.failed
    assert number == load_bank_operation(bank.conn, cid, c).number and why
    assert balance(bank) == 960_000
    for op in (a, b):
        loaded = load_bank_operation(bank.conn, cid, op)
        assert (loaded.status, loaded.checked) == ("posted", True)
    assert load_bank_operation(bank.conn, cid, c).status == "draft"
    assert note(bank, a) == "" and done.notes == {a: "ждёт"}

    back = module.unpost_bank_operations(cid, done.posted, done.notes)
    assert back.posted == [b, a] and not back.failed
    assert balance(bank) == 995_000
    assert load_bank_operation(bank.conn, cid, a).status == "draft"
    assert note(bank, a) == "ждёт"
    assert load_bank_operation(bank.conn, cid, before).status == "posted"


def test_a_closed_period_keeps_the_posted_ones(bank, drafts):
    _before, a, b, _c = drafts
    cid, module = bank.company_id, bank.ledger.bank
    done = module.post_bank_operations(cid, [a, b])
    bank.ledger.set_closed_through(cid, "2026-03-02")
    back = module.unpost_bank_operations(cid, done.posted)
    assert back.posted == [b]  # 03.03 is open; 02.03 is closed
    assert [n for n, _ in back.failed] == [load_bank_operation(bank.conn, cid, a).number]


def lines_page(qtbot, session) -> BankPage:
    page = shown(qtbot, BankPage(session))
    azn = next(r for r in page.model.rows if getattr(r, "title", "") == "Kapital AZN")
    page.open_account(azn.place.key)
    page.view_buttons["lines"].click()
    return page


def statuses(page: BankPage) -> list[str]:
    return [r.status for r in page.model.rows]


def test_the_page_posts_the_marked_drafts_and_undoes(qtbot, bank, drafts):
    told: list[str] = []
    undo = []
    bank.notify = told.append
    bank.notify_undo = lambda text, back: (told.append(text), undo.append(back))
    page = lines_page(qtbot, bank)
    # 01.03 opening document, then the four of the test
    assert statuses(page) == ["posted", "posted", "draft", "draft", "draft"]
    page.table.selectAll()
    assert page.post_button.isHidden()  # selected lines are not marked: the ticks are
    page.model.tick_all(True)
    assert not page.post_button.isHidden()
    assert page.post_button.text() == tr("Провести: {n}", n=3)
    page.post_button.click()
    assert told == [tr("Проведено: {n}", n=2)]
    assert statuses(page).count("draft") == 1 and balance(bank) == 960_000
    undo[0]()
    assert told[-1] == tr("Возвращено в черновики: {n}", n=2)
    assert statuses(page).count("draft") == 3 and balance(bank) == 995_000
    assert tr("Провести отмеченные") in [i[0] for i in page.more_items() if i]


def test_the_bank_lines_are_filtered_by_status(qtbot, bank, drafts):
    page = lines_page(qtbot, bank)
    assert not page.status_filter.isHidden()
    page.status_filter.choose(DRAFTS)
    assert statuses(page) == ["draft"] * 3
    page.status_filter.choose(POSTED)
    assert statuses(page) == ["posted"] * 2
    # the balance of a line is its own, whatever is hidden: 10 000.00 − 50.00
    assert page.model.rows[-1].balance == 995_000
    page.status_filter.choose(ALL)
    assert len(page.model.rows) == 5
    page.go("accounts")
    assert page.status_filter.isHidden()  # accounts have no status


def test_a_statement_with_none_of_the_status_is_not_called_empty(qtbot, bank):
    out(bank, "2026-03-02", 5_000, "70", post=True)
    page = lines_page(qtbot, bank)
    page.status_filter.choose(DRAFTS)
    assert page.model.rows == [] and page.stack.currentWidget() is page.table
    st = statement(bank.conn, bank.company_id, place(bank), "2026-03-01", "2026-03-31")
    assert len(st.lines) == 2  # they are there, only not shown


def test_one_ticked_draft_is_posted_alone(qtbot, bank, drafts):
    """A tick on one draft: «Провести: 1» posts it, the other two stay drafts (one
    selected row was «only the cursor», and a single draft could not be posted from the
    list). The lists above the lines — accounts, statements — have no ticks."""
    bank.notify = lambda text: None
    bank.notify_undo = lambda text, back: None
    page = lines_page(qtbot, bank)
    row = statuses(page).index("draft")
    index = page.model.index(row, 0)
    assert index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Unchecked
    page.model.setData(index, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole)
    assert page.post_button.text() == tr("Провести: {n}", n=1)
    page.post_button.click()
    assert statuses(page).count("draft") == 2
    assert page.model.ticked == set() and page.post_button.isHidden()
    page.go(ACCOUNTS)
    assert page.model.tick_key is None


def test_the_marked_posted_lines_go_back_to_drafts_and_undo(qtbot, bank, drafts):
    """«Вернуть отмеченные в черновики»: A and B posted, then all the lines ticked — the
    three posted bank operations (the earlier 50.00, A, B) are drafts again, the opening
    document is not a bank operation and stays: 10 000.00 on the account. «Undo» posts
    them again: 10 000.00 − 50.00 − 100.00 − 250.00 = 9 600.00."""
    _before, a, b, _c = drafts
    bank.ledger.bank.post_bank_operations(bank.company_id, [a, b])
    told: list[str] = []
    undo = []
    bank.notify = told.append
    bank.notify_undo = lambda text, back: (told.append(text), undo.append(back))
    page = lines_page(qtbot, bank)
    assert statuses(page) == ["posted"] * 4 + ["draft"]
    assert tr("Вернуть отмеченные в черновики") in [i[0] for i in page.more_items() if i]
    page.model.tick_all(True)
    page.unpost_selected()
    assert told == [tr("Возвращено в черновики: {n}", n=3)]
    assert statuses(page) == ["posted"] + ["draft"] * 4
    assert balance(bank) == 1_000_000
    assert page.model.ticked == set()
    undo[0]()
    assert statuses(page) == ["posted"] * 4 + ["draft"]
    assert balance(bank) == 960_000


def test_nothing_posted_marked_says_so(qtbot, bank, drafts):
    told: list[str] = []
    bank.notify = told.append
    page = lines_page(qtbot, bank)
    page.unpost_selected()
    assert told == [tr("Отметьте проведённые банковские операции галочкой")]
