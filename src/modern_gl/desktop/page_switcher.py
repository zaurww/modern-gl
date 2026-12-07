"""Ctrl+Tab (D239): the pages shown lately, the last one first — as Alt+Tab
among windows. Ctrl is held: Tab goes down the list, Shift+Tab up; Ctrl let go shows the
page chosen. One quick Ctrl+Tab is «the page before this one», and again — back.

What is listed comes from the window (`PageStack.history`)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QKeyEvent
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from modern_gl.desktop.theme import fonts

WIDTH = 420
ROW = 32
SHOWN_ROWS = 12
KEY_ROLE = Qt.ItemDataRole.UserRole


class PageSwitcher(QFrame):
    """`pages` — (key, title, icon), the page shown first; `choose(key)` shows a page."""

    def __init__(
        self,
        parent: QWidget,
        pages: list[tuple[Any, str, QIcon]],
        choose: Callable[[Any], None],
    ) -> None:
        super().__init__(parent, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Popup)
        self.setObjectName("switcher")  # the look of Ctrl+K: one kind of window over the page
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._choose = choose
        self.setFixedWidth(WIDTH)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.list = QListWidget()
        self.list.setObjectName("paletteList")
        self.list.setFont(fonts().body)
        self.list.setIconSize(QSize(16, 16))
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.itemClicked.connect(self._clicked)
        lay.addWidget(self.list)
        for key, title, icon in pages:
            item = QListWidgetItem(icon, title)
            item.setData(KEY_ROLE, key)
            item.setSizeHint(QSize(0, ROW))
            self.list.addItem(item)
        self.list.setFixedHeight(ROW * min(len(pages), SHOWN_ROWS) + 4)
        self.list.setCurrentRow(0)

    def open(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.adjustSize()
            corner = parent.mapToGlobal(parent.rect().topLeft())
            self.move(
                corner.x() + (parent.width() - WIDTH) // 2,
                corner.y() + max((parent.height() - self.height()) // 2, 0),
            )
        self.show()
        self.setFocus()

    def step(self, by: int) -> None:
        """Down the list (or up), round and round."""
        row = (self.list.currentRow() + by) % self.list.count()
        self.list.setCurrentRow(row)
        self.list.scrollToItem(self.list.item(row))

    def current_key(self) -> Any:
        return self.list.currentItem().data(KEY_ROLE)

    def titles(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def commit(self) -> None:
        """Show the page chosen."""
        key = self.current_key()
        self.close()
        self._choose(key)

    def _clicked(self, item: QListWidgetItem) -> None:
        self.list.setCurrentItem(item)
        self.commit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if key == Qt.Key.Key_Backtab or (key == Qt.Key.Key_Tab and shift) or key == Qt.Key.Key_Up:
            self.step(-1)
        elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Down):
            self.step(1)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.commit()
        elif key == Qt.Key.Key_Escape:
            self.close()  # stay on the page shown
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Control and not event.isAutoRepeat():
            self.commit()
            return
        super().keyReleaseEvent(event)
