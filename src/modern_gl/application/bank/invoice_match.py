"""A payment against the unpaid e-qaimə of its counterparty (D240): which
ones its purpose names, which sum of them it equals — the total, the sum without the ƏDV
(the ƏDV goes through the deposit account) or the ƏDV alone — and what each takes of it."""

from __future__ import annotations

from collections.abc import Sequence

from modern_gl.application.bank.deposit_import import invoices_in
from modern_gl.application.bank.operations import OUT, allocate, net_first
from modern_gl.application.invoices import OpenInvoice

TOTAL, NET, VAT = "total", "net", "vat"
PARTS = (TOTAL, NET, VAT)  # asked in this order: an e-qaimə without ƏDV matches by its total
LONG_ENOUGH = 6  # a shorter number may be a part of another word of the purpose


def part(invoice: OpenInvoice, which: str) -> int:
    """What is left to pay of the e-qaimə: in all, without its ƏDV, the ƏDV."""
    vat = min(max(invoice.vat, 0), invoice.amount)
    return {TOTAL: invoice.amount, NET: invoice.amount - vat, VAT: vat}[which]


def matched_part(amount: int | None, invoices: Sequence[OpenInvoice]) -> str | None:
    """Which sum of these e-qaimə the payment equals (None — none of them). With nothing
    but their ƏDV left to pay, their total is that ƏDV: the payment is of the ƏDV."""
    if not amount or not invoices:
        return None
    sums = {which: sum(part(i, which) for i in invoices) for which in PARTS}
    if sums[VAT] == amount and not sums[NET]:
        return VAT
    return next((which for which in PARTS if sums[which] == amount), None)


def named_in(memo: str, invoices: Sequence[OpenInvoice]) -> list[str]:
    """The e-qaimə of the list the purpose of payment names (read without spaces, as the
    bank breaks it anywhere)."""
    text = "".join(memo.split()).upper()
    numbers = set(invoices_in(memo))
    return [
        i.invoice
        for i in invoices
        if i.invoice in numbers or (len(i.invoice) >= LONG_ENOUGH and i.invoice.upper() in text)
    ]


def by_match(
    invoices: Sequence[OpenInvoice], named: Sequence[str], amount: int | None
) -> list[OpenInvoice]:
    """The list to check a payment against: the ones its purpose names first, then the
    ones a sum of which it equals, the rest as they were (oldest first)."""
    return sorted(
        invoices, key=lambda i: (i.invoice not in named, matched_part(amount, [i]) is None)
    )


def pays_vat_alone(
    amount: int | None, invoices: Sequence[OpenInvoice], direction: str, on_deposit: bool
) -> bool:
    """A payment out of a current account that equals the ƏDV of the e-qaimə and nothing
    else of them: the ƏDV sent to the supplier's deposit account (D145)."""
    return direction == OUT and not on_deposit and matched_part(amount, invoices) == VAT


def payment_parts(
    amount: int | None, invoices: Sequence[OpenInvoice], vat_only: bool = False
) -> list[tuple[str, int]]:
    """(number, the most the payment pays of it) for `payment_lines`. The ƏDV alone
    (`vat_only`: the deposit account, or `pays_vat_alone`) pays their ƏDV — an e-qaimə
    without it, all of it; a payment that covers them pays each in full; a smaller one —
    each without its ƏDV first, then the ƏDV, oldest first (`net_first`)."""
    if vat_only:
        return [(i.invoice, part(i, VAT) or i.amount) for i in invoices]
    if amount is None or amount >= sum(i.amount for i in invoices):
        return [(i.invoice, i.amount) for i in invoices]
    parts = net_first(amount, [(i.amount, i.vat) for i in invoices])
    return [(i.invoice, p) for i, p in zip(invoices, parts, strict=True)]


def spread(
    amount: int | None, invoices: Sequence[OpenInvoice], vat_only: bool = False
) -> tuple[list[tuple[str, int]], int]:
    """What each e-qaimə takes of the payment (those that take nothing are left out) and
    what is left of it — an advance. No amount: each takes what it may."""
    parts = payment_parts(amount, invoices, vat_only)
    if amount is None:
        return [(n, p) for n, p in parts if p], 0
    paid, left = allocate(amount, [p for _, p in parts])
    return [(n, p) for (n, _), p in zip(parts, paid, strict=True) if p], left
