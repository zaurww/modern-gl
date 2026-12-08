"""A document posted: the page shown reads again at once, the pages out of sight — when
they are shown (ten open reports must not all read the file at every posting)."""

from modern_gl.desktop.postings import PostingRow
from modern_gl.desktop.reports_page import OsvPage


def _osv_debit_turnover(osv: OsvPage, code: str) -> int:
    return next(r.turnover_dt for r in osv.model.rows if getattr(r, "code", None) == code)


def test_a_hidden_report_reads_again_only_when_shown(desktop_window, monkeypatch):
    win = desktop_window
    win.show_place(("osv",))
    osv = win.stack.currentWidget()
    assert isinstance(osv, OsvPage)
    before = _osv_debit_turnover(osv, "50")
    reads: list[int] = []
    real = osv.refresh
    monkeypatch.setattr(osv, "refresh", lambda: reads.append(1) or real())

    win.new_document()  # the trial balance is out of sight now
    page = win.stack.currentWidget()
    cat = win.session.catalog
    page.model.rows = [
        PostingRow(
            debit=cat.by_code["50"].id,
            credit=cat.by_code["51"].id,
            credit_sc=[cat.values(cat.by_code["51"].sc_kinds[0])[0].id, None, None],
            amount=50000,
        )
    ]
    assert page.save(post=True)
    assert reads == []  # not read while hidden

    win.show_place(("osv",))
    assert reads == [1]  # read once, when shown
    assert _osv_debit_turnover(osv, "50") == before + 50000  # 500.00 more into the cash


def test_the_page_shown_reads_again_at_once(desktop_window, monkeypatch):
    """The journal shown: a document posted elsewhere (the assistant, an import) is in it."""
    win = desktop_window
    journal = win.stack.currentWidget()
    reads: list[int] = []
    monkeypatch.setattr(journal, "on_postings_changed", reads.append)
    win.page_stack.postings_changed(7)
    assert reads == [7]
