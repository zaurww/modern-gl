"""«Удалить загруженное за период»: the portal's 01–02.10.2026 (`tests/helpers/vat_deposit`)
loaded, deleted and loaded again. Hand-calculated:

  loaded 01–02.10: 01.10 594.00, 02.10 12.44 and 940.00 (the later days only count the
                   balance back); the load of 01–02.10 is remembered
  typed by hand:   02.10 5.00 to the budget — not the bank's, it stays
  deleted 01–02.10: the three loaded ones, listed as removed; the load is forgotten
  loaded again:    the three come back, nothing is left listed as removed
"""

from __future__ import annotations

from modern_gl.application.bank import OUT, TAX, BankLine, BankOperationInput
from modern_gl.application.bank.deposit_import import portal_loads
from modern_gl.application.bank.removals import removed_lines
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
    gone = removed_lines(ledger.conn, cid, place, "2026-10-01", "2026-10-31")
    assert sorted(r.amount for r in gone) == [1244, 59400, 94000]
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
