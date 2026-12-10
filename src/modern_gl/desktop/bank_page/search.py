"""The search of the bank's lines (D256), as in «Alış»: a name, a VÖEN, the
purpose of payment, an amount — several words at once («azersun 1500»), «-AA» without
AA; what was read is filtered, not read again. What it found is summed: lines, money in
and out."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

from modern_gl.application.bank import StatementLine
from modern_gl.application.bank.search import found_lines, found_summary
from modern_gl.desktop.widgets import button, caption
from modern_gl.i18n import tr


class LineSearch(QLineEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("search")
        self.setPlaceholderText(tr("Поиск: имя, VÖEN, сумма"))
        self.setClearButtonEnabled(True)
        # narrower than the other lists' search: the statement's date in the title, the
        # status, the arrows and the two buttons share the header with it
        self.setStyleSheet("QLineEdit#search { min-width: 170px; max-width: 170px; }")
        self.setToolTip(
            tr("Несколько слов — строки со всеми сразу; «-AA» — без строк с «AA». Esc очищает")
        )

    @property
    def active(self) -> bool:
        return bool(self.text().strip())

    def kept(self, lines: Sequence[StatementLine]) -> list[StatementLine]:
        return found_lines(lines, self.text())


class FoundBar(QWidget):
    """Above the lines while searching: what was found, summed, and «Отметить найденные:
    N» — until all of them are ticked (the header keeps its room for the title)."""

    def __init__(self) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.summary = caption()
        self.tick = button("", "flat", tr("Отметить галочкой все найденные строки"))
        row.addWidget(self.summary)
        row.addWidget(self.tick)
        row.addStretch(1)
        self.hide()

    def show_found(self, lines: Sequence[StatementLine], ticked: int, can_tick: bool) -> None:
        self.summary.setText(found_summary(lines))
        self.tick.setText(tr("Отметить найденные: {n}", n=len(lines)))
        self.tick.setVisible(can_tick and len(lines) > ticked)
