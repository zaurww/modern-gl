"""Frozen columns of a report: the account and its name stay on the left while the
amounts scroll sideways (Excel's freeze panes); unscrolled — nothing over the table."""

from __future__ import annotations

from datetime import date

import pytest
from PySide6.QtCore import QPoint, Qt

from modern_gl.application.catalog import Catalog
from modern_gl.desktop import theme
from modern_gl.desktop.reports_page import OsvPage, ReportParams
from modern_gl.desktop.session import Session
from tests.helpers.contract_books import contract_books
from tests.helpers.qt import running_app

MARCH = ReportParams(date(2026, 3, 1), date(2026, 3, 31))


@pytest.fixture
def page(qtbot):
    theme.apply(running_app())
    conn, ledger, cid, _ = contract_books()
    session = Session(conn, ledger, cid, "Firma", Catalog(conn, cid), notify=lambda _: None)
    page = OsvPage(session, MARCH)
    qtbot.addWidget(page)
    page.resize(760, 500)  # narrower than the six amounts: the table scrolls sideways
    page.show()
    qtbot.waitExposed(page)
    yield page
    conn.close()


def test_the_account_and_its_name_stay_while_the_amounts_scroll(qtbot, page):
    table, frozen = page.table, page.table.frozen
    bar = table.horizontalScrollBar()
    assert bar.maximum() > 0
    assert frozen.isHidden()  # unscrolled: the columns themselves stand there
    bar.setValue(bar.maximum())
    assert frozen.isVisible()
    assert frozen.count == 2  # «Счёт» and «Наименование», not the figures
    shown = [i for i in range(page.model.columnCount()) if not frozen.isColumnHidden(i)]
    assert shown == [0, 1]
    assert frozen.width() == table.columnWidth(0) + table.columnWidth(1) + 1
    assert frozen.horizontalHeader().height() == table.horizontalHeader().height()
    for r in range(page.model.rowCount()):  # a class header, the total: as high
        assert frozen.rowHeight(r) == table.rowHeight(r)
    bar.setValue(0)
    assert frozen.isHidden()


def test_the_frozen_names_are_the_table_rows(qtbot, page):
    """A click selects the table's row, a double click opens it, as on the table."""
    table, frozen = page.table, page.table.frozen
    table.horizontalScrollBar().setValue(table.horizontalScrollBar().maximum())
    row = next(r for r, x in enumerate(page.model.rows) if getattr(x, "code", "") == "60")
    rect = frozen.visualRect(page.model.index(row, 1))
    opened = []
    table.doubleClicked.connect(lambda idx: opened.append(idx.row()))
    qtbot.mouseClick(frozen.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert table.currentIndex().row() == row
    assert table.selectionModel().isRowSelected(row)
    qtbot.mouseDClick(frozen.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert opened == [row]
    table.verticalScrollBar().setValue(table.verticalScrollBar().maximum())
    assert frozen.verticalScrollBar().value() == table.verticalScrollBar().value()
    assert frozen.indexAt(QPoint(5, 5)).row() == table.indexAt(QPoint(5, 5)).row()


def test_the_keys_move_down_the_rows_not_back_to_the_left(qtbot, page):
    table = page.table
    bar = table.horizontalScrollBar()
    bar.setValue(bar.maximum())
    table.setFocus()
    table.setCurrentIndex(page.model.index(0, 0))
    qtbot.keyClick(table, Qt.Key.Key_Down)
    assert table.currentIndex().row() == 1
    assert bar.value() == bar.maximum()


def test_no_figure_stands_half_under_the_frozen_names(qtbot, page):
    """Scrolled by pixels: at the end the last figures stand whole right of the names."""
    table = page.table
    bar = table.horizontalScrollBar()
    bar.setValue(bar.maximum())
    last = page.model.columnCount() - 1
    right = table.columnViewportPosition(last) + table.columnWidth(last)
    assert right <= table.viewport().width()
    assert table.columnViewportPosition(last) >= table.frozen.width()
