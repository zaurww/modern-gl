"""The facts of a purchase's ƏDV by the number of its e-qaimə or customs declaration: the
document's date, its amount and ƏDV, what was paid when — the amount and the ƏDV apart.
Read from the posted documents of the common book; what a posting counts as follows the
rule of the invoice number (`invoice_rules`, D120). The ƏDV is paid from the deposit
account, or from a bank account straight to the supplier's deposit (`pays_vat`, D145).
Only money counts as a payment: an advance set against the e-qaimə in the books (Dt 60 /
Kt 60.2) moves none, and the money without a number is laid out by the module itself
(`purchases`), whatever account the books keep it on."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from modern_gl.application.books import COMMON, book_params, docs_cte
from modern_gl.application.invoices.rules import (
    InvoiceAccount,
    invoice_accounts,
    is_accrual,
    is_vat_accrual,
    turnover_sides,
)
from modern_gl.domain.accounts import INPUT_VAT
from modern_gl.domain.invoice import CUSTOMS
from modern_gl.infrastructure.db import Connection

_DOCS = docs_cte("d.id, d.doc_date")


@dataclass
class Payment:
    """What was paid on the number on a day: the amount (from a bank account, or an
    advance set against the e-qaimə) and the ƏDV (to the deposit account, or to the customs)."""

    day: str
    main: int = 0
    vat: int = 0


@dataclass
class InvoiceFacts:
    kind: str  # domain.invoice: "" an e-qaimə, CUSTOMS a declaration
    invoice: str
    doc_date: str = ""  # the first accrual's day
    document_id: int | None = None  # the first accrual's GL document
    counterparty_id: int | None = None
    amount: int = 0  # accrued without ƏDV
    vat: int = 0  # accrued ƏDV (the input VAT account's)
    payments: list[Payment] = field(default_factory=list)  # by day, in order
    # the settlement the ƏDV is owed on (the customs for a declaration)
    vat_settlement: tuple[int, tuple[int | None, ...]] | None = None

    def pay(self, day: str, main: int = 0, vat: int = 0) -> None:
        if self.payments and self.payments[-1].day == day:
            self.payments[-1].main += main
            self.payments[-1].vat += vat
        else:
            self.payments.append(Payment(day, main, vat))


def numbered_facts(
    conn: Connection, company_id: int, date_to: date | str, layers=COMMON
) -> dict[tuple[str, str], InvoiceFacts]:
    """The purchases whose ƏDV went to the input VAT account, by (kind, number), with the
    money paid naming them up to `date_to`."""
    params = book_params(conn, company_id, date_to, date_to, layers)
    accounts = invoice_accounts(conn, company_id)
    # a number never debited to the input VAT account has no ƏDV: its postings are not read;
    # the numbers first, then their postings by the index on the number (CROSS JOIN)
    input_vat = ", ".join(str(i) for i, a in accounts.items() if a.account_type == INPUT_VAT)
    found: dict[tuple[str, str], InvoiceFacts] = {}
    rows = conn.execute(
        f"""
        WITH {_DOCS},
        chosen AS (
            SELECT DISTINCT COALESCE(v.invoice_kind, '') AS kind, v.invoice FROM postings v
            WHERE v.company_id = :company_id AND v.invoice IS NOT NULL
              AND v.debit_account_id IN ({input_vat or "0"})
        )
        SELECT p.invoice, COALESCE(p.invoice_kind, '') AS kind, p.document_id, docs.doc_date,
               p.amount, p.debit_account_id, p.credit_account_id, p.pays_vat,
               p.dt_sc1, p.dt_sc2, p.dt_sc3, p.ct_sc1, p.ct_sc2, p.ct_sc3
        FROM chosen c CROSS JOIN postings p CROSS JOIN docs
        WHERE p.company_id = :company_id AND p.invoice = c.invoice
          AND COALESCE(p.invoice_kind, '') = c.kind AND docs.id = p.document_id
        ORDER BY docs.doc_date, p.document_id, p.line_no
        """,
        params,
    ).fetchall()
    for p in rows:
        facts = found.setdefault((p["kind"], p["invoice"]), InvoiceFacts(p["kind"], p["invoice"]))
        _note_vat_settlement(facts, p, accounts)
    for p in rows:
        _count(found[(p["kind"], p["invoice"])], p, accounts)
    return found


def _note_vat_settlement(facts: InvoiceFacts, p, accounts: dict[int, InvoiceAccount]) -> None:
    """Who the ƏDV is owed to, before the payments are read: a statement's line is an older
    document than the accrual made when it was told what it pays (D212)."""
    debit, credit = accounts[p["debit_account_id"]], accounts[p["credit_account_id"]]
    if is_vat_accrual(debit, credit) and debit.account_type == INPUT_VAT:
        facts.vat_settlement = (p["credit_account_id"], (p["ct_sc1"], p["ct_sc2"], p["ct_sc3"]))


def _count(facts: InvoiceFacts, p, accounts: dict[int, InvoiceAccount]) -> None:
    """What one posting of the number is to the purchase."""
    debit, credit = accounts[p["debit_account_id"]], accounts[p["credit_account_id"]]
    dt_sc = (p["dt_sc1"], p["dt_sc2"], p["dt_sc3"])
    ct_sc = (p["ct_sc1"], p["ct_sc2"], p["ct_sc3"])
    if is_vat_accrual(debit, credit) and debit.account_type == INPUT_VAT:
        facts.vat += p["amount"]
        facts.vat_settlement = (p["credit_account_id"], ct_sc)
        _first(facts, p, credit, ct_sc)
        return
    if is_vat_accrual(credit, debit) and credit.account_type == INPUT_VAT:
        facts.vat -= p["amount"]  # a correction of the ƏDV
        return
    dt_turn, ct_turn = turnover_sides(debit, credit)
    if ct_turn and is_accrual(credit, debit):  # Dt 41 / Kt 60: the e-qaimə itself
        facts.amount += p["amount"]
        _first(facts, p, credit, ct_sc)
    elif dt_turn and is_accrual(debit, credit):  # a return to the supplier
        facts.amount -= p["amount"]
    elif dt_turn and credit.money:  # Dt 60 / Kt 51 or Kt 54: a payment
        if _pays_vat(facts, credit, p["debit_account_id"], dt_sc) or p["pays_vat"]:
            facts.pay(p["doc_date"], vat=p["amount"])
        else:
            facts.pay(p["doc_date"], main=p["amount"])
    elif ct_turn and debit.money:  # Dt 51 / Kt 60: money back from the supplier
        if _pays_vat(facts, debit, p["credit_account_id"], ct_sc):
            facts.pay(p["doc_date"], vat=-p["amount"])
        else:
            facts.pay(p["doc_date"], main=-p["amount"])


def _pays_vat(facts: InvoiceFacts, money: InvoiceAccount, settlement_id: int, sc: tuple) -> bool:
    """A payment of the ƏDV: from the deposit account (D41), or — on a customs
    declaration — to the customs, the settlement the ƏDV is owed on."""
    if money.account_type == "vat_deposit":
        return True
    return facts.kind == CUSTOMS and facts.vat_settlement == (settlement_id, sc)


def _first(facts: InvoiceFacts, p, settlement: InvoiceAccount, sc: tuple) -> None:
    """The first accrual names the day, the document and the counterparty."""
    if not facts.doc_date:
        facts.doc_date, facts.document_id = p["doc_date"], p["document_id"]
    if facts.counterparty_id is None and settlement.partner_at is not None:
        facts.counterparty_id = sc[settlement.partner_at - 1]
