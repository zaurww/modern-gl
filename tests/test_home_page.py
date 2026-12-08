"""«Bu gün» (D86): what waits, the money, the rates — figures of the demo company counted
by hand from its trial balance (ОСВ February 2026)."""

from __future__ import annotations

from datetime import date

import pytest
from PySide6.QtCore import Qt

import modern_gl.desktop.main_window  # noqa: F401  modules add their rows of «what waits»
from modern_gl.application.ledger import Ledger, PostingInput
from modern_gl.application.modules.attention import POST_DRAFTS
from modern_gl.application.queries import load_document
from modern_gl.application.workspace import Workspace
from modern_gl.demo_data import create_demo_company
from modern_gl.desktop import theme
from modern_gl.desktop.home_page import HomePage
from modern_gl.desktop.main_window import MainWindow
from modern_gl.domain.errors import LedgerError
from modern_gl.infrastructure.db import connect
from modern_gl.reporting.overview import attention, money, rates
from modern_gl.reporting.reports import trial_balance
from tests.helpers.qt import layout_widget, running_app


@pytest.fixture
def ledger():
    conn = connect(":memory:")
    led = Ledger(conn)
    create_demo_company(led)
    return led


def cid(led: Ledger) -> int:
    return led.conn.execute("SELECT id FROM companies").fetchone()["id"]


def test_what_waits_on_the_day(ledger):
    c = cid(ledger)
    rows = {r.text: r for r in attention(ledger.conn, c, "2026-02-28")}
    drafts = rows["Черновики в журнале"]
    assert (drafts.count, drafts.place, drafts.action) == (1, ("journal",), POST_DRAFTS)
    # MT2601001842: 1 200.00 + ƏDV 216.00 = 1 416.00, nothing paid on its number; 1 000.00
    # paid to Alfa on 15.01 without one — 416.00 is what is really owed (ОСВ 60, Alfa)
    unpaid = rows["Неоплаченные e-qaimə поставщиков"]
    assert (unpaid.count, unpaid.amount) == (1, 41600)
    # the draft «Аренда за март» is dated 28.02: on the 27th nothing waits in the journal
    assert "Черновики в журнале" not in {r.text for r in attention(ledger.conn, c, "2026-02-27")}


def test_money_is_the_cash_and_bank_balances(ledger):
    c = cid(ledger)
    shown = {(m.account_code, m.name): m.balance for m in money(ledger.conn, c, "2026-02-28")}
    # ОСВ 28.02: 50 — 1 750.00 Dt; 51 — 7 580.00 Dt (9 000 + 1 180 − 2 600)
    assert shown == {("50", "Касса"): 175000, ("51", "Основной расчётный счёт"): 758000}
    # 31.01: 51 — 9 000.00, 50 — nothing moved yet
    january = {m.account_code: m.balance for m in money(ledger.conn, c, "2026-01-31")}
    assert january == {"51": 900000}


def test_rates_offer_usd_and_eur_first(ledger):
    c = cid(ledger)
    shown = rates(ledger.conn, c, "2026-02-28")
    assert [r.code for r in shown][:2] == ["USD", "EUR"]
    assert all(r.rate is None and not r.of_the_day for r in shown)


def test_post_drafts_posts_and_leaves_what_cannot_post(ledger):
    c = cid(ledger)
    acc = ledger.account_id
    bad = ledger.create_draft(  # 26 needs its cost item: this one cannot post
        c, "2026-02-20", [PostingInput(acc(c, "26"), acc(c, "50"), "10")], "Без статьи"
    )
    posted, left = ledger.post_drafts(c, "2026-02-28")
    assert len(posted) == 1 and [n for n, _ in left] == [load_document(ledger.conn, c, bad).number]
    assert load_document(ledger.conn, c, bad).status == "draft"
    osv = {r.code: r for r in trial_balance(ledger.conn, c, "2026-02-01", "2026-02-28").rows}
    assert osv["26"].turnover_dt == 55000 + 40000  # + the rent of March, 400.00
    rows = {r.text: r for r in attention(ledger.conn, c, "2026-02-28")}
    assert rows["Черновики в журнале"].count == 1  # the one left
    assert rows["Неоплаченные e-qaimə поставщиков"].amount == 41600 + 40000


def test_undo_of_post_all_is_one_scenario(ledger):
    """«Провести все» posts the demo's draft №13; №12 (posted) is reversed by a storno:
    undoing both is refused for №12 — and №13 stays posted too, nothing half undone."""
    c = cid(ledger)
    posted, _ = ledger.post_drafts(c, "2026-02-28")
    assert posted == [13]
    ledger.reverse(c, 12, "2026-02-28")
    with pytest.raises(LedgerError):
        ledger.unpost_documents(c, [13, 12])
    assert load_document(ledger.conn, c, 13).status == "posted"
    ledger.unpost_documents(c, [13])
    assert load_document(ledger.conn, c, 13).status == "draft"


@pytest.fixture
def window(qtbot, tmp_path, make_demo):
    make_demo(tmp_path / "ДЕМО ООО.gl")
    theme.apply(running_app())
    win = MainWindow(Workspace(tmp_path))
    qtbot.addWidget(win)
    win.start()
    assert win.session is not None
    win.session.working_date = date(2026, 2, 28)
    win.show()
    yield win
    win.shutdown()


def home(window) -> HomePage:
    window.show_place(("home",))
    page = window.stack.currentWidget()
    assert isinstance(page, HomePage)
    return page


def test_home_opens_first_and_shows_the_three_lists(window):
    assert isinstance(window.stack.currentWidget(), HomePage)
    page = home(window)
    texts = [[ln.text.text() for ln in s.lines] for s in page.sections]
    assert texts[0] == ["Черновики в журнале", "Неоплаченные e-qaimə поставщиков"]
    assert texts[1] == ["Касса", "Основной расчётный счёт"]
    assert [ln.figure.text() for ln in page.sections[1].lines] == ["1 750.00", "7 580.00"]
    assert texts[2][:2] == ["USD", "EUR"]


def test_refresh_leaves_no_old_lists_on_the_page(window, qtbot):
    page = home(window)
    old = list(page.sections)
    page.refresh()
    assert all(s.isHidden() for s in old)  # at once, not when Qt deletes them
    assert len(page.sections) == 4 and not set(page.sections) & set(old)
    qtbot.waitUntil(lambda: all(s.isVisible() for s in page.sections))


def test_a_line_opens_its_place(window, qtbot):
    page = home(window)
    qtbot.mouseClick(page.sections[0].lines[0], Qt.MouseButton.LeftButton)
    assert window.stack.currentWidget().title() == "Журнал"


def test_post_all_then_undo(window):
    page = home(window)
    page.post_drafts()
    s = window.session
    assert window.toast.message() == "Проведено документов: 1"
    assert [ln.text.text() for ln in home(window).sections[0].lines] == [
        "Неоплаченные e-qaimə поставщиков"
    ]
    window.toast.undo_button.click()
    drafts = s.conn.execute("SELECT COUNT(*) FROM documents WHERE status = 'draft'").fetchone()
    assert drafts[0] == 1
    assert home(window).sections[0].lines[0].text.text() == "Черновики в журнале"


def test_viewing_and_stock_only(window):
    window.session.read_only = True
    page = home(window)
    page.refresh()
    post = layout_widget(page.sections[0].lines[0].buttons, 0)
    assert post.isHidden()
    window.session.read_only = False
    window.set_stock_only(True)
    page = home(window)
    # what waits, the rates and the backup (D97): no books, no money list
    assert len(page.sections) == 3


def test_a_manat_account_keeps_no_currency_of_the_other_side(ledger):
    """Dt 52 (USD) / Kt 51 (manat) 170.00 = 100.00 USD: the dollars belong to 52 only —
    51 is not «USD −100» (the currency is read on the side that keeps it, as in ОСВ)."""
    c = cid(ledger)
    bank = ledger.conn.execute(
        "SELECT dt_sc1 FROM postings WHERE company_id = ? AND debit_account_id = ?"
        " AND dt_sc1 IS NOT NULL",
        (c, ledger.account_id(c, "51")),
    ).fetchone()[0]
    a52 = ledger.account_id(c, "52")
    kind = ledger.conn.execute("SELECT sc1_kind_id FROM accounts WHERE id = ?", (a52,)).fetchone()
    dollars = ledger.add_subconto_value(c, kind[0], "Kapital Bank USD")
    line = PostingInput(
        a52,
        ledger.account_id(c, "51"),
        "170",
        debit_subconto=(dollars,),
        credit_subconto=(bank,),
        currency_id=ledger.currency_id(c, "USD"),
        currency_amount="100",
    )
    ledger.post_new(c, "2026-02-20", [line], "Покупка долларов")
    shown = {
        m.account_code: (m.balance, m.currency, m.currency_balance)
        for m in money(ledger.conn, c, "2026-02-28")
    }
    # 51: 7 580.00 − 170.00 = 7 410.00, manat only; 52: 170.00 = 100.00 USD
    assert shown["51"] == (741000, "", None)
    assert shown["52"] == (17000, "USD", 10000)


def usd_draft(s) -> None:
    """A draft of 10.02 in dollars (100.00 USD = 170.00 ₼): the demo has no rates."""
    led, c = s.ledger, s.company_id
    usd = led.currency_id(c, "USD")
    line = PostingInput(
        led.account_id(c, "52"),
        led.account_id(c, "80"),
        "170",
        currency_id=usd,
        currency_amount="100",
    )
    led.create_draft(c, "2026-02-10", [line], "Доллары")


def test_days_of_currency_operations_without_a_rate(ledger):
    """The draft of 10.02 in USD: no rate of that day — one day; the rate set — none;
    before 10.02 nothing is said."""
    from modern_gl.application.currencies import days_needing_rates
    from modern_gl.application.modules.attention import LOAD_RATES
    from modern_gl.domain.currency import parse_rate

    c = cid(ledger)
    usd = ledger.currency_id(c, "USD")
    line = PostingInput(
        ledger.account_id(c, "52"),
        ledger.account_id(c, "80"),
        "170",
        currency_id=usd,
        currency_amount="100",
    )
    ledger.create_draft(c, "2026-02-10", [line], "Доллары")
    assert days_needing_rates(ledger.conn, c, "2026-02-28") == ["2026-02-10"]
    assert days_needing_rates(ledger.conn, c, "2026-02-09") == []
    rows = {r.text: r for r in attention(ledger.conn, c, "2026-02-28")}
    row = rows["Нет курса ЦБА на дни операций в валюте"]
    assert (row.count, row.place, row.action) == (1, ("currencies",), LOAD_RATES)
    ledger.set_rate(c, "USD", "2026-02-10", parse_rate("1.7"))
    assert days_needing_rates(ledger.conn, c, "2026-02-28") == []


def test_the_missing_rates_are_loaded_from_bu_gun(window, qtbot):
    s = window.session
    usd_draft(s)
    asked: list[date] = []
    s.fetch_rates = lambda day: asked.append(day) or {"USD": (1_700_000, 1)}
    page = home(window)
    page.refresh()
    texts = [ln.text.text() for ln in page.sections[0].lines]
    assert "Нет курса ЦБА на дни операций в валюте" in texts
    page.load_missing_rates()
    qtbot.waitUntil(lambda: page.rates_run is None, timeout=5000)
    assert asked == [date(2026, 2, 10)]
    texts = [ln.text.text() for ln in home(window).sections[0].lines]
    assert "Нет курса ЦБА на дни операций в валюте" not in texts
