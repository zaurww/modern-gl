"""Which documents a list shows: all of them, the drafts or the posted ones — one quiet
button with a menu, the same in every list of documents (the journal, purchases and sales,
the bank's lines, the warehouse). The choice lives with its page and is not remembered
between sessions: a list that opens cut by yesterday's choice hides documents. The bank's
lines have one more: the bank's lines deleted (D-new-bank-marked-menu) — seen only there."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QPushButton

from modern_gl.desktop.widgets import MenuItem, menu_button, trailing_icon
from modern_gl.i18n import N_, tr

ALL, DRAFTS, POSTED, REMOVED = "", "draft", "posted", "removed"
NAMES = {ALL: N_("Статус: все"), DRAFTS: N_("Черновики"), POSTED: N_("Проведённые")}
REMOVED_NAME = N_("Удалённые")


class StatusFilter(QPushButton):
    changed = Signal()

    def __init__(self, removed: bool = False) -> None:
        super().__init__()
        self.removed = removed  # «Удалённые» offered: the bank's deleted lines
        self.setObjectName("flatMenu")
        self.setToolTip(tr("Какие документы показать: все, черновики или проведённые"))
        self.status = ALL
        trailing_icon(self)
        menu_button(self, self._items)
        self._show()

    def choose(self, status: str) -> None:
        if status != self.status:
            self.status = status
            self._show()
            self.changed.emit()

    def keeps(self, status: str) -> bool:
        """Whether a document of this status is shown (anything not posted is a draft);
        a deleted line — only by «Удалённые»."""
        if status == REMOVED or self.status == REMOVED:
            return status == self.status
        return not self.status or (status == POSTED) == (self.status == POSTED)

    @property
    def wanted(self) -> str | None:
        """The status for a query; None — every document."""
        return self.status or None

    def _items(self) -> list[MenuItem]:
        names = {**NAMES, REMOVED: REMOVED_NAME} if self.removed else NAMES
        return [(tr(name), lambda s=status: self.choose(s)) for status, name in names.items()]

    def _show(self) -> None:
        self.setText(tr(REMOVED_NAME if self.status == REMOVED else NAMES[self.status]))
