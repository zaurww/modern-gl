"""The window of a change to the marked lines of the bank (D-new-bank-search): what they
get — a counterparty, a kind of operation, an element of a directory (an expense item, a
contract) — typed and found as in a statement's line (`PickBox`)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel

from modern_gl.desktop.pick import PickBox
from modern_gl.desktop.theme import fonts
from modern_gl.i18n import tr

Items = Sequence[tuple[str, object]]  # (label in the list, data)


class BulkChangeDialog(QDialog):
    """One field to choose in (`items`) — or, with `directories`, the directory first and
    its elements in the field (`items_of` gives them)."""

    def __init__(
        self,
        title: str,
        caption: str,
        items: Items,
        hint: str,
        parent=None,
        *,
        directories: Items = (),
        items_of: Callable[[object], Items] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self.items_of = items_of
        form = QFormLayout(self)
        self.directory = QComboBox()
        for label, data in directories:
            self.directory.addItem(label, data)
        self.directory.currentIndexChanged.connect(lambda _i: self._fill())
        if directories:
            form.addRow(tr("Справочник"), self.directory)
        self.choice = PickBox(tr("Начните вводить…"))
        form.addRow(caption, self.choice)
        if directories:
            self._fill()
        else:
            self._fill_with(items)
        note = QLabel(hint)
        note.setObjectName("tertiary")
        note.setFont(fonts().small)
        note.setWordWrap(True)
        form.addRow(note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _fill(self) -> None:
        if self.items_of is not None:
            self._fill_with(self.items_of(self.directory.currentData()))

    def _fill_with(self, items: Items) -> None:
        self.choice.clear()
        for label, data in items:
            self.choice.addItem(label, data)
        if len(items) == 1:
            self.choice.setCurrentIndex(0)

    def chosen(self) -> object:
        """The data of what is chosen; None — nothing."""
        return self.choice.currentData()
