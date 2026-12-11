"""A bank's statement file looked through by counterparty before it is loaded (D293).

Kapital Bank, the manat account, 5 000.00 at the start; Alfa (VÖEN 1100000001) is in the
directory with the unpaid e-qaimə MT260800000001 of 1 180.00. The lines, by decision:
  Alfa out      1 000.00 + 180.00 = 1 180.00 — both name the e-qaimə: posted, no question;
  the bank's fee    1.00 + 2.00 =     3.00 — no counterparty: one decision, the kind;
  Beta out (VÖEN 2200000002, new) 300.00 — no e-qaimə, no debt: «аванс?» — a draft;
  the budget, code 4121211         52.00 — which tax account, nobody knows: a draft;
  a person without a VÖEN          40.00 — the directory lacks him: a draft;
  cards' takings in (POS)         500.00 — what it is, nobody knows: the unidentified.
"""

from __future__ import annotations

import pytest

from modern_gl.application.bank.file_import import iban_places
from modern_gl.application.bank.file_review import FileSaid, file_known, file_review
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.imported import DRAFT, POSTED
from modern_gl.application.bank.operations import OTHER, SUPPLIER, TAX, load_bank_operation
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.application.workspace.chart_csv import apply_chart_template
from modern_gl.domain.errors import ValidationError
from tests.helpers.kapital import AZN_IBAN, OWN_TIN, kapital_file

BANK = "KAPITAL / 9900003611"
ALFA = "AZ33UBAZ00000000000000000001 / ALFA MMC / 1100000001"
LINES = [
    ("2026-08-03", "1001 / 501", ALFA, "-1000", "-1000", "MT2608 00000001 e-qaimeye esasen"),
    ("2026-08-03", "1002 / 501", f"AZ96AIIB00000670130001944290 / {BANK}", "-1", "-1",
     "501 saylı əməliyyat üzrə xidmət haqqı"),
    ("2026-08-03", "1003 / 502", "AZ44AIIB00000000000000000002 / BETA MMC / 2200000002",
     "-300", "-300", "muqavileye esasen avans"),
    ("2026-08-04", "1005 / 504",
     "AZ36CTRE00000000000007017617 / DSMF MERKEZI SOSIAL SIGORTA FUI / 1300115511",
     "-52", "-52", "41212112026 IYUL DSMF 3 FAIZ SOSIAL AYIRMALAR"),
    ("2026-08-05", "1006 / 505", ALFA, "-180", "-180", "MT260800000001"),
    ("2026-08-05", "1007 / 506", "AZ55AIIB00000000000000000077 / MAMMADOV ELCHIN",
     "-40", "-40", "xidmet ucun"),
    ("2026-08-05", "1008 / 507", f"AZ96AIIB00000670130001944290 / {BANK}", "-2", "-2",
     "507 saylı əməliyyat üzrə xidmət haqqı"),
    ("2026-08-05", "1009 / 508", f"AZ96AIIB00000670130001944291 / {BANK}", "500", "500",
     "POS-terminal uzre hesablasma"),
]  # fmt: skip
BETA, BUDGET, PERSON, POS = (
    "2200000002|out", "tax:4121211|out", "mammadov elchin|out", "9900003611|in",
)  # fmt: skip


@pytest.fixture
def firm(ledger, tmp_path):
    cid = ledger.create_company("ООО Проверка выписки")
    ledger.set_company_tax_id(cid, OWN_TIN)
    apply_chart_template(ledger, cid, "1c77", "ru")
    acc = {c: ledger.account_id(cid, c) for c in ("26", "51", "60.1", "80", "91.3")}
    bank = ledger.bank.add_bank_account(cid, "Kapital AZN", acc["51"], "current", iban=AZN_IBAN)
    counterparty = ledger.subconto_kind_id(cid, "counterparty")
    alfa = ledger.add_subconto_value(cid, counterparty, "Альфа")
    ledger.set_subconto_value_tax(cid, alfa, "1100000001")
    owner = ledger.add_subconto_value(cid, counterparty, "Учредитель")
    cost = ledger.add_subconto_value(cid, ledger.subconto_kind_id(cid, "cost_item"), "Аренда")
    ledger.post_new(
        cid,
        "2026-08-01",
        [
            PostingInput(acc["51"], acc["80"], "5000", [bank], [owner]),
            PostingInput(acc["26"], acc["60.1"], "1180", [cost], [alfa], invoice="MT260800000001"),
        ],
    )
    path = kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES)
    places = iban_places(ledger.conn, cid)
    return {"cid": cid, "acc": acc, "files": [read_bank_file(path)], "places": places}


def groups(ledger, firm, said=None):
    cid = firm["cid"]
    seen = ledger.bank.preview_bank_files(cid, firm["files"], firm["places"], said=said)
    return file_review(seen.rows, file_known(ledger.conn, cid))


def load(ledger, firm, said=None):
    cid = firm["cid"]
    done = ledger.bank.import_bank_files(cid, firm["files"], firm["places"], said=said)
    return {row.op.reference: row for row in done.rows}


def operation(ledger, cid, reference):
    row = ledger.conn.execute(
        "SELECT id, is_checked FROM bank_operations WHERE company_id = ? AND reference = ?",
        (cid, reference),
    ).fetchone()
    op = load_bank_operation(ledger.conn, cid, row["id"])
    codes = {r["id"]: r["code"] for r in ledger.conn.execute("SELECT id, code FROM accounts")}
    return op, [(codes.get(x.account_id), x.amount) for x in op.lines], bool(row["is_checked"])


def balance(ledger, firm):
    [place] = firm["places"].values()
    return place_balance(ledger.conn, firm["cid"], place, "2026-08-05")


def test_the_lines_are_decisions_the_doubtful_first(ledger, firm):
    found = groups(ledger, firm)
    assert [(g.key, g.amount, len(g.rows)) for g in found] == [
        (POS, 50000, 1),
        (BETA, 30000, 1),
        (BUDGET, 5200, 1),
        (PERSON, 4000, 1),
        ("1100000001|out", 118000, 2),
        ("kind:fee|out", 300, 2),
    ]
    assert [g.doubt for g in found] == [
        "На невыясненных: что это — выберите счёт",
        "Станет черновиком: в назначении нет e-qaimə и долга нет — аванс?",
        "Станет черновиком: налог: выберите счёт (код бюджета 4121211)",
        "Станет черновиком: контрагента нет в справочнике: MAMMADOV ELCHIN",
        "",
        "",
    ]


def test_nobody_looked_the_load_is_as_before(ledger, firm):
    rows = load(ledger, firm)
    assert {ref: row.state for ref, row in rows.items()} == {
        "1001": POSTED, "1002": POSTED, "1003": DRAFT, "1005": DRAFT,
        "1006": POSTED, "1007": DRAFT, "1008": POSTED, "1009": POSTED,
    }  # fmt: skip
    # 5 000.00 − 1 000.00 − 1.00 − 180.00 − 2.00 + 500.00 (on the unidentified) = 4 317.00
    assert balance(ledger, firm) == 431700
    assert operation(ledger, firm["cid"], "1001")[2] is False  # nobody checked it


def test_a_doubt_nobody_answered_waits_as_a_draft(ledger, firm):
    """D292: the person looked and said nothing of the cards' takings — they are not
    posted to the unidentified on a guess."""
    rows = load(ledger, firm, FileSaid())
    assert (rows["1009"].state, rows["1009"].reason) == (DRAFT, "что это — выберите счёт")
    assert rows["1003"].state == DRAFT
    # 5 000.00 − 1 000.00 − 1.00 − 180.00 − 2.00 = 3 817.00: the drafts move nothing
    assert balance(ledger, firm) == 381700
    cid = firm["cid"]
    assert operation(ledger, cid, "1001")[2] is True  # no doubt of it: checked
    assert operation(ledger, cid, "1002")[2] is True


def test_all_right_posts_what_only_asked_to_be_looked_at(ledger, firm):
    """«Всё верно» of Beta: 300.00 without an e-qaimə is an advance to the supplier; of
    the takings — to the unidentified, as the program meant."""
    cid = firm["cid"]
    rows = load(ledger, firm, FileSaid(confirmed=[BETA, POS]))
    assert (rows["1003"].state, rows["1009"].state) == (POSTED, POSTED)
    beta, lines, checked = operation(ledger, cid, "1003")
    assert (beta.kind, beta.status, checked) == (SUPPLIER, "posted", True)
    assert [amount for _, amount in lines] == [30000]
    assert operation(ledger, cid, "1009")[1] == [("76.9", 50000)]
    # the budget's and the person's lines still wait: 5 000.00 − 1 183.00 − 300.00 + 500.00
    assert (rows["1005"].state, rows["1007"].state) == (DRAFT, DRAFT)
    assert balance(ledger, firm) == 401700


def test_the_account_and_the_kind_said_are_taken(ledger, firm):
    cid, acc = firm["cid"], firm["acc"]
    tax = ledger.conn.execute(
        "SELECT id, code FROM accounts WHERE company_id = ? AND account_type = 'tax_payable' "
        "AND is_group = 0 ORDER BY code LIMIT 1",
        (cid,),
    ).fetchone()
    said = FileSaid(
        accounts={BUDGET: tax["id"], PERSON: acc["91.3"], POS: acc["91.3"]},
        kinds={PERSON: OTHER},
        confirmed=[BUDGET, PERSON, POS],
    )
    found = {g.key: g for g in groups(ledger, firm, said)}
    assert (found[BUDGET].doubt, found[PERSON].doubt, found[POS].doubt) == ("", "", "")
    rows = load(ledger, firm, said)
    assert [rows[r].state for r in ("1005", "1007", "1009")] == [POSTED] * 3
    budget, lines, _ = operation(ledger, cid, "1005")
    assert (budget.kind, lines) == (TAX, [(tax["code"], 5200)])
    person, lines, _ = operation(ledger, cid, "1007")
    assert (person.kind, person.counterparty_id, lines) == (OTHER, None, [("91.3", 4000)])
    assert operation(ledger, cid, "1009")[1] == [("91.3", 50000)]
    # 5 000.00 − 1 183.00 − 52.00 − 40.00 + 500.00 = 4 225.00; Beta's 300.00 waits
    assert balance(ledger, firm) == 422500


def test_a_kind_said_keeps_the_decision(ledger, firm):
    """Beta's payment said to be a tax: the decision is still Beta's — the next answer
    finds it by the same key."""
    found = {g.key: g for g in groups(ledger, firm, FileSaid(kinds={BETA: TAX}))}
    assert BETA in found and found[BETA].rows[0].kind == TAX


def test_a_kind_a_statement_has_not_is_refused(ledger, firm):
    with pytest.raises(ValidationError):
        groups(ledger, firm, FileSaid(kinds={BETA: "transfer"}))


def test_the_preview_shows_a_doubt_not_answered_waiting(ledger, firm):
    """The page that looks (`FileSaid`) sees what the load will do: the takings nobody
    answered for are a draft there too, not money on the unidentified."""
    found = {g.key: g for g in groups(ledger, firm, FileSaid())}
    assert found[POS].doubt == "Станет черновиком: что это — выберите счёт"
    assert found[POS].rows[0].state == DRAFT


def test_an_account_that_keeps_a_counterparty_gets_whom_the_bank_names(ledger, firm):
    """2026-12-11: the bank's 500.00 in said to be a loan — the account 66 keeps a
    counterparty. The line names the bank by its VÖEN (9900003611): it is the counterparty,
    added to the directory as a payment's would be — before, the account alone was taken
    and the line waited as a draft, «не заполнено: Контрагенты».
    Posted: Дт 51 500.00 — Кт 66 [KAPITAL] 500.00."""
    cid = firm["cid"]
    loan = ledger.account_id(cid, "66")
    said = FileSaid(accounts={POS: loan}, kinds={}, confirmed=[POS])
    assert {g.key: g for g in groups(ledger, firm, said)}[POS].doubt == ""
    rows = load(ledger, firm, said)
    assert (rows["1009"].state, rows["1009"].reason) == (POSTED, "")
    op, lines, _ = operation(ledger, cid, "1009")
    assert (op.kind, lines) == (OTHER, [("66", 50000)])
    party = ledger.conn.execute(
        "SELECT name, tax_id FROM subconto_values WHERE company_id = ? AND id = ?",
        (cid, op.counterparty_id),
    ).fetchone()
    assert (party["name"], party["tax_id"]) == ("KAPITAL", "9900003611")
    credit = ledger.conn.execute(
        "SELECT p.amount, p.ct_sc1 FROM postings p JOIN bank_operations o "
        "ON o.company_id = p.company_id AND o.document_id = p.document_id "
        "WHERE p.company_id = ? AND o.reference = '1009' AND p.credit_account_id = ?",
        (cid, loan),
    ).fetchone()
    assert (credit["amount"], credit["ct_sc1"]) == (50000, op.counterparty_id)
