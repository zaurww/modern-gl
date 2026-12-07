"""The list of e-qaimə in a payment (bank): what is left to pay is shown as the sum
without ƏDV, the ƏDV and the total."""

from __future__ import annotations

from modern_gl.application.invoices import DRAFT, OpenInvoice
from modern_gl.desktop.bank_operation_page.common import offer_invoices
from modern_gl.desktop.pick import SuggestBox
from modern_gl.i18n import set_language


def labels(qtbot, invoices, later=()) -> list[str]:
    set_language("ru")
    box = SuggestBox()
    qtbot.addWidget(box)
    offer_invoices(box, invoices, later)
    return [box.itemText(i) for i in range(box.count())]


def test_sum_without_vat_then_vat_then_total(qtbot):
    """1 180.00 to pay, 180.00 of it ƏDV: 1 180.00 − 180.00 = 1 000.00 without it."""
    invoice = OpenInvoice("MT2601000001", "2026-01-15", 118_000, vat=18_000)
    assert labels(qtbot, [invoice]) == [
        "MT2601000001 · 15.01.2026 · 1 000.00 + ƏDV 180.00 = 1 180.00"
    ]


def test_without_vat_only_the_sum(qtbot):
    invoice = OpenInvoice("MT2601000002", "2026-01-16", 50_000)
    assert labels(qtbot, [invoice]) == ["MT2601000002 · 16.01.2026 · 500.00"]


def test_only_the_vat_is_left(qtbot):
    """The sum is paid, the ƏDV is not: 180.00 left, all of it ƏDV — no «0.00 +»."""
    invoice = OpenInvoice("MT2601000003", "2026-01-17", 18_000, vat=18_000)
    assert labels(qtbot, [invoice]) == ["MT2601000003 · 17.01.2026 · ƏDV 180.00"]


def test_marks_stay_after_the_amounts(qtbot):
    """A draft's and a later one's marks, and «several» after two of the day."""
    first = OpenInvoice("A1", "2026-02-01", 23_600, DRAFT, 3_600)  # 236.00 − 36.00 = 200.00
    second = OpenInvoice("A2", "2026-02-02", 10_000)
    later = OpenInvoice("A3", "2026-03-01", 11_800, vat=1_800)  # 118.00 − 18.00 = 100.00
    assert labels(qtbot, [first, second], [later]) == [
        "A1 · 01.02.2026 · 200.00 + ƏDV 36.00 = 236.00 · черновик",
        "A2 · 02.02.2026 · 100.00",
        "A3 · 01.03.2026 · 100.00 + ƏDV 18.00 = 118.00 · позже оплаты",
        "Несколько e-qaimə…",
    ]
