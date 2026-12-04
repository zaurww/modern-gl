"""Which documents a list shows: all of them, the drafts or the posted ones — one quiet
button with a menu, the same in every list of documents (the journal, purchases and sales,
the bank's lines, the warehouse). The choice lives with its page and is not remembered
between sessions: a list that opens cut by yesterday's choice hides documents."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QPushButton

from modern_gl.desktop.widgets import MenuItem, menu_button, trailing_icon
from modern_gl.i18n import N_, tr

ALL, DRAFTS, POSTED = "", "draft", "posted"
NAMES = {ALL: N_("Статус: все"), DRAFTS: N_("Черновики"), POSTED: N_("Проведённые")}


class StatusFilter(QPushButton):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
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
        """Whether a document of this status is shown (anything not posted is a draft)."""
        return not self.status or (status == POSTED) == (self.status == POSTED)

    @property
    def wanted(self) -> str | None:
        """The status for a query; None — every document."""
        return self.status or None

    def _items(self) -> list[MenuItem]:
        return [(tr(name), lambda s=status: self.choose(s)) for status, name in NAMES.items()]

    def _show(self) -> None:
        self.setText(tr(NAMES[self.status]))
