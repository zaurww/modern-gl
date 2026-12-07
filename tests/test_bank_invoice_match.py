"""A payment against the unpaid e-qaimə (application/bank/invoice_match.py): the figures
are counted by hand.

A — 1 180.00 left, 180.00 of it ƏDV (1 000.00 without); B — 590.00, ƏDV 90.00 (500.00
without); C — 300.00, no ƏDV (the supplier is not an ƏDV payer)."""

from __future__ import annotations

from modern_gl.application.bank import IN, OUT
from modern_gl.application.bank.invoice_match import (
    NET,
    TOTAL,
    VAT,
    by_match,
    matched_part,
    named_in,
    part,
    payment_parts,
    pays_vat_alone,
    spread,
)
from modern_gl.application.invoices import OpenInvoice

A = OpenInvoice("MT260100000001", "2026-01-10", 118_000, vat=18_000)
B = OpenInvoice("MT260100000002", "2026-01-12", 59_000, vat=9_000)
C = OpenInvoice("MT260100000003", "2026-01-15", 30_000)


def test_the_three_sums_of_an_e_qaime():
    assert (part(A, NET), part(A, VAT), part(A, TOTAL)) == (100_000, 18_000, 118_000)
    assert (part(C, NET), part(C, VAT), part(C, TOTAL)) == (30_000, 0, 30_000)
    # only the ƏDV is left: 180.00, all of it ƏDV
    left = OpenInvoice("X", "2026-01-10", 18_000, vat=18_000)
    assert (part(left, NET), part(left, VAT)) == (0, 18_000)
    # paying it is paying the ƏDV: from a current account — to the supplier's deposit
    assert matched_part(18_000, [left]) == VAT
    assert pays_vat_alone(18_000, [left], OUT, on_deposit=False)


def test_which_sum_the_payment_equals():
    assert matched_part(118_000, [A]) == TOTAL
    assert matched_part(100_000, [A]) == NET
    assert matched_part(18_000, [A]) == VAT
    assert matched_part(99_999, [A]) is None
    assert matched_part(30_000, [C]) == TOTAL  # no ƏDV: its total, not «without ƏDV»
    # two ticked: 1 000.00 + 500.00 = 1 500.00 without ƏDV; 180.00 + 90.00 = 270.00 ƏDV;
    # 1 180.00 + 590.00 = 1 770.00 in all
    assert matched_part(150_000, [A, B]) == NET
    assert matched_part(27_000, [A, B]) == VAT
    assert matched_part(177_000, [A, B]) == TOTAL
    assert matched_part(None, [A]) is None and matched_part(118_000, []) is None


def test_the_numbers_the_purpose_names():
    memo = "Odenis MT2601 00000002 nomreli e-qaime uzre, mt260100000003"
    assert named_in(memo, [A, B, C]) == [B.invoice, C.invoice]
    assert named_in("xidmet haqqi", [A, B, C]) == []
    short = OpenInvoice("MT1", "2026-01-01", 100)  # «MT1» is a part of «MT10»: not named
    assert named_in("MT10 uzre", [short]) == []


def test_named_first_then_those_the_amount_equals():
    """500.00 is B without its ƏDV; the purpose names C."""
    assert by_match([A, B, C], [C.invoice], 50_000) == [C, B, A]
    assert by_match([A, B, C], [], None) == [A, B, C]


def test_a_payment_that_covers_them_pays_each_in_full():
    assert spread(177_000, [A, B]) == ([(A.invoice, 118_000), (B.invoice, 59_000)], 0)
    # 2 000.00 − 1 770.00 = 230.00 over: an advance
    assert spread(200_000, [A, B]) == ([(A.invoice, 118_000), (B.invoice, 59_000)], 23_000)
    assert spread(None, [A, B]) == ([(A.invoice, 118_000), (B.invoice, 59_000)], 0)


def test_the_sum_without_vat_pays_each_without_its_vat():
    """1 500.00 for A and B: 1 000.00 and 500.00 — not A in full and 320.00 of B."""
    assert spread(150_000, [A, B]) == ([(A.invoice, 100_000), (B.invoice, 50_000)], 0)
    # 1 600.00: the 100.00 over the sums without ƏDV pays the oldest ƏDV
    assert spread(160_000, [A, B]) == ([(A.invoice, 110_000), (B.invoice, 50_000)], 0)
    # 700.00: not enough for A without its ƏDV — it takes all, B nothing
    assert spread(70_000, [A, B]) == ([(A.invoice, 70_000)], 0)


def test_the_vat_alone_pays_their_vat():
    """270.00 from a current account to the suppliers' deposit: 180.00 and 90.00."""
    assert pays_vat_alone(27_000, [A, B], OUT, on_deposit=False)
    assert spread(27_000, [A, B], vat_only=True) == ([(A.invoice, 18_000), (B.invoice, 9_000)], 0)
    assert payment_parts(27_000, [A, B], vat_only=True) == [
        (A.invoice, 18_000),
        (B.invoice, 9_000),
    ]
    # the deposit account itself, money in, another sum: not marked
    assert not pays_vat_alone(27_000, [A, B], OUT, on_deposit=True)
    assert not pays_vat_alone(27_000, [A, B], IN, on_deposit=False)
    assert not pays_vat_alone(150_000, [A, B], OUT, on_deposit=False)
    # the deposit account pays an e-qaimə without ƏDV in full (300.00)
    assert spread(30_000, [C], vat_only=True) == ([(C.invoice, 30_000)], 0)
