"""Lines loaded into the wrong bank account go without a trace (D248): the user's client
loaded a PAŞA statement into the Kapital account.

Hand-calculated. «Əsas hesab» (51, no IBAN): 5 000.00 from the owner on 01.08, and 30.00
typed by hand on 04.08 (money in). A Kapital file (IBAN AZ11…0001) loaded into it by mistake:
  03.08  −452.00 → bank balance 4 548.00
  04.08  −100.00 → bank balance 4 448.00
Both are drafts (Alfa is not in the directory); 03.08 posted by hand to 80. The account
takes the file's IBAN; the books: 5 000.00 + 30.00 − 452.00 = 4 578.00.
Both lines removed as «not this account»: no operation, no crossed-out line, the bank's
balances of 03.08 and 04.08 gone (only the hand-typed line is left on 04.08, no file line),
the IBAN off; the books 5 030.00. «Undo»: all of it back — 4 578.00, both balances, the IBAN.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from modern_gl.application.bank import (
    BankLine,
    BankOperationInput,
    load_bank_operation,
    statement,
)
from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.operations import IN
from modern_gl.application.bank.places import bank_places
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.errors import LedgerError
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file

ALFA = "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001"
LINES = [
    ("2026-08-03", "1001 / 501", ALFA, "-452", "-452", "avans"),
    ("2026-08-04", "1002 / 502", ALFA, "-100", "-100", "avans"),
]


@pytest.fixture
def firm(ledger, tmp_path):
    cid = ledger.create_company("ООО Не тот счёт")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("51", "80")}
    main = ledger.bank.add_bank_account(cid, "Əsas hesab", acc["51"], "current")
    owner = ledger.add_subconto_value(
        cid, ledger.subconto_kind_id(cid, "counterparty"), "Учредитель"
    )
    ledger.post_new(
        cid, "2026-08-01", [PostingInput(acc["51"], acc["80"], "5000", [main], [owner])]
    )
    place = next(p for p in bank_places(ledger.conn, cid) if p.name == "Əsas hesab")
    ledger.bank.save_bank_operation(
        cid,
        BankOperationInput(
            doc_date="2026-08-04",
            direction=IN,
            account_id=acc["51"],
            subconto=(main,),
            lines=(BankLine(acc["80"], 3000, (owner,)),),
            memo="взнос учредителя",
        ),
        post=True,
    )
    file = read_bank_file(kapital_file(tmp_path / "k.xlsx", AZN_IBAN, "AZN", "5000", LINES))
    ledger.bank.import_bank_files(cid, [file], {AZN_IBAN: place})
    first = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND reference = '1001'", (cid,)
    ).fetchone()["id"]
    op = load_bank_operation(ledger.conn, cid, first)
    names = [n for n in BankOperationInput.__dataclass_fields__ if n != "bank_amount"]
    typed = BankOperationInput(**{n: getattr(op, n) for n in names})
    typed = replace(typed, lines=(BankLine(acc["80"], 45200, (owner,)),))
    ledger.bank.save_bank_operation(cid, typed, first, post=True)
    return {"cid": cid, "place": place, "file": file}


def file_operations(ledger, cid) -> list[int]:
    rows = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND reference <> '' ORDER BY id",
        (cid,),
    )
    return [r["id"] for r in rows]


def closings(ledger, cid) -> dict[str, int | None]:
    rows = ledger.conn.execute(
        "SELECT date_to, bank_closing FROM bank_statements WHERE company_id = ? "
        "AND date_to IN ('2026-08-03', '2026-08-04') ORDER BY date_to",
        (cid,),
    )
    return {r["date_to"]: r["bank_closing"] for r in rows}


def books(ledger, firm) -> int:
    return place_balance(ledger.conn, firm["cid"], firm["place"], "2026-08-31")


def test_the_wrong_file_as_loaded(ledger, firm):
    cid = firm["cid"]
    assert len(file_operations(ledger, cid)) == 2
    assert closings(ledger, cid) == {"2026-08-03": 454800, "2026-08-04": 444800}
    assert iban_places(ledger.conn, cid) == {AZN_IBAN: firm["place"]}
    assert books(ledger, firm) == 457800


def test_lines_not_of_this_account_go_without_a_trace(ledger, firm):
    cid = firm["cid"]
    done = ledger.bank.remove_not_this_account(cid, file_operations(ledger, cid))
    assert len(done.operations) == 2
    assert file_operations(ledger, cid) == []
    found = statement(ledger.conn, cid, firm["place"], "2026-08-01", "2026-08-31", removed=True)
    assert [line.status for line in found.lines if line.status == "removed"] == []
    assert closings(ledger, cid) == {"2026-08-03": None, "2026-08-04": None}
    assert iban_places(ledger.conn, cid) == {}
    assert books(ledger, firm) == 503000


def test_undo_writes_it_all_back(ledger, firm):
    cid = firm["cid"]
    done = ledger.bank.remove_not_this_account(cid, file_operations(ledger, cid))
    saved = ledger.bank.undo_not_this_account(cid, done)
    assert len(saved) == 2
    statuses = ledger.conn.execute(
        "SELECT o.reference, d.status FROM bank_operations o JOIN documents d "
        "ON d.id = o.document_id WHERE o.reference <> '' ORDER BY o.reference"
    ).fetchall()
    assert [tuple(r) for r in statuses] == [("1001", "posted"), ("1002", "draft")]
    assert len(file_operations(ledger, cid)) == 2
    assert closings(ledger, cid) == {"2026-08-03": 454800, "2026-08-04": 444800}
    assert iban_places(ledger.conn, cid) == {AZN_IBAN: firm["place"]}
    assert books(ledger, firm) == 457800


def test_lines_already_crossed_out_go_too(ledger, firm):
    """The client deleted them first (D243): red, crossed out — they go the same way."""
    cid = firm["cid"]
    kept = ledger.bank.remove_bank_operations(cid, file_operations(ledger, cid)).kept
    assert closings(ledger, cid) == {"2026-08-03": 454800, "2026-08-04": 444800}  # still
    done = ledger.bank.remove_not_this_account(cid, [], kept)
    assert len(done.removals) == 2
    count = ledger.conn.execute("SELECT COUNT(*) FROM bank_operation_removals").fetchone()[0]
    assert count == 0
    assert closings(ledger, cid) == {"2026-08-03": None, "2026-08-04": None}
    assert iban_places(ledger.conn, cid) == {}
    ledger.bank.undo_not_this_account(cid, done)
    count = ledger.conn.execute("SELECT COUNT(*) FROM bank_operation_removals").fetchone()[0]
    assert count == 2


def test_a_line_of_a_file_left_on_the_day_keeps_its_balance(ledger, firm):
    """Only 04.08 removed: 03.08 keeps its balance, and the account its IBAN."""
    cid = firm["cid"]
    ledger.bank.remove_not_this_account(cid, file_operations(ledger, cid)[1:])
    assert closings(ledger, cid) == {"2026-08-03": 454800, "2026-08-04": None}
    assert iban_places(ledger.conn, cid) == {AZN_IBAN: firm["place"]}


def test_a_line_typed_by_hand_is_not_taken_and_nothing_goes(ledger, firm):
    cid = firm["cid"]
    hand = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND reference = ''", (cid,)
    ).fetchone()["id"]
    with pytest.raises(LedgerError, match="введена вручную"):
        ledger.bank.remove_not_this_account(cid, [*file_operations(ledger, cid), hand])
    assert len(file_operations(ledger, cid)) == 2
