"""Rows of a list marked by a tick (D-new): the tick stands in the first column, the one
in its caption ticks every row. A click on a row is only the cursor.

The model gives the ticks: `CheckStateRole` and `ItemIsUserCheckable` of its first
column, and three methods for the caption — `ticks_on()`, `all_ticked()`, `tick_all(on)`."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QKeySequence, QMouseEvent, QPainter, QShortcut
from PySide6.QtWidgets import QHeaderView, QStyle, QStyleOptionViewItem, QTableView

from modern_gl.desktop.theme import P

TICK = 14  # px: the box of a tick with its border (theme: `QTableView::indicator`)
TICK_ROOM = 22  # the box and the gap to the text after it


def on_tick(view: QTableView, pos: QPoint) -> bool:
    """Is `pos` on the tick of a row?"""
    index = view.indexAt(pos)
    if not index.isValid() or index.column():
        return False
    if not index.flags() & Qt.ItemFlag.ItemIsUserCheckable:
        return False
    return pos.x() - view.visualRect(index).left() <= TICK_ROOM + 8


def double_click_ticks(view: QTableView, event: QMouseEvent) -> bool:
    """Two quick clicks on a tick are two ticks, not «open the document»: True — taken."""
    return on_tick(view, event.position().toPoint())


def bind_space(view: QTableView, slot) -> QShortcut:
    """Space on the list (not while typing a search): the selected rows ticked."""
    space = QShortcut(QKeySequence(Qt.Key.Key_Space), view)
    space.setContext(Qt.ShortcutContext.WidgetShortcut)
    space.activated.connect(slot)
    return space


class TickHeader(QHeaderView):
    """Column captions; the first has the tick of every row when the model has ticks."""

    def __init__(self, parent=None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._ticking = False  # the mouse went down on the tick of the caption

    def _band(self) -> int:
        """Height of a line above the captions (the groups of a report)."""
        return 0

    def tick_rect(self) -> QRect | None:
        model = self.model()
        if model is None or not self.count() or not getattr(model, "ticks_on", bool)():
            return None
        band = self._band()
        top = band + (self.height() - band - TICK) // 2
        return QRect(self.sectionViewportPosition(0) + 11, top, TICK, TICK)

    def tick_pressed(self, e: QMouseEvent) -> bool:
        """The press on the tick: every row ticked, or none — not a sort, not an edge."""
        box = self.tick_rect()
        if box is None or not box.adjusted(-6, -6, 6, 6).contains(e.position().toPoint()):
            return False
        model = self.model()
        self._ticking = True
        model.tick_all(not model.all_ticked())  # type: ignore[attr-defined]
        self.viewport().update()
        return True

    def tick_released(self) -> bool:
        ticking, self._ticking = self._ticking, False
        return ticking

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if not self.tick_pressed(e):
            super().mousePressEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if not self.tick_released():
            super().mouseReleaseEvent(e)

    def paintSection(self, painter, rect, logicalIndex) -> None:
        box = self.tick_rect() if logicalIndex == 0 else None
        painter.save()  # the style clips to what it is given
        super().paintSection(painter, rect.adjusted(TICK_ROOM if box else 0, 0, 0, 0), logicalIndex)
        painter.restore()
        if box is not None:
            self.paint_tick(painter, rect, box)

    def paint_tick(self, painter: QPainter, rect: QRect, box: QRect) -> None:
        table = self.parent()
        assert isinstance(table, QTableView)
        option = QStyleOptionViewItem()
        option.rect = box
        ticked = self.model().all_ticked()  # type: ignore[attr-defined]
        on = QStyle.StateFlag.State_On if ticked else QStyle.StateFlag.State_Off
        option.state = QStyle.StateFlag.State_Enabled | on
        check = QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck
        table.style().drawPrimitive(check, option, painter, table)
        painter.save()  # the rule under the captions goes on under the tick
        painter.setPen(QColor(P.hairline))
        painter.drawLine(rect.left(), rect.bottom(), rect.left() + TICK_ROOM, rect.bottom())
        painter.restore()
