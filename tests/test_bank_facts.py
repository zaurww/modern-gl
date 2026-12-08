"""What the bank says is a fact (D243): a line loaded from the bank keeps the bank's amount
— only what the money went to is the user's — and a line deleted stays in the statement,
to be restored.

One file of the AZN account (51, Kapital AZN), opening 5 000.00. Hand-calculated:
  03.08  −452.00  Alfa, an advance, no e-qaimə   → a draft: 60.1 452.00
  04.08  −100.00  Alfa, an advance, no e-qaimə   → a draft: 60.1 100.00
  balances by the bank: 03.08 4 548.00, 04.08 4 448.00
Posted as the bank says: 03.08 — 5 000.00 − 452.00 = 4 548.00, the statement agrees.
Typed 450.00 instead: 4 550.00, 2.00 more than the bank — refused.
The line of 03.08 deleted: 5 000.00 again, 452.00 short of the bank.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from modern_gl.application.bank import (
    DIFF,
    OK,
    BankLine,
    BankOperationInput,
    bank_statements,
    load_bank_operation,
    statement,
)
from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.imported import KNOWN, LINKED
from modern_gl.application.bank.operations import IN, OUT
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.bank.verification import statements_against_bank
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.errors import LedgerError, ValidationError
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file

ALFA = "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001"
LINES = [
    ("2026-08-03", "1001 / 501", ALFA, "-452", "-452", "muqavileye esasen avans"),
    ("2026-08-04", "1002 / 502", ALFA, "-100", "-100", "muqavileye esasen avans"),
]


@pytest.fixture
def firm(ledger, tmp_path):
    cid = ledger.create_company("ООО Тест фактов банка")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("51", "60.1", "80", "91.2")}
    bank = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    ledger.post_new(
        cid, "2026-08-01", [PostingInput(acc["51"], acc["80"], "5000", [bank], [owner])]
    )
    places = iban_places(ledger.conn, cid)
    file = read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES))
    return {
        "cid": cid,
        "acc": acc,
        "alfa": alfa,
        "bank": bank,
        "places": places,
        "place": places[AZN_IBAN],
        "file": file,
    }


def load_file(ledger, firm):
    return ledger.bank.import_bank_files(firm["cid"], [firm["file"]], firm["places"])


def operation(ledger, firm, reference="1001"):
    row = ledger.conn.execute(
        "SELECT id FROM bank_operations WHERE company_id = ? AND reference = ?",
        (firm["cid"], reference),
    ).fetchone()
    return load_bank_operation(ledger.conn, firm["cid"], row["id"])


def as_typed(op, **changes) -> BankOperationInput:
    """What the form sends: the operation as entered, without the bank's fact."""
    names = [n for n in BankOperationInput.__dataclass_fields__ if n != "bank_amount"]
    return replace(BankOperationInput(**{n: getattr(op, n) for n in names}), **changes)


def fee_line(ledger, firm) -> BankLine:
    """2.00 the bank kept: 91.2 with its item «Комиссия банка»."""
    account = firm["acc"]["91.2"]
    item = ledger.bank.named_subconto(firm["cid"], account, "Комиссия банка")
    return BankLine(account, 200, item)


def with_amounts(op, *amounts: int) -> tuple[BankLine, ...]:
    return tuple(replace(op.lines[0], amount=amount) for amount in amounts)


def balance(ledger, firm, day="2026-08-03") -> int:
    return place_balance(ledger.conn, firm["cid"], firm["place"], day)


def day_of(ledger, firm, day="2026-08-03"):
    found = bank_statements(ledger.conn, firm["cid"], firm["place"])
    return next(s for s in found if s.date_from == day)


def post(ledger, firm, reference="1001"):
    op = operation(ledger, firm, reference)
    ledger.bank.save_bank_operation(firm["cid"], as_typed(op), op.id, post=True, checked=True)
    return operation(ledger, firm, reference)


# ---- the amount ---------------------------------------------------------------------------


def test_a_loaded_line_keeps_the_amount_by_the_bank(ledger, firm):
    load_file(ledger, firm)
    op = operation(ledger, firm)
    assert (op.status, op.total, op.bank_amount) == ("draft", 45200, 45200)
    assert operation(ledger, firm, "1002").bank_amount == 10000


def test_a_bank_line_is_not_posted_with_another_amount(ledger, firm):
    """452.00 by the bank typed as 450.00: refused, the draft and the balance stay."""
    load_file(ledger, firm)
    op = operation(ledger, firm)
    with pytest.raises(ValidationError, match=r"по банку 452\.00.*в операции 450\.00"):
        ledger.bank.save_bank_operation(
            firm["cid"], as_typed(op, lines=with_amounts(op, 45000)), op.id, post=True
        )
    assert operation(ledger, firm).status == "draft"
    assert balance(ledger, firm) == 500000


def test_posted_as_the_bank_says_the_statement_agrees(ledger, firm):
    load_file(ledger, firm)
    post(ledger, firm)
    assert balance(ledger, firm) == 454800  # 5 000.00 − 452.00
    day = day_of(ledger, firm)
    assert (day.bank_closing, day.closing, day.status) == (454800, 454800, OK)


def test_a_posted_bank_line_is_not_changed_to_another_amount(ledger, firm):
    load_file(ledger, firm)
    op = post(ledger, firm)
    with pytest.raises(ValidationError, match=r"по банку 452\.00"):
        ledger.bank.save_bank_operation(
            firm["cid"], as_typed(op, lines=with_amounts(op, 45000)), op.id, post=True
        )
    assert operation(ledger, firm).total == 45200
    assert balance(ledger, firm) == 454800


def test_the_parts_of_a_bank_line_add_up_to_its_amount(ledger, firm):
    """What the money went to is the user's: 450.00 to the supplier and 2.00 the bank's
    fee are the bank's 452.00."""
    load_file(ledger, firm)
    op = operation(ledger, firm)
    fee = fee_line(ledger, firm)
    parts = (*with_amounts(op, 45000), fee)
    ledger.bank.save_bank_operation(firm["cid"], as_typed(op, lines=parts), op.id, post=True)
    assert [line.amount for line in operation(ledger, firm).lines] == [45000, 200]
    assert balance(ledger, firm) == 454800


def test_a_draft_may_wait_half_laid_out(ledger, firm):
    """A draft does not move the balance: it may be saved while its parts are typed."""
    load_file(ledger, firm)
    op = operation(ledger, firm)
    ledger.bank.save_bank_operation(
        firm["cid"], as_typed(op, lines=with_amounts(op, 45000)), op.id, post=False
    )
    op = operation(ledger, firm)
    assert (op.status, op.total, op.bank_amount) == ("draft", 45000, 45200)


def test_the_way_of_a_bank_line_is_the_banks(ledger, firm):
    load_file(ledger, firm)
    op = operation(ledger, firm)
    with pytest.raises(ValidationError, match="по банку это расход"):
        ledger.bank.save_bank_operation(firm["cid"], as_typed(op, direction=IN), op.id, post=False)


def test_the_reference_of_a_bank_line_stays(ledger, firm):
    """The form's field emptied does not make the line a hand-typed one."""
    load_file(ledger, firm)
    op = operation(ledger, firm)
    ledger.bank.save_bank_operation(firm["cid"], as_typed(op, reference=""), op.id, post=True)
    op = load_bank_operation(ledger.conn, firm["cid"], op.id)
    assert (op.reference, op.bank_amount) == ("1001", 45200)


def typed_by_hand(ledger, firm, amount=45200) -> int:
    data = BankOperationInput(
        doc_date="2026-08-03",
        direction=OUT,
        account_id=firm["acc"]["51"],
        subconto=(firm["bank"],),
        counterparty_id=firm["alfa"],
        lines=(BankLine(firm["acc"]["60.1"], amount),),
        memo="Аванс",
    )
    return ledger.bank.save_bank_operation(firm["cid"], data, post=True, checked=True)


def test_a_line_typed_by_hand_is_the_users_to_change(ledger, firm):
    """Nobody else to ask: a slip of the hand is corrected as before."""
    saved = typed_by_hand(ledger, firm)
    op = load_bank_operation(ledger.conn, firm["cid"], saved)
    assert op.bank_amount is None
    ledger.bank.save_bank_operation(
        firm["cid"], as_typed(op, lines=with_amounts(op, 45000)), saved, post=True
    )
    assert balance(ledger, firm) == 455000  # 5 000.00 − 450.00


def test_a_hand_typed_line_the_file_links_becomes_the_banks(ledger, firm):
    saved = typed_by_hand(ledger, firm)
    done = load_file(ledger, firm)
    assert [row.state for row in done.rows if row.op.reference == "1001"] == [LINKED]
    op = load_bank_operation(ledger.conn, firm["cid"], saved)
    assert (op.reference, op.bank_amount) == ("1001", 45200)
    with pytest.raises(ValidationError, match=r"по банку 452\.00"):
        ledger.bank.save_bank_operation(
            firm["cid"], as_typed(op, lines=with_amounts(op, 45000)), saved, post=True
        )


def test_a_file_loaded_again_says_where_the_books_differ(ledger, firm):
    """A line changed before the amount was kept (450.00 in the books, as an older program
    let it): the file loaded again brings the bank's 452.00, and the check of the books
    names the operation."""
    load_file(ledger, firm)
    op = post(ledger, firm)
    cid = firm["cid"]
    ledger.conn.execute("UPDATE bank_operations SET bank_amount = NULL WHERE id = ?", (op.id,))
    ledger.bank.save_bank_operation(
        cid, as_typed(op, lines=with_amounts(op, 45000)), op.id, post=True
    )
    ledger.conn.execute("UPDATE bank_operations SET bank_amount = 45000 WHERE id = ?", (op.id,))
    done = load_file(ledger, firm)
    row = next(row for row in done.rows if row.op.reference == "1001")
    assert row.state == KNOWN
    assert "по банку 452.00" in row.reason and "450.00" in row.reason
    assert done.differ == 1
    assert operation(ledger, firm).bank_amount == 45200
    findings = [f.text for f in statements_against_bank(ledger, cid).findings]
    assert any(f"№{op.number}" in text and "452.00" in text for text in findings)


# ---- a line deleted -------------------------------------------------------------------------


def removed_lines(ledger, firm, day="2026-08-03"):
    found = statement(ledger.conn, firm["cid"], firm["place"], day, day, removed=True)
    return [line for line in found.lines if line.status == "removed"]


def test_a_bank_line_deleted_stays_in_the_statement(ledger, firm):
    """Deleted: no operation, no postings — 5 000.00 again, 452.00 short of the bank; the
    line is listed as removed, and the day does not agree."""
    load_file(ledger, firm)
    op = post(ledger, firm)
    cid = firm["cid"]
    done = ledger.bank.remove_bank_operations(cid, [op.id])
    assert (len(done.kept), len(done.gone)) == (1, 0)
    assert ledger.conn.execute("SELECT COUNT(*) FROM bank_operations").fetchone()[0] == 1
    assert balance(ledger, firm) == 500000
    (line,) = removed_lines(ledger, firm)
    assert (line.number, line.money_out, line.balance) == (op.number, 45200, None)
    assert line.counterparty == "Альфа"
    day = day_of(ledger, firm)
    assert (day.removed, day.removed_amount) == (1, 45200)
    assert (day.status, day.difference) == (DIFF, -45200)
    findings = [f.text for f in statements_against_bank(ledger, cid).findings]
    assert any("удалена" in text and "452.00" in text for text in findings)


def test_a_removed_line_is_listed_only_when_asked(ledger, firm):
    """Other readers of a statement (the cash book, the portal's reconciliation) see the
    documents only."""
    load_file(ledger, firm)
    ledger.bank.remove_bank_operations(firm["cid"], [operation(ledger, firm).id])
    found = statement(ledger.conn, firm["cid"], firm["place"], "2026-08-03", "2026-08-03")
    assert found.lines == []


def test_a_statement_deleted_whole_is_loaded_again(ledger, firm):
    """The user's case: a statement loaded wrong, all its lines deleted, the file loaded
    again — both lines come anew, as the import makes them now, and nothing of the first
    load is left: no removed line, the days ask for nothing."""
    load_file(ledger, firm)
    cid = firm["cid"]
    ids = [operation(ledger, firm).id, operation(ledger, firm, "1002").id]
    done = ledger.bank.remove_bank_operations(cid, ids)
    assert len(done.kept) == 2
    again = load_file(ledger, firm)
    assert (again.known, again.posted + again.drafts) == (0, 2)
    assert removed_lines(ledger, firm) == removed_lines(ledger, firm, "2026-08-04") == []
    assert operation(ledger, firm).bank_amount == 45200
    assert day_of(ledger, firm).removed == 0


def test_a_duplicate_is_not_loaded_again(ledger, firm):
    """A line deleted as a duplicate stays deleted: the file does not bring it back."""
    load_file(ledger, firm)
    cid = firm["cid"]
    done = ledger.bank.remove_bank_operations(cid, [operation(ledger, firm).id])
    ledger.bank.mark_removed_duplicates(cid, done.kept, True)
    again = load_file(ledger, firm)
    row = next(row for row in again.rows if row.op.reference == "1001")
    assert (row.state, row.reason) == (KNOWN, "удалена как дубль")
    assert len(removed_lines(ledger, firm)) == 1


def test_a_removed_line_is_restored_as_it_was(ledger, firm):
    """Posted with its parts — 450.00 to the supplier, 2.00 the fee — deleted, restored:
    posted again with the same parts, 4 548.00, the day agrees."""
    load_file(ledger, firm)
    op = operation(ledger, firm)
    fee = fee_line(ledger, firm)
    parts = (*with_amounts(op, 45000), fee)
    cid = firm["cid"]
    ledger.bank.save_bank_operation(cid, as_typed(op, lines=parts), op.id, post=True, checked=True)
    done = ledger.bank.remove_bank_operations(cid, [op.id])
    (restored,) = ledger.bank.restore_bank_operations(cid, done.kept)
    back = load_bank_operation(ledger.conn, cid, restored)
    assert (back.status, back.reference, back.bank_amount) == ("posted", "1001", 45200)
    assert [(x.account_id, x.amount) for x in back.lines] == [
        (firm["acc"]["60.1"], 45000),
        (firm["acc"]["91.2"], 200),
    ]
    assert back.counterparty_id == firm["alfa"]
    assert removed_lines(ledger, firm) == []
    day = day_of(ledger, firm)
    assert (day.removed, day.closing, day.status) == (0, 454800, OK)


def test_a_draft_removed_is_restored_a_draft(ledger, firm):
    load_file(ledger, firm)
    cid = firm["cid"]
    done = ledger.bank.remove_bank_operations(cid, [operation(ledger, firm).id])
    ledger.bank.restore_bank_operations(cid, done.kept)
    op = operation(ledger, firm)
    assert (op.status, op.total, op.bank_amount) == ("draft", 45200, 45200)


def test_a_line_the_bank_gave_twice_is_marked_a_duplicate(ledger, firm):
    """A duplicate is not money missing from the books: nothing to restore, nothing to
    warn of — and the mark is taken back the same way."""
    load_file(ledger, firm)
    cid = firm["cid"]
    done = ledger.bank.remove_bank_operations(cid, [operation(ledger, firm).id])
    ledger.bank.mark_removed_duplicates(cid, done.kept, True)
    (line,) = removed_lines(ledger, firm)
    assert line.duplicate
    assert day_of(ledger, firm).removed == 0
    findings = [f.text for f in statements_against_bank(ledger, cid).findings]
    assert not any("удалена" in text for text in findings)
    ledger.bank.mark_removed_duplicates(cid, done.kept, False)
    assert day_of(ledger, firm).removed == 1


def test_a_hand_typed_line_is_deleted_and_brought_back_by_undo(ledger, firm):
    """Typed by hand, a slip: deleted for good — no row left behind; «Undo» right after
    writes it again, posted as it was."""
    saved = typed_by_hand(ledger, firm)
    cid = firm["cid"]
    done = ledger.bank.remove_bank_operations(cid, [saved])
    assert (len(done.kept), len(done.gone)) == (0, 1)
    assert removed_lines(ledger, firm) == []
    assert balance(ledger, firm) == 500000
    (again,) = ledger.bank.undo_removal(cid, done)
    op = load_bank_operation(ledger.conn, cid, again)
    assert (op.status, op.total, op.checked) == ("posted", 45200, True)
    assert balance(ledger, firm) == 454800


def test_removing_is_all_or_nothing(ledger, firm):
    """One of the closed period keeps them all."""
    load_file(ledger, firm)
    first, second = post(ledger, firm), post(ledger, firm, "1002")
    cid = firm["cid"]
    ledger.set_closed_through(cid, "2026-08-03")
    with pytest.raises(LedgerError):
        ledger.bank.remove_bank_operations(cid, [second.id, first.id])
    assert removed_lines(ledger, firm) == removed_lines(ledger, firm, "2026-08-04") == []
    assert balance(ledger, firm, "2026-08-04") == 444800  # 5 000.00 − 452.00 − 100.00


# ---- a file of an older program ---------------------------------------------------------------


def test_the_lines_loaded_before_keep_their_amount(tmp_path, monkeypatch):
    """Updating a file: a line with the bank's reference keeps the sum of its parts —
    450.00 + 2.00 = 452.00 — as the bank's amount; one typed by hand has none."""
    from modern_gl.infrastructure.db import close, connect
    from tests.helpers.upgrade import old_file

    path = old_file(tmp_path / "Old.gl", 73, monkeypatch)
    import sqlite3

    old = sqlite3.connect(path)
    old.execute("INSERT INTO layers (id, company_id, code, name) VALUES (1, 1, 'common', 'x')")
    for doc, reference, parts in ((1, "1001", (45000, 200)), (2, "", (45000,))):
        old.execute(
            "INSERT INTO documents (id, company_id, number, doc_date, status, layer_id, "
            "created_at) VALUES (?, 1, ?, '2026-08-03', 'draft', 1, '2026-08-03T10:00:00')",
            (doc, doc),
        )
        old.execute(
            "INSERT INTO bank_operations (id, company_id, document_id, direction, reference) "
            "VALUES (?, 1, ?, 'out', ?)",
            (doc, doc, reference),
        )
        for line_no, amount in enumerate(parts, 1):
            old.execute(
                "INSERT INTO bank_operation_lines (company_id, operation_id, line_no, amount) "
                "VALUES (1, ?, ?, ?)",
                (doc, line_no, amount),
            )
    old.commit()
    old.close()
    conn = connect(path)
    found = dict(conn.execute("SELECT id, bank_amount FROM bank_operations ORDER BY id"))
    close(conn)
    assert found == {1: 45200, 2: None}
