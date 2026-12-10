"""«Удалить загруженное за период»: the portal's 01–02.10.2026 (`tests/helpers/vat_deposit`)
loaded, deleted and loaded again. Hand-calculated:

  loaded 01–02.10: 01.10 594.00, 02.10 12.44 and 940.00 (the later days only count the
                   balance back); the load of 01–02.10 is remembered
  typed by hand:   02.10 5.00 to the budget — not the bank's, it stays
  deleted 01–02.10: the three loaded ones, for good — none listed as removed (2026-12-10:
                   days of red lines only after it); the load is forgotten
  loaded again:    the three come back, nothing is left listed as removed
"""

from __future__ import annotations

from modern_gl.application.bank import OUT, TAX, BankLine, BankOperationInput
from modern_gl.application.bank.deposit_import import portal_loads
from modern_gl.application.bank.removals import removed_lines
from modern_gl.application.bank.statements import bank_statements
from modern_gl.domain.errors import LedgerError
from tests.helpers.vat_deposit import operations


def loaded(ledger, cid) -> list[tuple[str, int]]:
    return [
        (r["doc_date"], r["bank_amount"])
        for r in ledger.conn.execute(
            "SELECT d.doc_date, o.bank_amount FROM bank_operations o "
            "JOIN documents d ON d.id = o.document_id WHERE o.company_id = ? "
            "ORDER BY d.doc_date, o.bank_amount",
            (cid,),
        )
    ]


def test_the_loaded_lines_of_the_period_go_and_come_back(ledger, deposit_firm):
    cid, place, acc = deposit_firm["cid"], deposit_firm["place"], deposit_firm["acc"]
    ledger.bank.import_vat_deposit(cid, place, operations(), 100000, ("2026-10-01", "2026-10-02"))
    ledger.bank.save_bank_operation(  # typed by hand: not the bank's, it stays
        cid,
        BankOperationInput(
            doc_date="2026-10-02",
            direction=OUT,
            account_id=place.account_id,
            subconto=place.subconto,
            kind=TAX,
            lines=(BankLine(acc["68.2"], 500, ()),),
        ),
        post=True,
    )
    assert len(loaded(ledger, cid)) == 4

    done = ledger.bank.remove_loaded(cid, place, "2026-10-01", "2026-10-02")

    assert (len(done.removed.kept), done.loads) == (3, 1)
    assert loaded(ledger, cid) == [("2026-10-02", None)]
    assert removed_lines(ledger.conn, cid, place, "2026-10-01", "2026-10-31") == []
    assert portal_loads(ledger.conn, cid, place) == []

    again = ledger.bank.import_vat_deposit(
        cid, place, operations(), 100000, ("2026-10-01", "2026-10-02")
    )
    assert again.posted == 3
    assert removed_lines(ledger.conn, cid, place, "2026-10-01", "2026-10-31") == []
    assert len(loaded(ledger, cid)) == 4
    assert len(portal_loads(ledger.conn, cid, place)) == 1


def test_a_line_of_the_closed_period_keeps_them_all(ledger, deposit_firm):
    cid, place = deposit_firm["cid"], deposit_firm["place"]
    ledger.bank.import_vat_deposit(cid, place, operations(), 100000)
    ledger.set_closed_through(cid, "2026-10-01")
    try:
        ledger.bank.remove_loaded(cid, place, "2026-10-01", "2026-10-03")
    except LedgerError:
        pass
    else:
        raise AssertionError("the closed period's line was deleted")
    assert len(loaded(ledger, cid)) == 5


def test_the_lines_deleted_before_are_listed_no_more(ledger, deposit_firm):
    """2026-12-10: lines deleted one by one before (D243, red) stay red after the whole
    period is deleted — the user saw days of «silinmiş bank sətirləri» and nothing else.
    A line marked as the bank's duplicate stays marked."""
    cid, place = deposit_firm["cid"], deposit_firm["place"]
    ledger.bank.import_vat_deposit(cid, place, operations(), 100000, ("2026-10-01", "2026-10-02"))
    ids = [
        r["id"]
        for r in ledger.conn.execute(
            "SELECT o.id FROM bank_operations o JOIN documents d ON d.id = o.document_id "
            "WHERE o.company_id = ? ORDER BY d.doc_date, o.bank_amount",
            (cid,),
        )
    ]
    ledger.bank.remove_bank_operations(cid, ids[:1])  # 01.10 594.00: red
    ledger.bank.remove_bank_operations(cid, ids[1:2], duplicate=True)  # 02.10 12.44

    ledger.bank.remove_loaded(cid, place, "2026-10-01", "2026-10-02")

    left = removed_lines(ledger.conn, cid, place, "2026-10-01", "2026-10-31")
    assert [r.amount for r in left] == [1244]
    assert loaded(ledger, cid) == []


def test_the_bank_balances_of_days_left_empty_go(ledger, deposit_firm):
    """2026-12-10: after the deletion every day loaded stayed listed with 0 lines and
    «fərq» — the portal's balance of the day kept, the books 0. The day with a line typed
    by hand keeps its statement; the others go, and loading again writes them back."""
    cid, place, acc = deposit_firm["cid"], deposit_firm["place"], deposit_firm["acc"]
    ledger.bank.import_vat_deposit(cid, place, operations(), 100000, ("2026-10-01", "2026-10-02"))
    ledger.bank.save_bank_operation(
        cid,
        BankOperationInput(
            doc_date="2026-10-02",
            direction=OUT,
            account_id=place.account_id,
            subconto=place.subconto,
            kind=TAX,
            lines=(BankLine(acc["68.2"], 500, ()),),
        ),
        post=True,
    )
    before = [s.date_from for s in bank_statements(ledger.conn, cid, place)]
    assert "2026-10-01" in before

    ledger.bank.remove_loaded(cid, place, "2026-10-01", "2026-10-02")

    assert [s.date_from for s in bank_statements(ledger.conn, cid, place)] == ["2026-10-02"]
    ledger.bank.import_vat_deposit(cid, place, operations(), 100000, ("2026-10-01", "2026-10-02"))
    assert [s.date_from for s in bank_statements(ledger.conn, cid, place)] == before
