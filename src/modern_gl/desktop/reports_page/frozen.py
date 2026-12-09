"""Frozen columns of a report (Excel's freeze panes): the account and its name stay on the
left while the amounts scroll sideways. The captions stay on top already (`QTableView`).

A second view over the table's left edge — the same model, selection and delegate — shown
only while the table is scrolled sideways: unscrolled, the columns themselves stand there.
Its clicks, double clicks and menus are the table's."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from modern_gl.desktop.reports_page.table import (
    GroupHeader,
    ReportDelegate,
    ReportModel,
    fit_rows,
)
from modern_gl.desktop.theme import P

ScrollBar = Qt.ScrollBarPolicy
MAX_SHARE = 2  # the frozen columns take at most 1/MAX_SHARE of the table's width


def frozen_count(table: QTableView, columns) -> int:
    """The names in front of the first figure — the account and its name; as many of them
    as fit into half of the table: in a narrow window the figures need the room."""
    room = table.viewport().width() // MAX_SHARE
    count, width = 0, 0
    for i, col in enumerate(columns):
        if col.money or col.right or col.cell:
            break
        width += 0 if table.isColumnHidden(i) else table.columnWidth(i)
        if width > room:
            break
        count = i + 1
    return count


class FrozenColumns(QTableView):
    def __init__(self, table: QTableView) -> None:
        super().__init__(table)
        self.table = table
        self.count = 0
        self._fitted: set[int] = set()  # rows fit_rows set
        self.setHorizontalHeader(GroupHeader(self))
        self.setModel(table.model())
        self.setSelectionModel(table.selectionModel())
        self.setItemDelegate(ReportDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(table.selectionMode())
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFrameShape(QTableView.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(ScrollBar.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(ScrollBar.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(table.verticalScrollMode())
        self.verticalHeader().hide()
        captions = self.horizontalHeader()
        captions.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        captions.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        captions.customContextMenuRequested.connect(self._caption_menu)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.clicked.connect(table.clicked.emit)
        self.doubleClicked.connect(table.doubleClicked.emit)
        ours, theirs = self.verticalScrollBar(), table.verticalScrollBar()
        theirs.valueChanged.connect(ours.setValue)
        ours.valueChanged.connect(theirs.setValue)
        table.horizontalScrollBar().valueChanged.connect(self.place)
        table.horizontalHeader().sectionResized.connect(self.place)
        model = table.model()
        for signal in (model.modelReset, model.layoutChanged, model.columnsInserted):
            signal.connect(self.place)
        self.hide()

    def place(self, *_) -> None:
        """Over the table's first columns while it is scrolled sideways; hidden otherwise."""
        table, model = self.table, self.table.model()
        columns = model.columns if isinstance(model, ReportModel) else []
        self.count = frozen_count(table, columns)
        if not self.count or table.horizontalScrollBar().value() <= 0:
            self.hide()
            return
        self.setObjectName(table.objectName())  # a report or a list (`as_list`)
        rows = self.verticalHeader()
        rows.setDefaultSectionSize(table.verticalHeader().defaultSectionSize())
        width = 0
        for i in range(model.columnCount()):
            hidden = i >= self.count or table.isColumnHidden(i)
            self.setColumnHidden(i, hidden)
            if not hidden:
                self.setColumnWidth(i, table.columnWidth(i))
                width += table.columnWidth(i)
        captions, view = table.horizontalHeader(), table.viewport().geometry()
        self.horizontalHeader().setFixedHeight(captions.height())
        top = captions.geometry().top()
        self.setGeometry(view.left(), top, width + 1, view.bottom() - top + 1)
        self.verticalScrollBar().setValue(table.verticalScrollBar().value())
        self.show()
        self.raise_()

    def fit_rows(self) -> None:
        """The rows of a header or a total as high as the table's (`table.fit_rows`)."""
        model = self.model()
        if isinstance(model, ReportModel):
            default = self.table.verticalHeader().defaultSectionSize()
            self.verticalHeader().setDefaultSectionSize(default)
            self._fitted = fit_rows(self, model, self._fitted)

    def mousePressEvent(self, e: QMouseEvent) -> None:
        self.table.setFocus()  # the keys go on working on the table
        super().mousePressEvent(e)

    def _to_table(self, pos: QPoint, source) -> QPoint:
        return self.table.viewport().mapFromGlobal(source.mapToGlobal(pos))

    def _menu(self, pos: QPoint) -> None:
        self.table.customContextMenuRequested.emit(self._to_table(pos, self.viewport()))

    def _caption_menu(self, pos: QPoint) -> None:
        captions = self.table.horizontalHeader()
        at = captions.mapFromGlobal(self.horizontalHeader().mapToGlobal(pos))
        captions.customContextMenuRequested.emit(at)

    def paintEvent(self, e: QPaintEvent) -> None:
        """A rule on the right: the figures go under the frozen names."""
        super().paintEvent(e)
        painter = QPainter(self.viewport())
        painter.setPen(QColor(P.header_text))
        last = self.model().rowCount() - 1
        bottom = self.rowViewportPosition(last) + self.rowHeight(last) if last >= 0 else 0
        x = self.viewport().width() - 1
        painter.drawLine(x, 0, x, min(bottom, self.viewport().height()))
