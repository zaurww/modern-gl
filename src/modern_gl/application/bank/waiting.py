"""The drafts of the bank that wait for an e-qaimə (D300): a payment whose purpose names a
number the books do not have. Nothing a person can answer on the line — the e-qaimə are
not loaded yet; once they are, the draft is checked again (`recheck_waiting`)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from modern_gl.application.bank.deposit_import import invoices_in
from modern_gl.application.bank.operations import CUSTOMER, SUPPLIER, TAX, TRANSFER
from modern_gl.application.bank.places import BankPlace
from modern_gl.infrastructure.db import Connection, Row


@dataclass(frozen=True)
class Waiting:
    lacking: int  # name an e-qaimə no posting of the books carries: load the e-qaimə
    came: int  # every number named is in the books now, the import's question still stands


def waiting_drafts(conn: Connection, company_id: int, place: BankPlace | None = None) -> Waiting:
    """The draft payments a file brought with a question, by what their numbers say now;
    `place` — of this bank account only."""
    memos = [
        r["memo"]
        for r in conn.execute(
            "SELECT d.memo FROM bank_operations o "
            "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
            "WHERE o.company_id = :c AND d.status = 'draft' AND o.kind IN (:s, :k) "
            "AND o.note <> '' "
            "AND (:a IS NULL OR (o.account_id = :a AND COALESCE(o.sc1, 0) = :v))",
            {
                "c": company_id,
                "s": SUPPLIER,
                "k": CUSTOMER,
                "a": place.account_id if place else None,
                "v": (place.value_id or 0) if place else 0,
            },
        )
    ]
    named = [numbers for numbers in map(invoices_in, memos) if numbers]
    if not named:
        return Waiting(0, 0)
    known = {
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT invoice FROM postings WHERE company_id = ? AND invoice <> ''",
            (company_id,),
        )
    }
    lacking = sum(1 for numbers in named if any(n not in known for n in numbers))
    return Waiting(lacking, len(named) - lacking)


def waiting_for_invoices(conn: Connection, company_id: int, place: BankPlace | None = None) -> int:
    """How many draft payments name an e-qaimə the books lack."""
    return waiting_drafts(conn, company_id, place).lacking


# why a draft waits, by what it is — not by the words of the import's note: what a person
# does about each is different, and the list of statements says how many of each
EQAIME = "eqaime"  # names an e-qaimə the books lack: load the e-qaimə
CAME = "came"  # its e-qaimə are in the books now: check again
READY = "ready"  # nothing asked any more: post it
ADVANCE = "advance"  # a partner's money that names nothing and pays no debt: an advance?
SPREAD = "spread"  # names nothing: laid out over the old unpaid ones — look
PARTY = "party"  # whose money it is, the directory does not say
TAX_ACCOUNT = "tax"  # a tax: which account
ACCOUNT = "account"  # what is it: which account
OWN = "own"  # a transfer to the company's own account the books lack
CAUSES = (EQAIME, CAME, ADVANCE, SPREAD, PARTY, TAX_ACCOUNT, ACCOUNT, OWN, READY)


def draft_causes(
    conn: Connection, company_id: int, place: BankPlace, date_from: str, date_to: str
) -> dict[int, str]:
    """Why each draft bank operation of the account in the period waits: its document →
    the cause."""
    rows = conn.execute(
        "SELECT o.document_id, o.kind, o.counterparty_id, o.note, d.memo, "
        "EXISTS (SELECT 1 FROM bank_operation_lines l WHERE l.company_id = o.company_id "
        "        AND l.operation_id = o.id AND l.account_id IS NULL) AS no_account, "
        "NOT EXISTS (SELECT 1 FROM bank_operation_lines l WHERE l.company_id = o.company_id "
        "        AND l.operation_id = o.id) AS no_lines, "
        "EXISTS (SELECT 1 FROM bank_operation_lines l WHERE l.company_id = o.company_id "
        "        AND l.operation_id = o.id AND l.invoice <> '') AS pays "
        "FROM bank_operations o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "WHERE o.company_id = ? AND d.status = 'draft' AND o.account_id = ? "
        "AND COALESCE(o.sc1, 0) = ? AND d.doc_date BETWEEN ? AND ?",
        (company_id, place.account_id, place.value_id or 0, date_from, date_to),
    ).fetchall()
    known: set[str] | None = None
    causes: dict[int, str] = {}
    for r in rows:
        named = invoices_in(r["memo"]) if r["kind"] in (SUPPLIER, CUSTOMER) else []
        if named and known is None:
            known = {
                n[0]
                for n in conn.execute(
                    "SELECT DISTINCT invoice FROM postings WHERE company_id = ? AND invoice <> ''",
                    (company_id,),
                )
            }
        lacking = any(n not in (known or ()) for n in named)
        causes[r["document_id"]] = _cause(r, bool(named), lacking)
    return causes


def _cause(r: Row, named: bool, lacking: bool) -> str:
    if r["kind"] == TRANSFER:
        return OWN
    partner = r["kind"] in (SUPPLIER, CUSTOMER)
    if partner and r["counterparty_id"] is None:
        return PARTY
    if r["no_account"] or r["no_lines"]:
        return TAX_ACCOUNT if r["kind"] == TAX else ACCOUNT
    if not partner or not r["note"]:
        return READY
    if named:
        return EQAIME if lacking else CAME
    return SPREAD if r["pays"] else ADVANCE


# an IBAN as a bank writes it; the import's note is the one place that keeps the other
# account of a transfer that waits — no account, no line to carry it
IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")


def waiting_transfers(
    conn: Connection,
    company_id: int,
    place: BankPlace | None = None,
    period: tuple[str, str] = ("", "9999-12-31"),
) -> dict[int, str]:
    """The draft transfers that wait for an account the bank named and the books lack:
    the operation → the IBAN (kept on the operation, D303; one loaded before that — as
    the import's note has it)."""
    found: dict[int, str] = {}
    for r in conn.execute(
        "SELECT o.id, o.party_iban, o.note FROM bank_operations o "
        "JOIN documents d ON d.company_id = o.company_id AND d.id = o.document_id "
        "WHERE o.company_id = :c AND d.status = 'draft' AND o.kind = :k "
        "AND (:a IS NULL OR (o.account_id = :a AND COALESCE(o.sc1, 0) = :v)) "
        "AND d.doc_date BETWEEN :f AND :t ORDER BY d.doc_date, d.number",
        {
            "c": company_id,
            "k": TRANSFER,
            "a": place.account_id if place else None,
            "v": (place.value_id or 0) if place else 0,
            "f": period[0],
            "t": period[1],
        },
    ):
        named = IBAN.search(r["note"] or "")
        iban = r["party_iban"] or (named.group() if named else "")
        if iban:
            found[r["id"]] = iban
    return found


def accounts_waited_for(
    conn: Connection, company_id: int, place: BankPlace, date_from: str, date_to: str
) -> list[tuple[str, int]]:
    """The accounts the draft transfers of the place wait for — named by the bank as the
    company's own, not among its bank accounts: the IBAN and how many lines, most first."""
    counts: dict[str, int] = {}
    for iban in waiting_transfers(conn, company_id, place, (date_from, date_to)).values():
        counts[iban] = counts.get(iban, 0) + 1
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))
