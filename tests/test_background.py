"""A large company's reports are read in a worker on its own connection (debt 6): the
window gets the same figures, later; a small one reads at once."""

from __future__ import annotations

from datetime import date

import pytest

from modern_gl.application.workspace import Workspace
from modern_gl.desktop import theme
from modern_gl.desktop.home_page import HomePage
from modern_gl.desktop.main_window import MainWindow
from modern_gl.desktop.reports_page import OsvPage
from tests.helpers.qt import running_app


@pytest.fixture
def window(qtbot, tmp_path, make_demo):
    make_demo(tmp_path / "ДЕМО ООО.gl")
    theme.apply(running_app())
    win = MainWindow(Workspace(tmp_path))
    qtbot.addWidget(win)
    win.start()
    assert win.session is not None
    win.session.working_date = date(2026, 2, 28)
    win.show()
    yield win
    win.session.background.wait()
    win.shutdown()


def test_a_small_company_reads_at_once(window):
    assert not window.session.large  # 25 postings
    window.show_place(("osv",))
    assert window.stack.currentWidget().model.rows  # no waiting


def test_a_large_company_reads_in_the_background_with_the_same_figures(window, qtbot):
    window.show_place(("osv",))
    osv = window.stack.currentWidget()
    assert isinstance(osv, OsvPage)
    at_once = [(r.code, r.closing_dt, r.closing_ct) for r in osv.model.rows if hasattr(r, "code")]
    window.session.large = True  # as with 20 000 postings and more
    osv.model.set(osv.model.columns, [])
    osv.refresh()
    qtbot.waitUntil(lambda: bool(osv.model.rows))
    later = [(r.code, r.closing_dt, r.closing_ct) for r in osv.model.rows if hasattr(r, "code")]
    assert later == at_once

    window.show_place(("home",))
    home = window.stack.currentWidget()
    assert isinstance(home, HomePage)
    qtbot.waitUntil(lambda: len(home.sections) == 4)  # with the backup (D97)
    money = [ln.figure.text() for ln in home.sections[1].lines]
    qtbot.waitUntil(
        lambda: [ln.figure.text() for ln in home.sections[1].lines] == ["1 750.00", "7 580.00"]
    )
    assert money


def test_the_last_refresh_wins_and_a_closed_page_gets_nothing(window, qtbot):
    window.session.large = True
    window.show_place(("osv",))
    osv = window.stack.currentWidget()
    shown: list = []
    osv.present = shown.append  # type: ignore[method-assign]
    osv.refresh()
    osv.refresh()
    window.session.background.wait()
    qtbot.waitUntil(lambda: len(shown) == 1)
    qtbot.wait(50)
    assert len(shown) == 1  # the first run's result was dropped


def test_a_read_queued_before_the_company_closes_is_not_shown(window, qtbot):
    """The worker finished, its result waits in the event loop, the company is closed (its
    file too): the page is not filled with it on a closed company."""
    window.session.large = True
    window.show_place(("osv",))
    osv = window.stack.currentWidget()
    shown: list = []
    osv.present = shown.append  # type: ignore[method-assign]
    session = window.session
    osv.refresh()
    window.company.close()  # waits for the worker, drops the pages, closes the file
    qtbot.wait(100)  # the queued result is delivered now, if at all
    assert shown == []
    assert session.closed
    window.start()  # the fixture closes it again


def test_a_report_being_read_says_so_and_not_that_there_is_nothing(window, qtbot):
    """A large company's report waits its turn behind another read (seen live: the trial
    balance of 107 000 postings said «Нет данных» for the two minutes «Bu gün» took): it
    says it is being read; with the figures it shows them, and a report already on the
    screen keeps its figures while it is read again."""
    window.session.large = True
    window.show_place(("osv",))
    osv = window.stack.currentWidget()
    assert isinstance(osv, OsvPage)
    assert osv.stack.currentWidget() is osv.reading  # asked for, not here yet
    qtbot.waitUntil(lambda: bool(osv.model.rows))
    assert osv.stack.currentWidget() is osv.table
    osv.refresh()
    assert osv.stack.currentWidget() is osv.table  # the old figures stay until the new come
    window.session.background.wait()


def test_overtaken_runs_leave_no_handler_behind(qtbot, tmp_path):
    """A page refreshed three times while the worker was busy: the two runs it overtook
    are never read — their handlers go too, not kept for the program's life."""
    import sqlite3

    from PySide6.QtCore import QObject

    from modern_gl.desktop.background import Background

    path = tmp_path / "file.db"
    sqlite3.connect(path).close()
    background, owner, shown = Background(), QObject(), []
    for n in (1, 2, 3):
        background.run(owner, None, path, True, lambda _conn, n=n: n, shown.append, print)  # type: ignore[arg-type]
    background.wait()
    qtbot.waitUntil(lambda: shown == [3])
    assert background._handlers == {}
