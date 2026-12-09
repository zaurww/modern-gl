"""Three kinds of table (DESIGN.md §4): a list fills the page (one text column grows), a
report is as wide as its text (the free room on the right), an entry table is edited.
A page builds none of its own."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication

from modern_gl.desktop.list_table import ListTable
from modern_gl.desktop.reports_page import Column, ReportModel, ReportTable

DESKTOP = Path(__file__).parent.parent / "src" / "modern_gl" / "desktop"

KINDS = {
    "list_table.py": "список",
    "reports_page/report_table.py": "отчёт",
    "reports_page/frozen.py": "отчёт",  # its frozen columns: a view over its left edge
    # entry tables: cells edited from the keyboard as in 1C
    "postings/table.py": "ввод",
    "inventory_document_page/lines_table.py": "ввод",
    "landed_cost_page/table.py": "ввод",
    "eqaime_import_form.py": "ввод",  # the parties and the renames of an import
}

OWN_TABLE = re.compile(r"\bQTable(View|Widget)\(|\(QTable(View|Widget)\)")
OWN_TREE = re.compile(r"\bQTreeWidget\(|\(QTreeWidget\)")
# a list with ticks or groups stays a QTreeWidget, its widths — fit_tree; the e-qaimə
# reconciliation narrows its own way: no sideways scrolling, the long text cut
TREES = {"eqaime_reconciliation_page.py"}


def test_no_page_builds_a_table_of_its_own():
    own = [
        str(path.relative_to(DESKTOP))
        for path in DESKTOP.rglob("*.py")
        if OWN_TABLE.search(path.read_text(encoding="utf-8"))
        and path.relative_to(DESKTOP).as_posix() not in KINDS
    ]
    assert own == [], "таблица — ListTable, ReportTable или таблица ввода (DESIGN.md §4)"


def test_a_tree_list_is_as_wide_as_a_list():
    loose = [
        path.relative_to(DESKTOP).as_posix()
        for path in DESKTOP.rglob("*.py")
        if OWN_TREE.search(text := path.read_text(encoding="utf-8"))
        and "fit_tree(" not in text
        and path.relative_to(DESKTOP).as_posix() not in TREES
    ]
    assert loose == [], "дерево-список — ширины через list_table.fit_tree (D133)"


def test_a_list_table(qtbot):
    """Rows chosen whole, one at a time, no grid, no row numbers, not edited («Долг» 14)."""
    table = ListTable(QStringListModel(["a", "b"]), 32, wrap=False)
    qtbot.addWidget(table)
    assert table.objectName() == "list"
    assert table.selectionBehavior() == QAbstractItemView.SelectionBehavior.SelectRows
    assert table.selectionMode() == QAbstractItemView.SelectionMode.SingleSelection
    assert table.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
    assert not table.showGrid() and not table.wordWrap()
    assert table.verticalHeader().isHidden()
    assert table.verticalHeader().defaultSectionSize() == 32


def test_no_page_sets_up_a_list_by_hand():
    # a report table shown as a list (purchases, sales, the chart): `as_list`, D249
    allowed = {"list_table.py", "reports_page/report_table.py"}
    bad = [
        p.relative_to(DESKTOP).as_posix()
        for p in DESKTOP.rglob("*.py")
        if 'setObjectName("list")' in p.read_text(encoding="utf-8")
        and p.relative_to(DESKTOP).as_posix() not in allowed
    ]
    assert not bad, f"таблица-список настраивается вручную: {bad} — ListTable"


def test_enter_opens_a_row_of_a_list(qtbot):
    table = ListTable(QStringListModel(["a", "b"]))
    qtbot.addWidget(table)
    table.setCurrentIndex(table.model().index(1, 0))
    with qtbot.waitSignal(table.doubleClicked) as opened:
        qtbot.keyClick(table, Qt.Key.Key_Return)
    assert opened.args[0].row() == 1


ROWS = [("01.03.2026", "Аренда офиса", 150_000), ("02.03.2026", "Связь", 4_500)]
COLUMNS = [
    Column("Дата", lambda r: r[0], width=110),
    Column("Содержание", lambda r: r[1]),
    Column("Сумма", lambda r: r[2], money=True),
]


def _shown(table, width: int) -> None:
    table.resize(width, 300)
    table.show()
    QApplication.processEvents()


def test_list_fills_the_page_with_its_text_column(qtbot):
    model = ReportModel()
    table = ListTable(model, wrap=False)
    qtbot.addWidget(table)
    model.set(COLUMNS, ROWS)
    _shown(table, 900)
    widths = [table.columnWidth(i) for i in range(3)]
    assert table.fill_column() == 1  # the memo: no width of its own, not an amount
    assert sum(widths) == table.viewport().width()  # no room left, the last column whole
    assert widths[1] > widths[0] and widths[1] > widths[2]
    _shown(table, 1300)
    assert table.columnWidth(1) == widths[1] + 400  # a wider window: the memo grows
    assert table.columnWidth(2) == widths[2]


def test_report_keeps_the_free_room_on_the_right(qtbot):
    model = ReportModel()
    table = ReportTable(model)
    qtbot.addWidget(table)
    model.set(COLUMNS, ROWS)
    table.layout_columns()
    _shown(table, 1300)
    assert sum(table.columnWidth(i) for i in range(3)) < table.viewport().width() - 600


def test_a_report_table_as_a_list_fills_the_page(qtbot):
    """Purchases, sales, the chart (D249): a report table shown as a list — no grid, the
    memo takes the free room, so the amount stands at the right edge."""
    model = ReportModel()
    table = ReportTable(model)
    table.as_list()
    qtbot.addWidget(table)
    model.set(COLUMNS, ROWS)
    table.layout_columns()
    _shown(table, 1300)
    assert table.objectName() == "list" and not any(model.banded)
    assert sum(table.columnWidth(i) for i in range(3)) == table.viewport().width()
    assert table.columnWidth(1) > table.columnWidth(0) + table.columnWidth(2)
    assert table.rowHeight(0) == 34


def test_only_the_headers_and_totals_are_given_a_height(qtbot, monkeypatch):
    """A trial balance of 10 000 rows: the rows are of the default height by themselves;
    only a header (air above it) and a total (room for the rule) are set, one by one."""
    from modern_gl.desktop.reports_page.table import ROW_HEIGHT, SECTION_HEIGHT, TOTAL_HEIGHT

    rows = [("01.03.2026", f"Строка {n}", n * 100) for n in range(2000)]
    model = ReportModel()
    table = ReportTable(model)
    qtbot.addWidget(table)
    set_heights: list[int] = []
    real = table.setRowHeight
    monkeypatch.setattr(table, "setRowHeight", lambda r, h: set_heights.append(r) or real(r, h))
    model.set(COLUMNS, rows, section=lambda r: r is rows[0], total=lambda r: r is rows[-1])
    table.layout_columns()
    assert sorted(set_heights) == [0, 1999]
    assert (table.rowHeight(0), table.rowHeight(1), table.rowHeight(1999)) == (
        SECTION_HEIGHT,
        ROW_HEIGHT,
        TOTAL_HEIGHT,
    )
    # another view of the page: the header and the total stand elsewhere, the old
    # places are plain rows again
    set_heights.clear()
    model.set(COLUMNS, rows, total=lambda r: r is rows[5])
    table.layout_columns()
    assert len(set_heights) <= 3
    assert (table.rowHeight(0), table.rowHeight(5), table.rowHeight(1999)) == (
        ROW_HEIGHT,
        TOTAL_HEIGHT,
        ROW_HEIGHT,
    )
