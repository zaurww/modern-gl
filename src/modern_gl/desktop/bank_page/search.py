"""The search of the bank's lines (D-new-bank-search), as in «Alış»: a name, a VÖEN, the
purpose of payment, an amount — several words at once («azersun 1500»), «-AA» without
AA; what was read is filtered, not read again. What it found is summed: lines, money in
and out."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

from modern_gl.application.bank import StatementLine
from modern_gl.desktop.widgets import button, caption
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr, word_filter


class LineSearch(QLineEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("search")
        self.setPlaceholderText(tr("Имя, VÖEN, назначение или сумма"))
        self.setClearButtonEnabled(True)
        # narrower than the other lists' search: the statement's date in the title, the
        # status, the arrows and the two buttons share the header with it
        self.setStyleSheet("QLineEdit#search { min-width: 220px; max-width: 220px; }")
        self.setToolTip(
            tr("Несколько слов — строки со всеми сразу; «-AA» — без строк с «AA». Esc очищает")
        )

    @property
    def active(self) -> bool:
        return bool(self.text().strip())

    def kept(self, lines: Sequence[StatementLine]) -> list[StatementLine]:
        if not self.active:
            return list(lines)
        keep = word_filter(self.text())
        return [line for line in lines if keep(line_text(line))]


def line_text(line: StatementLine) -> str:
    """What a line is found by: its number, names, VÖEN, purpose, accounts, the amount
    as shown (1 500.00) and as typed (1500, 1500.00, 1500,00)."""
    amount = line.money_in or line.money_out
    shown = format_minor(amount)
    typed = shown.replace(" ", "")
    return " ".join(
        (
            f"№{line.number}",
            line.counterparty,
            line.party,
            line.memo,
            line.corr,
            line.note,
            shown,
            typed,
            typed.replace(".", ","),
        )
    )


def found_summary(lines: Sequence[StatementLine]) -> str:
    """«Найдено: 3 · приход 1 500.00 · расход 200.00» — drafts too: they are what is
    looked for to change."""
    money_in = sum(line.money_in for line in lines if line.removal_id is None)
    money_out = sum(line.money_out for line in lines if line.removal_id is None)
    return tr(
        "Найдено: {n} · приход {money_in} · расход {money_out}",
        n=len(lines),
        money_in=format_minor(money_in),
        money_out=format_minor(money_out),
    )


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
