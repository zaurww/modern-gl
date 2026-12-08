"""The search of the bank's lines and the changes to the marked ones (D-new-bank-search).

Kapital AZN has 10 000.00 from 01.03 (the founder's money). Imported as «Прочее» on 76.5,
on the counterparty «Неопознанные» — the bank names the other side:
  A, 02.03, posted: 1 500.00 out, «AZERSUN HOLDING MMC», VÖEN 1700000001
  B, 03.03, draft:    300.00 out, the same
  C, 03.03, posted: 1 500.00 out to 26, «Bina MMC», rent
The balance: 10 000.00 − 1 500.00 − 1 500.00 = 7 000.00 (a draft does not move it).
«azersun» finds A and B: out 1 500.00 + 300.00 = 1 800.00; «azersun 1500» — A alone.
"""

from __future__ import annotations

import json
from datetime import date

import pytest
from PySide6.QtWidgets import QDialog

from modern_gl.application.bank import (
    CUSTOMER,
    OTHER,
    OUT,
    SUPPLIER,
    TRANSFER,
    BankLine,
    BankOperationInput,
    bank_places,
    load_bank_operation,
    place_balance,
)
from modern_gl.application.catalog import Catalog
from modern_gl.desktop.bank_page import BankPage
from modern_gl.desktop.bank_page.bulk_dialog import BulkChangeDialog
from modern_gl.desktop.session import Session
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr
from tests.helpers.bank_ui import acc, setup_company, type_text, value
from tests.helpers.uniform_entry import shown


@pytest.fixture
def bank(conn, ledger) -> Session:
    cid = setup_company(ledger)
    s = Session(conn, ledger, cid, "ООО Банк", Catalog(conn, cid), notify=lambda m: None)
    s.working_date = date(2026, 3, 5)
    return s


def out(s: Session, day: str, amount: int, account: str, party: str, tin: str, *, post: bool):
    data = BankOperationInput(
        doc_date=day,
        direction=OUT,
        account_id=acc(s, "51"),
        subconto=(value(s, "Kapital AZN"),),
        lines=(
            BankLine(acc(s, account), amount, (value(s, "Прочие"),) if account == "26" else ()),
        ),
        counterparty_id=value(s, "Неопознанные") if account == "76.5" else None,
        memo=f"Ödəniş {party}",
        party_name=party,
        party_tin=tin,
    )
    return s.ledger.bank.save_bank_operation(s.company_id, data, post=post)


@pytest.fixture
def ops(bank) -> tuple[int, int, int]:
    add_value(bank, "counterparty", "Неопознанные")
    add_value(bank, "cost_item", "Прочие")
    a = out(bank, "2026-03-02", 150_000, "76.5", "AZERSUN HOLDING MMC", "1700000001", post=True)
    b = out(bank, "2026-03-03", 30_000, "76.5", "AZERSUN HOLDING MMC", "1700000001", post=False)
    c = out(bank, "2026-03-03", 150_000, "26", "Bina MMC", "", post=True)
    return a, b, c


def add_value(s: Session, kind: str, name: str, owner: int | None = None) -> int:
    kind_id = s.ledger.subconto_kind_id(s.company_id, kind)
    made = s.ledger.add_subconto_value(s.company_id, kind_id, name, owner_id=owner)
    s.catalog.reload()
    return made


def balance(s: Session) -> int:
    place = next(
        p for p in bank_places(s.conn, s.company_id) if p.value_id == value(s, "Kapital AZN")
    )
    return place_balance(s.conn, s.company_id, place, "2026-03-31")


def debit(s: Session, code: str) -> int:
    row = s.conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM postings WHERE company_id = ? "
        "AND debit_account_id = ?",
        (s.company_id, acc(s, code)),
    ).fetchone()
    return row[0]


def lines_page(qtbot, session) -> BankPage:
    page = shown(qtbot, BankPage(session))
    azn = next(r for r in page.model.rows if getattr(r, "title", "") == "Kapital AZN")
    page.open_account(azn.place.key)
    page.view_buttons["lines"].click()
    return page


def numbers(page: BankPage) -> list[int]:
    return [r.document_id for r in page.model.rows]


# ---- the scenarios ----------------------------------------------------------------------


def test_another_counterparty_on_the_marked(bank, ops):
    a, b, _c = ops
    cid = bank.company_id
    azersun = add_value(bank, "counterparty", "Azersun Holding")
    assert bank.ledger.bank.change_counterparty(cid, [a, b], azersun) == 2
    for op_id, status in ((a, "posted"), (b, "draft")):
        op = load_bank_operation(bank.conn, cid, op_id)
        assert (op.counterparty_id, op.status, op.kind) == (azersun, status, OTHER)
        assert op.lines[0].subconto[0] == azersun  # 76.5: counterparty, contract
        assert op.party_name == "AZERSUN HOLDING MMC"  # the bank's fact stays
    row = bank.conn.execute(
        "SELECT dt_sc1 FROM postings p JOIN bank_operations o ON o.document_id = p.document_id "
        "WHERE o.id = ?",
        (a,),
    ).fetchone()
    assert row[0] == azersun  # the posted one is posted again
    assert balance(bank) == 700_000
    # the same again: nothing to change
    assert bank.ledger.bank.change_counterparty(cid, [a, b], azersun) == 0
    trail = [
        json.loads(r[0])
        for r in bank.conn.execute(
            "SELECT details FROM audit_events WHERE entity = 'bank_operation' "
            "AND action = 'update' AND entity_id IN (?, ?)",
            (a, b),
        )
    ]
    assert {"counterparty": [value(bank, "Неопознанные"), azersun]} in trail


def test_a_contract_of_the_former_counterparty_is_cleared(bank, ops):
    """ALFA's «Договор 1» on A: given to Azersun, A has no contract left."""
    a, _b, _c = ops
    cid = bank.company_id
    alfa, contract = value(bank, "ALFA MMC"), value(bank, "Договор 1")
    bank.ledger.bank.change_counterparty(cid, [a], alfa)
    assert bank.ledger.bank.change_line_value(cid, [a], contract) == 1
    assert load_bank_operation(bank.conn, cid, a).lines[0].subconto[:2] == (alfa, contract)
    azersun = add_value(bank, "counterparty", "Azersun Holding")
    bank.ledger.bank.change_counterparty(cid, [a], azersun)
    assert load_bank_operation(bank.conn, cid, a).lines[0].subconto[:2] == (azersun, None)


def test_another_kind_moves_the_lines_to_its_account(bank, ops):
    """«Прочее» → «Поставщик»: 76.5 → 60.1 with the counterparty; A is posted again —
    Dt 60.1 1 500.00 (B is a draft), the balance stays 7 000.00. C, posted without a
    counterparty, cannot be on 60.1: with C marked too nothing changes at all."""
    a, b, c = ops
    cid = bank.company_id
    azersun = add_value(bank, "counterparty", "Azersun Holding")
    bank.ledger.bank.change_counterparty(cid, [a, b], azersun)
    with pytest.raises(LedgerError):
        bank.ledger.bank.change_kind(cid, [a, b, c], SUPPLIER)
    assert load_bank_operation(bank.conn, cid, a).kind == OTHER
    assert debit(bank, "60.1") == 0
    assert bank.ledger.bank.change_kind(cid, [a, b], SUPPLIER) == 2
    for op_id in (a, b):
        op = load_bank_operation(bank.conn, cid, op_id)
        assert (op.kind, op.lines[0].account_id) == (SUPPLIER, acc(bank, "60.1"))
        assert op.lines[0].subconto[0] == azersun
    assert load_bank_operation(bank.conn, cid, c).lines[0].account_id == acc(bank, "26")
    assert debit(bank, "60.1") == 150_000  # A; B is a draft
    assert debit(bank, "76.5") == 0
    assert balance(bank) == 700_000
    # «Покупатель»: 60.1 is not of its type — the line goes to 62.1
    assert bank.ledger.bank.change_kind(cid, [b], CUSTOMER) == 1
    assert load_bank_operation(bank.conn, cid, b).lines[0].account_id == acc(bank, "62.1")
    # «Прочее» keeps the lines where they are
    assert bank.ledger.bank.change_kind(cid, [a], OTHER) == 1
    assert load_bank_operation(bank.conn, cid, a).lines[0].account_id == acc(bank, "60.1")


def test_a_transfer_is_not_changed_at_once(bank, ops):
    with pytest.raises(LedgerError):
        bank.ledger.bank.change_kind(bank.company_id, [ops[0]], TRANSFER)


def test_an_expense_item_or_a_contract_on_the_marked(bank, ops):
    """«Аренда» goes to C alone (26 keeps cost items, 76.5 does not); a contract of ALFA
    is refused for Azersun's payments; a common one is taken by both."""
    a, b, c = ops
    cid = bank.company_id
    rent = add_value(bank, "cost_item", "Аренда")
    assert bank.ledger.bank.change_line_value(cid, [a, c], rent) == 1
    assert load_bank_operation(bank.conn, cid, c).lines[0].subconto[0] == rent
    assert load_bank_operation(bank.conn, cid, a).lines[0].subconto[0] == value(
        bank, "Неопознанные"
    )
    assert debit(bank, "26") == 150_000  # the amount stays
    azersun = add_value(bank, "counterparty", "Azersun Holding")
    bank.ledger.bank.change_counterparty(cid, [a, b], azersun)
    with pytest.raises(LedgerError):
        bank.ledger.bank.change_line_value(cid, [a, b], value(bank, "Договор 1"))
    common = add_value(bank, "contract", "Общий договор")
    assert bank.ledger.bank.change_line_value(cid, [a, b], common) == 2
    assert load_bank_operation(bank.conn, cid, b).lines[0].subconto[:2] == (azersun, common)


def test_one_in_the_closed_period_keeps_them_all(bank, ops):
    a, b, _c = ops
    cid = bank.company_id
    bank.ledger.set_closed_through(cid, "2026-03-02")
    azersun = add_value(bank, "counterparty", "Azersun Holding")
    with pytest.raises(LedgerError):
        bank.ledger.bank.change_counterparty(cid, [b, a], azersun)
    assert load_bank_operation(bank.conn, cid, b).counterparty_id == value(bank, "Неопознанные")


# ---- the page ---------------------------------------------------------------------------


def test_the_search_filters_what_was_read(qtbot, bank, ops):
    a, b, c = ops
    page = lines_page(qtbot, bank)
    assert len(page.model.rows) == 4  # the opening document and the three
    type_text(page.search, "azersun")
    assert sorted(numbers(page)) == sorted(
        load_bank_operation(bank.conn, bank.company_id, x).document_id for x in (a, b)
    )
    assert (
        tr(
            "Найдено: {n} · приход {money_in} · расход {money_out}",
            n=2,
            money_in="0.00",
            money_out="1 800.00",
        )
        in page.found.summary.text()
    )
    type_text(page.search, "azersun 1500")
    assert numbers(page) == [load_bank_operation(bank.conn, bank.company_id, a).document_id]
    type_text(page.search, "1700000001")  # the VÖEN the bank names
    assert len(page.model.rows) == 2
    type_text(page.search, "-azersun")
    assert len(page.model.rows) == 2  # the opening document and C
    type_text(page.search, "nothing like it")
    assert page.model.rows == [] and page.stack.currentWidget() is page.table
    page.search.clear()
    assert len(page.model.rows) == 4
    assert c


def test_the_found_are_ticked_and_changed_at_once(qtbot, bank, ops, monkeypatch):
    a, b, _c = ops
    told: list[str] = []
    bank.notify = told.append
    azersun = add_value(bank, "counterparty", "Azersun Holding")
    page = lines_page(qtbot, bank)
    assert page.found.isHidden()  # no search: nothing found to tick
    type_text(page.search, "azersun")
    assert not page.found.tick.isHidden()
    assert page.found.tick.text() == tr("Отметить найденные: {n}", n=2)
    page.found.tick.click()
    assert len(page.model.ticked) == 2 and page.found.tick.isHidden()
    texts = [i[0] for i in page.more_items() if i]
    assert tr("Сменить контрагента у отмеченных…") in texts

    def accept(self: BulkChangeDialog) -> QDialog.DialogCode:
        self.choice.setCurrentIndex(self.choice.findData(azersun))
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(BulkChangeDialog, "exec", accept)
    page.change_counterparty_selected()
    assert told[-1] == tr("Изменено операций: {n}", n=2)
    for op_id in (a, b):
        assert load_bank_operation(bank.conn, bank.company_id, op_id).counterparty_id == azersun
    assert page.model.ticked == set()

    def supplier(self: BulkChangeDialog) -> QDialog.DialogCode:
        self.choice.setCurrentIndex(self.choice.findData(SUPPLIER))
        return QDialog.DialogCode.Accepted

    page.model.tick_all(True)
    monkeypatch.setattr(BulkChangeDialog, "exec", supplier)
    page.change_kind_selected()
    assert load_bank_operation(bank.conn, bank.company_id, b).kind == SUPPLIER


def test_esc_takes_the_search_away_first(qtbot, bank, ops):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    page = lines_page(qtbot, bank)
    type_text(page.search, "azersun")
    QTest.keyClick(page, Qt.Key.Key_Escape)
    assert page.search.text() == "" and page.level == "journal"


def test_viewing_only_changes_nothing(qtbot, bank, ops):
    bank.read_only = True
    page = lines_page(qtbot, bank)
    type_text(page.search, "azersun")
    assert len(page.model.rows) == 2  # the search is reading: it stays
    assert page.found.tick.isHidden()
    texts = [i[0] for i in page.more_items() if i]
    assert tr("Сменить контрагента у отмеченных…") not in texts
