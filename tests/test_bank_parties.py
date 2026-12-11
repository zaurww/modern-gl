"""The other side of a statement's line (D205, D280): a sender with a VÖEN the
directory lacks is added under the bank's spelling, marked a guess — the tax portal's
name replaces it by itself, whichever is loaded first. A sender without a VÖEN the
directory lacks waits as a draft that keeps its name; the counterparty is found by it
once it is there.

One company (VÖEN 1400000001), Kapital AZN on 51, opening 5 000.00. Hand-calculated:

File of 01.08–05.08:
  03.08  −300.00  BETA MMC, VÖEN 2200000002, «avans»     → draft of «BETA MMC» (a guess)
  03.08  −118.00  BETA MMC, «MT260800000007»             → draft of «BETA MMC» (a guess)
  05.08  +500.00  VIAL-CAS-BEL abroad, no VÖEN           → draft, no counterparty

Then the purchases come (as the e-qaimə import brings them): «"BETA TREYD" MƏHDUD
MƏSULİYYƏTLİ CƏMİYYƏTİ» with that VÖEN — the guess becomes «BETA TREYD MMC» — of 02.08:
MT260800000007 for 118.00 and MT260800000009 for 200.00. The drafts are spread again:
  −300.00, no number: over the unpaid ones, oldest first — 118.00 [..07] + 182.00 [..09]
  −118.00, «..07»: unpaid 118.00, not exceeded — 118.00 [..07]
"""

from __future__ import annotations

import pytest

from modern_gl.application.bank import load_bank_operation
from modern_gl.application.bank.files import read_bank_file
from modern_gl.application.bank.imported import DRAFT
from modern_gl.application.bank.operations import BankOperationInput
from modern_gl.application.bank.party_commands import Rechecked
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.bank.waiting import (
    ADVANCE,
    CAME,
    EQAIME,
    PARTY,
    SPREAD,
    draft_causes,
    waiting_for_invoices,
)
from modern_gl.application.ledger.inputs import PostingInput
from modern_gl.i18n import tr
from tests.helpers.bank_parties import (
    BETA_OFFICIAL,
    BETA_TIN,
    LATER,
    LINES,
    firm_of,
    from_the_portal,
    purchases_of_beta,
)
from tests.helpers.kapital import AZN_IBAN, VIAL, kapital_file


@pytest.fixture
def firm(ledger):
    return firm_of(ledger)


@pytest.fixture
def file(tmp_path):
    return read_bank_file(kapital_file(tmp_path / "azn.xlsx", AZN_IBAN, "AZN", "5000", LINES))


def operations(ledger, cid):
    """reference -> the operation."""
    rows = ledger.conn.execute(
        "SELECT id, reference FROM bank_operations WHERE company_id = ?", (cid,)
    )
    return {r["reference"]: load_bank_operation(ledger.conn, cid, r["id"]) for r in rows}


def lines(ledger, op):
    codes = {r["id"]: r["code"] for r in ledger.conn.execute("SELECT id, code FROM accounts")}
    return [(codes.get(x.account_id), x.amount, x.invoice) for x in op.lines]


def counterparties(ledger, firm) -> int:
    return ledger.conn.execute(
        "SELECT COUNT(*) FROM subconto_values WHERE company_id = ? AND kind_id = ?",
        (firm["cid"], firm["kind"]),
    ).fetchone()[0]


def directory_row(ledger, value_id):
    return tuple(
        ledger.conn.execute(
            "SELECT name, tax_id, legal_name, name_provisional FROM subconto_values WHERE id = ?",
            (value_id,),
        ).fetchone()
    )


def test_the_file_adds_a_sender_with_voen_under_the_banks_name(ledger, firm, file):
    cid = firm["cid"]
    before = counterparties(ledger, firm)
    done = ledger.bank.import_bank_files(cid, [file], firm["places"])
    assert counterparties(ledger, firm) == before + 1  # Beta; Vial has no VÖEN
    assert (done.posted, done.drafts, done.unknown_parties) == (0, 3, 1)
    ops = operations(ledger, cid)
    advance, named, abroad = ops["1003"], ops["1004"], ops["1007"]
    beta = advance.counterparty_id
    assert directory_row(ledger, beta) == ("BETA MMC", BETA_TIN, None, 1)  # a guess
    assert named.counterparty_id == beta
    reasons = {row.op.reference: (row.state, row.reason) for row in done.rows}
    assert reasons["1003"] == (DRAFT, tr("в назначении нет e-qaimə и долга нет — аванс?"))
    assert reasons["1004"] == (
        DRAFT,
        tr("e-qaimə {n} нет среди неоплаченных у контрагента", n="MT260800000007"),
    )
    assert reasons["1007"] == (DRAFT, tr("контрагента нет в справочнике: {name}", name=VIAL))
    assert (abroad.status, abroad.counterparty_id) == ("draft", None)
    assert all(not any(line.subconto) for line in abroad.lines)  # nobody else's either
    assert (advance.party_tin, advance.party_name) == (BETA_TIN, "BETA MMC")
    assert (abroad.party_tin, abroad.party_name) == ("", VIAL)
    assert lines(ledger, advance) == [("60.1", 30000, "")]
    assert lines(ledger, named) == [("60.1", 11800, "MT260800000007")]
    assert lines(ledger, abroad) == [("62.1", 50000, "")]


def test_the_portal_names_it_and_the_drafts_are_spread_again(ledger, firm, file):
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    guessed = operations(ledger, cid)["1003"].counterparty_id
    beta = purchases_of_beta(ledger, firm)
    assert beta == guessed  # the same counterparty: its VÖEN
    assert directory_row(ledger, beta) == ("BETA TREYD MMC", BETA_TIN, BETA_OFFICIAL, 0)

    assert ledger.bank.adopt_parties(cid) == 0  # nobody new: Beta was there
    ops = operations(ledger, cid)
    advance, named, abroad = ops["1003"], ops["1004"], ops["1007"]
    assert (advance.status, advance.counterparty_id) == ("draft", beta)
    assert lines(ledger, advance) == [
        ("60.1", 11800, "MT260800000007"),
        ("60.1", 18200, "MT260800000009"),
    ]
    assert (named.status, named.counterparty_id) == ("draft", beta)
    assert lines(ledger, named) == [("60.1", 11800, "MT260800000007")]
    assert abroad.counterparty_id is None  # not Beta's
    notes = {
        r["reference"]: r["note"]
        for r in ledger.conn.execute("SELECT reference, note FROM bank_operations")
    }
    assert notes["1003"] == tr("в назначении нет e-qaimə — разложено по старым")
    assert notes["1004"] == ""
    assert ledger.bank.adopt_parties(cid) == 0  # nothing left to do
    assert lines(ledger, operations(ledger, cid)["1003"]) == lines(ledger, advance)


def what_came_out(ledger, firm):
    """The directory's Beta and the bank's lines of Beta, by reference."""
    ops = operations(ledger, firm["cid"])
    beta = ops["1003"].counterparty_id
    notes = {
        r["reference"]: r["note"]
        for r in ledger.conn.execute("SELECT reference, note FROM bank_operations")
    }
    paid = {ref: (lines(ledger, ops[ref]), notes[ref]) for ref in ("1003", "1004")}
    return directory_row(ledger, beta), counterparties(ledger, firm), paid


def test_the_order_of_loading_changes_nothing(ledger, firm, file):
    """Bank then purchases, or purchases then bank: one Beta, the portal's name, the
    same lines (the e-qaimə import has the bank's drafts spread again, `adopt_parties`)."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    purchases_of_beta(ledger, firm)
    ledger.bank.adopt_parties(cid)
    bank_first = what_came_out(ledger, firm)

    other = firm_of(ledger, "ООО Сначала покупки")
    purchases_of_beta(ledger, other)
    ledger.bank.import_bank_files(other["cid"], [file], other["places"])
    assert what_came_out(ledger, other) == bank_first
    assert bank_first[0] == ("BETA TREYD MMC", BETA_TIN, BETA_OFFICIAL, 0)


def test_a_name_a_person_gave_stays(ledger, firm, file):
    """The guess «BETA MMC» renamed by a person «Бета»: the portal brings only the
    official name."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    beta = operations(ledger, cid)["1003"].counterparty_id
    ledger.update_subconto_value(cid, beta, "Бета")
    assert purchases_of_beta(ledger, firm) == beta
    assert directory_row(ledger, beta) == ("Бета", BETA_TIN, BETA_OFFICIAL, 0)


def test_the_next_file_finds_it_before_its_lines(ledger, firm, file, tmp_path):
    """The purchases came between two files: the second file's line of Beta is Beta's at
    once, and the first file's drafts find it as the second is loaded."""
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    beta = purchases_of_beta(ledger, firm)
    later = read_bank_file(kapital_file(tmp_path / "later.xlsx", AZN_IBAN, "AZN", "5082", LATER))
    done = ledger.bank.import_bank_files(cid, [later], firm["places"])
    assert done.unknown_parties == 1  # VIAL-CAS-BEL still
    ops = operations(ledger, cid)
    assert [ops[ref].counterparty_id for ref in ("1003", "1004", "1101")] == [beta] * 3
    assert counterparties(ledger, firm) == 2  # the owner and Beta: one, by its VÖEN


def test_a_sender_without_voen_is_known_as_last_time(ledger, firm, file, tmp_path):
    """VIAL-CAS-BEL has no VÖEN: a person gives its line the counterparty «Vial» (their
    own name for it) — the next file's line of the same sender is Vial's."""
    cid, acc = firm["cid"], firm["acc"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    vial = ledger.add_subconto_value(cid, firm["kind"], "Vial")
    abroad = operations(ledger, cid)["1007"]
    data = BankOperationInput(  # as the form saves it: it knows nothing of the bank's name
        doc_date=abroad.doc_date,
        direction=abroad.direction,
        account_id=abroad.account_id,
        lines=abroad.lines,
        kind=abroad.kind,
        subconto=abroad.subconto,
        counterparty_id=vial,
        memo=abroad.memo,
        reference=abroad.reference,
    )
    ledger.bank.save_bank_operation(cid, data, abroad.id, post=True, checked=True)
    saved = operations(ledger, cid)["1007"]
    assert (saved.status, saved.party_name) == ("posted", VIAL)  # the file's fact stays

    later = read_bank_file(kapital_file(tmp_path / "later.xlsx", AZN_IBAN, "AZN", "5082", LATER))
    done = ledger.bank.import_bank_files(cid, [later], firm["places"])
    again = operations(ledger, cid)["1102"]
    assert again.counterparty_id == vial
    assert lines(ledger, again) == [("62.1", 20000, "")]
    reasons = {row.op.reference: row.reason for row in done.rows}
    assert reasons["1102"] == tr("в назначении нет e-qaimə и долга нет — аванс?")
    assert acc["62.1"] == again.lines[0].account_id


def test_loading_again_adds_nothing(ledger, firm, file):
    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    before = counterparties(ledger, firm)
    again = ledger.bank.import_bank_files(cid, [file], firm["places"])
    assert (again.posted, again.drafts, again.known, again.unknown_parties) == (0, 0, 3, 0)
    assert counterparties(ledger, firm) == before


# ---- the form -------------------------------------------------------------------------


@pytest.fixture
def session(ledger, firm):
    from datetime import date

    from modern_gl.application.catalog import Catalog
    from modern_gl.desktop.session import Session

    cid = firm["cid"]
    s = Session(ledger.conn, ledger, cid, "ООО Тест", Catalog(ledger.conn, cid), notify=print)
    s.working_date = date(2026, 8, 5)
    return s


def test_the_form_names_the_sender_and_adds_it(qtbot, ledger, firm, file, session, monkeypatch):
    """The draft of +500.00 opened (no VÖEN): «В выписке: VIAL… — в справочнике нет».
    The button opens the directory's window with the bank's name to check; accepted —
    Vial is the counterparty of this line."""
    from PySide6.QtWidgets import QDialog

    from modern_gl.application.invoices.counterparties import short_name
    from modern_gl.desktop.bank_operation_page import BankOperationPage
    from modern_gl.desktop.directories_page import ValueDialog

    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    session.catalog.reload()
    abroad = operations(ledger, cid)["1007"]
    page = BankOperationPage(session, abroad.id)
    qtbot.addWidget(page)
    assert not page.party_note.isHidden()
    assert page.party_text.text() == tr("В выписке: {who} — в справочнике нет", who=VIAL)
    assert page.btn_party.text() == tr("Добавить в справочник…")
    shown = {}

    def exec_(dialog):
        shown.update(name=dialog.name.text(), tin=dialog.tax_id.text())
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ValueDialog, "exec", exec_)
    page.btn_party.click()
    assert shown == {"name": short_name(VIAL), "tin": ""}
    vial = ledger.conn.execute(
        "SELECT id FROM subconto_values WHERE company_id = ? AND name = ?",
        (cid, short_name(VIAL)),
    ).fetchone()["id"]
    assert page.counterparty == vial
    assert page.party_note.isHidden()
    assert not page.dirty  # as the import would have made it: saved already
    assert operations(ledger, cid)["1007"].counterparty_id == vial


def test_the_form_offers_the_one_found_meanwhile(qtbot, ledger, firm, file, session):
    """«Vial» came into the directory under the bank's name while the draft waited: the
    form says who it is; «Подставить» — this line is its."""
    from modern_gl.desktop.bank_operation_page import BankOperationPage

    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    vial = ledger.add_subconto_value(cid, firm["kind"], VIAL)
    session.catalog.reload()
    abroad = operations(ledger, cid)["1007"]
    page = BankOperationPage(session, abroad.id)
    qtbot.addWidget(page)
    assert page.party_text.text() == tr(
        "В выписке: {who} — в справочнике это «{name}»", who=VIAL, name=VIAL
    )
    assert page.btn_party.text() == tr("Подставить")
    assert operations(ledger, cid)["1007"].counterparty_id is None  # opening wrote nothing
    page.btn_party.click()
    assert page.counterparty == vial
    assert lines(ledger, operations(ledger, cid)["1007"]) == [("62.1", 50000, "")]


def test_a_posted_or_hand_made_operation_has_no_note(qtbot, ledger, firm, file, session):
    from modern_gl.desktop.bank_operation_page import BankOperationPage

    page = BankOperationPage(session)
    qtbot.addWidget(page)
    assert page.party_note.isHidden()


def test_a_customer_is_named_the_same_way(ledger, firm, tmp_path):
    """Sales, by hand: 03.08 +236.00 from GAMMA MMC (VÖEN 3300000003), «MT260800000011»,
    the directory lacks it — «GAMMA MMC» added (a guess), a draft on 62.1. Then its sale
    of 02.08 for 236.00 under the portal's name: the guess is renamed, the draft 236.00 on
    that e-qaimə."""
    cid, acc = firm["cid"], firm["acc"]
    other = "AZ55AIIB00000000000000000003 / GAMMA MMC / 3300000003"
    money = ("2026-08-03", "1201 / 701", other, "236", "236", "MT260800000011 e-qaimeye esasen")
    path = kapital_file(tmp_path / "in.xlsx", AZN_IBAN, "AZN", "5000", [money])
    before = counterparties(ledger, firm)
    done = ledger.bank.import_bank_files(cid, [read_bank_file(path)], firm["places"])
    assert (done.drafts, done.unknown_parties) == (1, 0)
    assert counterparties(ledger, firm) == before + 1
    waiting = operations(ledger, cid)["1201"]
    assert waiting.status == "draft"
    assert directory_row(ledger, waiting.counterparty_id) == ("GAMMA MMC", "3300000003", None, 1)
    assert lines(ledger, waiting) == [("62.1", 23600, "MT260800000011")]

    official = '"GAMMA TİCARƏT" MƏHDUD MƏSULİYYƏTLİ CƏMİYYƏTİ'
    gamma = from_the_portal(ledger, cid, "3300000003", official, "GAMMA TİCARƏT MMC")
    assert gamma == waiting.counterparty_id
    ledger.post_new(
        cid,
        "2026-08-02",
        [PostingInput(acc["62.1"], acc["80"], "236", [gamma], [gamma], invoice="MT260800000011")],
    )
    assert ledger.bank.adopt_parties(cid) == 0
    found = operations(ledger, cid)["1201"]
    assert (found.status, found.counterparty_id) == ("draft", gamma)
    assert lines(ledger, found) == [("62.1", 23600, "MT260800000011")]
    assert directory_row(ledger, gamma) == ("GAMMA TİCARƏT MMC", "3300000003", official, 0)


# ---- a sender without a VÖEN, a counterparty with one (D231) ---------------

AUTO_TIN = "1502387101"
AUTO = "AZ66AIIB00000000000000000004 / AUTOUNIVERSAL MMC"  # the bank: no VÖEN, no dotted İ


def auto_as_the_portal_names_it(ledger, firm) -> int:
    """«AUTOUNİVERSAL MMC» as the e-qaimə import adds it — the short name, the VÖEN, the
    official name — and its purchase of 02.08: MT260800000021 for 134.00."""
    cid, acc = firm["cid"], firm["acc"]
    auto = ledger.add_subconto_value(cid, firm["kind"], "AUTOUNİVERSAL MMC")
    ledger.set_subconto_value_tax(cid, auto, AUTO_TIN)
    ledger.set_subconto_value_legal_name(cid, auto, '"AUTOUNİVERSAL" MƏHDUD MƏSULİYYƏTLİ CƏMİYYƏTİ')
    ledger.post_new(
        cid,
        "2026-08-02",
        [
            PostingInput(
                acc["26"], acc["60.1"], "134", [firm["cost"]], [auto], invoice="MT260800000021"
            )
        ],
    )
    return auto


def auto_file(tmp_path, name=AUTO):
    pays = ("2026-08-03", "1301 / 801", name, "-134", "-134", "MT260800000021 qaime")
    return read_bank_file(kapital_file(tmp_path / "auto.xlsx", AZN_IBAN, "AZN", "5000", [pays]))


def test_a_sender_without_voen_is_the_counterparty_of_that_name(ledger, firm, tmp_path):
    """The bank names «AUTOUNIVERSAL MMC» and no VÖEN; the directory has «AUTOUNİVERSAL
    MMC» with a VÖEN (I and İ apart, the same name): the line of −134.00 is its, on its
    e-qaimə of 134.00 — and nobody is offered to be added."""
    cid = firm["cid"]
    auto = auto_as_the_portal_names_it(ledger, firm)
    before = counterparties(ledger, firm)
    done = ledger.bank.import_bank_files(cid, [auto_file(tmp_path)], firm["places"])
    assert done.unknown_parties == 0
    paid = operations(ledger, cid)["1301"]
    assert paid.counterparty_id == auto
    assert lines(ledger, paid) == [("60.1", 13400, "MT260800000021")]
    assert counterparties(ledger, firm) == before


def test_the_official_name_in_full_is_the_same_sender(ledger, firm, tmp_path):
    """A bank that writes the legal form out: the official name, quotes apart."""
    cid = firm["cid"]
    auto = auto_as_the_portal_names_it(ledger, firm)
    full = "AZ66AIIB00000000000000000004 / AUTOUNIVERSAL MEHDUD MESULIYYETLI CEMIYYETI"
    ledger.bank.import_bank_files(cid, [auto_file(tmp_path, full)], firm["places"])
    assert operations(ledger, cid)["1301"].counterparty_id == auto


def test_two_counterparties_of_one_name_are_not_guessed(ledger, firm, tmp_path):
    """Two of that name with different VÖEN (a branch): a name alone does not say which —
    the line waits for a person."""
    cid = firm["cid"]
    auto_as_the_portal_names_it(ledger, firm)
    branch = ledger.add_subconto_value(cid, firm["kind"], "Autouniversal MMC")
    ledger.set_subconto_value_tax(cid, branch, "1502387102")
    done = ledger.bank.import_bank_files(cid, [auto_file(tmp_path)], firm["places"])
    assert done.unknown_parties == 1
    assert operations(ledger, cid)["1301"].counterparty_id is None


def test_the_waiting_draft_is_offered_the_one_of_that_name(qtbot, ledger, firm, session, tmp_path):
    """The line came first, the e-qaimə after: the form says «в справочнике это
    «AUTOUNİVERSAL MMC»» and offers «Подставить», not «Добавить в справочник…»."""
    from modern_gl.desktop.bank_operation_page import BankOperationPage

    cid = firm["cid"]
    ledger.bank.import_bank_files(cid, [auto_file(tmp_path)], firm["places"])
    waiting = operations(ledger, cid)["1301"]
    assert waiting.counterparty_id is None
    auto = auto_as_the_portal_names_it(ledger, firm)
    session.catalog.reload()
    page = BankOperationPage(session, waiting.id)
    qtbot.addWidget(page)
    assert page.party_text.text() == tr(
        "В выписке: {who} — в справочнике это «{name}»",
        who="AUTOUNIVERSAL MMC",
        name="AUTOUNİVERSAL MMC",
    )
    assert page.btn_party.text() == tr("Подставить")
    page.btn_party.click()
    assert page.counterparty == auto
    assert lines(ledger, operations(ledger, cid)["1301"]) == [("60.1", 13400, "MT260800000021")]


# ---- one payment for several e-qaimə, the ƏDV through the deposit account (D235) --

SR_TIN = "4400000004"
SR = f"AZ77AIIB00000000000000000005 / SR LOGISTICS MMC / {SR_TIN}"
FIRST, SECOND = "MT260800000031", "MT260800000032"


def purchases_of_sr(ledger, firm) -> int:
    """Two purchases of 02.08, each with its ƏDV on 19.3:
    ..31: 500.24 + ƏDV 90.04 = 590.28;  ..32: 335.07 + ƏDV 60.31 = 395.38."""
    cid, acc = firm["cid"], firm["acc"]
    vat = ledger.account_id(cid, "19.3")
    sr = ledger.add_subconto_value(cid, firm["kind"], "SR LOGISTICS MMC")
    ledger.set_subconto_value_tax(cid, sr, SR_TIN)
    for number, net, tax in ((FIRST, "500.24", "90.04"), (SECOND, "335.07", "60.31")):
        ledger.post_new(
            cid,
            "2026-08-02",
            [
                PostingInput(acc["26"], acc["60.1"], net, [firm["cost"]], [sr], invoice=number),
                PostingInput(vat, acc["60.1"], tax, [sr], [sr], invoice=number),
            ],
        )
    return sr


def paid_to_sr(ledger, firm, tmp_path, amount: str):
    memo = f"eQaime {FIRST} ve {SECOND} esasinda odenis"
    pays = ("2026-08-03", "1401 / 901", SR, f"-{amount}", f"-{amount}", memo)
    path = kapital_file(tmp_path / "sr.xlsx", AZN_IBAN, "AZN", "5000", [pays])
    ledger.bank.import_bank_files(firm["cid"], [read_bank_file(path)], firm["places"])
    return lines(ledger, operations(ledger, firm["cid"])["1401"])


def test_each_e_qaime_is_paid_without_its_vat_first(ledger, firm, tmp_path):
    """835.31 for the two — their amounts without the ƏDV, 500.24 + 335.07: each takes
    its own, not 590.28 to the first and the rest, 245.03, to the second. The ƏDV, 90.04
    and 60.31, comes through the deposit account on each number."""
    purchases_of_sr(ledger, firm)
    assert paid_to_sr(ledger, firm, tmp_path, "835.31") == [
        ("60.1", 50024, FIRST),
        ("60.1", 33507, SECOND),
    ]


def test_what_is_left_after_the_nets_pays_the_vat_in_order(ledger, firm, tmp_path):
    """835.34: 0.03 more than the two without ƏDV — it goes to the first one's ƏDV."""
    purchases_of_sr(ledger, firm)
    assert paid_to_sr(ledger, firm, tmp_path, "835.34") == [
        ("60.1", 50027, FIRST),
        ("60.1", 33507, SECOND),
    ]


def test_a_payment_in_full_is_spread_as_before(ledger, firm, tmp_path):
    """985.66 = 590.28 + 395.38: with the ƏDV, each in full."""
    purchases_of_sr(ledger, firm)
    assert paid_to_sr(ledger, firm, tmp_path, "985.66") == [
        ("60.1", 59028, FIRST),
        ("60.1", 39538, SECOND),
    ]


def test_the_e_qaime_came_and_what_they_answer_is_posted(ledger, firm, file):
    """D300. The bank was loaded first: «..07» is named and the books lack it — one draft
    waits for an e-qaimə. The purchases come (118.00 of ..07, 200.00 of ..09); checked again:
      −118.00 «..07»: unpaid 118.00, not exceeded — nothing to ask, posted (nobody saw it)
      −300.00, no number: still a question — a draft, spread over what is unpaid NOW:
               ..07 is paid by the line above, so 200.00 [..09] and 100.00 past the debt
    The books: 5 000.00 − 118.00 = 4 882.00. Again — nothing left to do."""
    cid = firm["cid"]
    place = next(iter(firm["places"].values()))
    ledger.bank.import_bank_files(cid, [file], firm["places"])
    assert waiting_for_invoices(ledger.conn, cid, place) == 1
    assert ledger.bank.recheck_waiting(cid) == Rechecked(posted=0, waiting=1)  # nothing came
    purchases_of_beta(ledger, firm)
    assert waiting_for_invoices(ledger.conn, cid, place) == 0

    assert ledger.bank.recheck_waiting(cid) == Rechecked(posted=1, waiting=0)
    ops = operations(ledger, cid)
    assert (ops["1004"].status, lines(ledger, ops["1004"])) == (
        "posted",
        [("60.1", 11800, "MT260800000007")],
    )
    checked = ledger.conn.execute(
        "SELECT is_checked FROM bank_operations WHERE id = ?", (ops["1004"].id,)
    ).fetchone()[0]
    assert checked == 0  # the program posted it: the statement marks it to be looked at
    assert ops["1003"].status == "draft"
    spread = lines(ledger, ops["1003"])
    assert spread[0] == ("60.1", 20000, "MT260800000009")
    assert [(amount, invoice) for _, amount, invoice in spread[1:]] == [(10000, "")]
    assert place_balance(ledger.conn, cid, place, "2026-08-31") == 488_200
    assert ledger.bank.recheck_waiting(cid) == Rechecked(posted=0, waiting=0)


def test_why_each_draft_waits_is_told_by_what_it_is(ledger, firm, file):
    """The three drafts of the file: 300.00 to Beta names nothing and pays no debt — an
    advance?; 118.00 names «..07», which the books lack; 500.00 from abroad is nobody's.
    The purchases come: «..07» is there — to check again. Checked: it is posted (no draft
    any more), and the 300.00 is laid out over the unpaid «..09» — to look at."""
    cid = firm["cid"]
    place = next(iter(firm["places"].values()))
    ledger.bank.import_bank_files(cid, [file], firm["places"])

    def causes():
        ops = {op.document_id: ref for ref, op in operations(ledger, cid).items()}
        found = draft_causes(ledger.conn, cid, place, "2026-08-01", "2026-08-31")
        return {ops[doc]: cause for doc, cause in found.items()}

    assert causes() == {"1003": ADVANCE, "1004": EQAIME, "1007": PARTY}
    assert draft_causes(ledger.conn, cid, place, "2026-08-04", "2026-08-31") == {
        operations(ledger, cid)["1007"].document_id: PARTY
    }
    purchases_of_beta(ledger, firm)
    assert causes() == {"1003": ADVANCE, "1004": CAME, "1007": PARTY}
    ledger.bank.recheck_waiting(cid)
    assert causes() == {"1003": SPREAD, "1007": PARTY}
