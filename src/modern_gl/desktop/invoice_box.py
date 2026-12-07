"""The e-qaimə a payment pays (D240): a field with a table under it — the
unpaid e-qaimə of the counterparty with what is left of each without the ƏDV, the ƏDV and
in all. What the payment agrees with is green: a number its purpose names, a sum it
equals. Rows are ticked (Space, a click): one payment over several e-qaimə.

↑↓ — a row, Space — tick it, Enter — take the ticked (or the row), Esc — as it was;
leaving the field takes the ticked too. A number typed is kept as typed (an advance, an
e-qaimə not loaded yet); typing narrows the table.

The rules — which sum is matched, what each e-qaimə takes — are the application's
(`application/bank/invoice_match.py`)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modern_gl.application.bank.invoice_match import (
    NET,
    TOTAL,
    VAT,
    by_match,
    matched_part,
    named_in,
    part,
)
from modern_gl.application.invoices import DRAFT, PORTAL, OpenInvoice
from modern_gl.desktop.list_table import fit_tree
from modern_gl.desktop.pick import ENTER, OPEN, SuggestBox
from modern_gl.desktop.theme import P, fonts
from modern_gl.desktop.widgets import button, ru_date, tick_icon
from modern_gl.domain.money import format_minor
from modern_gl.i18n import N_, fold, tr

# an e-qaimə the books do not have yet: an imported draft, or only seen on the portal
SOURCES = {DRAFT: N_("черновик"), PORTAL: N_("с портала")}
NUMBER, DAY, MARKS = 0, 1, 5
COLUMN = {NET: 2, VAT: 3, TOTAL: 4}  # the sums left to pay, as they are added up
WIDTH = 720
MONEY_WIDTH = 104
ROW = 30
SHOWN_ROWS = 8
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def left_to_pay(invoice: OpenInvoice) -> str:
    """What is left to pay of an e-qaimə: «1 000.00 + ƏDV 180.00 = 1 180.00» — without
    the ƏDV, the ƏDV, the total; with no ƏDV — the sum alone, with nothing but it — the ƏDV."""
    total, vat = invoice.amount, invoice.vat
    if not vat:
        return format_minor(total)
    if vat >= total:
        return f"ƏDV {format_minor(vat)}"
    return f"{format_minor(total - vat)} + ƏDV {format_minor(vat)} = {format_minor(total)}"


def summary(ticked: Sequence[OpenInvoice], amount: int | None) -> str:
    """Under the table (rich text): the three sums of the ticked — the one the payment
    equals is green — and what the payment does to them."""
    if not ticked:
        return tr("Пробел — отметить · Enter — выбрать")
    sums = {which: sum(part(i, which) for i in ticked) for which in (NET, VAT, TOTAL)}
    matched = matched_part(amount, ticked)

    def shown(which: str) -> str:
        text = format_minor(sums[which])
        return f'<span style="color:{P.green}">{text}</span>' if which == matched else text

    if not sums[VAT]:
        figures = shown(TOTAL)
    elif not sums[NET]:  # nothing but the ƏDV is left of them
        figures = f"ƏDV {shown(VAT)}"
    else:
        figures = f"{shown(NET)} + ƏDV {shown(VAT)} = {shown(TOTAL)}"
    lines = [tr("Отмечено: {n}", n=len(ticked)) + f" · {figures}"]
    if amount:
        lines.append(_outcome(amount, sums, matched))
    return "<br>".join(lines)


def _outcome(amount: int, sums: dict[str, int], matched: str | None) -> str:
    paid = tr("Оплата {amount}", amount=format_minor(amount))
    if matched == TOTAL:
        return f"{paid} — " + tr("e-qaimə оплачиваются полностью")
    if matched == NET:
        left = tr("останется ƏDV {left}", left=format_minor(sums[VAT]))
        return f"{paid} — " + tr("сумма без ƏDV") + f" · {left}"
    if matched == VAT:
        left = tr("останется без ƏDV {left}", left=format_minor(sums[NET]))
        return f"{paid} — ƏDV" + (f" · {left}" if sums[NET] else "")
    if amount > sums[TOTAL]:
        return f"{paid} · " + tr("аванс {left}", left=format_minor(amount - sums[TOTAL]))
    return f"{paid} · " + tr("останется {left}", left=format_minor(sums[TOTAL] - amount))


class _KeepColor(QStyledItemDelegate):
    """The row with the cursor keeps the color of its cells: green stays green."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        color = index.data(Qt.ItemDataRole.ForegroundRole)
        if color is not None:
            option.palette.setBrush(QPalette.ColorRole.HighlightedText, color)


class InvoicePanel(QFrame):
    """The table itself, over the window under the field: it never takes the cursor."""

    toggled = Signal(int)  # a row clicked
    done = Signal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("invoicePanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(6)
        self.tree.setHeaderLabels(["E-qaimə", tr("Дата"), tr("Без ƏDV"), "ƏDV", tr("Итого"), ""])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setFrameShape(QFrame.Shape.NoFrame)
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setFont(fonts().body)
        self.tree.setItemDelegate(_KeepColor(self.tree))
        self.tree.header().setSectionsClickable(False)
        self.tree.header().setMinimumSectionSize(MONEY_WIDTH)  # air between the sums
        fit_tree(self.tree, MARKS)
        for column in COLUMN.values():
            self.tree.headerItem().setTextAlignment(column, RIGHT)
        self.tree.itemClicked.connect(
            lambda item, _column: self.toggled.emit(self.tree.indexOfTopLevelItem(item))
        )
        lay.addWidget(self.tree)
        bottom = QHBoxLayout()
        self.summary = QLabel()
        self.summary.setObjectName("secondary")
        self.summary.setFont(fonts().small)
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        bottom.addWidget(self.summary, 1)
        self.btn_done = button(tr("Готово"), tooltip="Enter")
        self.btn_done.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_done.clicked.connect(self.done)
        bottom.addWidget(self.btn_done)
        lay.addLayout(bottom)
        self.setFixedWidth(WIDTH)

    def fill(self, rows: Sequence[tuple[list[str], bool, set[int]]], current: int) -> None:
        """`rows`: the texts of a row, whether it is ticked, the columns that agree."""
        self.tree.clear()
        for texts, ticked, green in rows:
            item = QTreeWidgetItem(texts)
            item.setIcon(NUMBER, tick_icon(ticked))
            for column in COLUMN.values():
                item.setTextAlignment(column, RIGHT)
            for column in green:
                item.setForeground(column, QColor(P.green))
            item.setForeground(MARKS, QColor(P.green if NUMBER in green else P.secondary))
            self.tree.addTopLevelItem(item)
        self.set_current(current)
        self.tree.setFixedHeight(
            self.tree.header().sizeHint().height() + ROW * min(len(rows), SHOWN_ROWS) + 4
        )
        self.adjustSize()

    def current(self) -> int:
        item = self.tree.currentItem()
        return self.tree.indexOfTopLevelItem(item) if item is not None else -1

    def set_current(self, row: int) -> None:
        item = self.tree.topLevelItem(row) if row >= 0 else None
        self.tree.setCurrentItem(item)  # pyright: ignore[reportArgumentType] None: no row
        if item is not None:
            self.tree.scrollToItem(item)


class InvoiceBox(SuggestBox):
    """`payment` — asked as the table opens: the amount typed so far (None — none yet)
    and the purpose of payment. One e-qaimə taken is `activated`, as from any list;
    several — `picked` with them, oldest first."""

    picked = Signal(object)  # list[OpenInvoice]

    def __init__(self, placeholder: str = "", parent: QWidget | None = None) -> None:
        super().__init__(placeholder, parent)
        self.payment: Callable[[], tuple[int | None, str]] = lambda: (None, "")
        self.later: set[str] = set()  # dated after the payment (an advance finds its purchase)
        self.applied: list[str] = []  # the numbers taken
        self.ticked: list[str] = []  # the numbers ticked while the table is open
        self._amount: int | None = None
        self._named: list[str] = []
        self._rows: list[OpenInvoice] = []
        self._panel: InvoicePanel | None = None

    def offer(self, invoices: Sequence[OpenInvoice], later: Sequence[OpenInvoice] = ()) -> None:
        """The unpaid e-qaimə to choose from; what is typed stays."""
        typed = self.text()
        self.clear()
        for i in (*invoices, *later):
            self.addItem(f"{i.invoice} · {ru_date(i.doc_date)} · {left_to_pay(i)}", i, i.invoice)
        self.later = {i.invoice for i in later}
        known = {i.invoice for i in self.invoices()}
        self.applied = [n for n in self.applied if n in known]
        self.setText(typed)

    def invoices(self) -> list[OpenInvoice]:
        return [data for _, data, _ in self._items if isinstance(data, OpenInvoice)]

    # ---- the table -----------------------------------------------------------------------

    def focusInEvent(self, event) -> None:
        """With a number written too (a line of a bank's file comes with it): the table
        is what it is checked against."""
        super().focusInEvent(event)  # an empty field offers by itself
        if self.text() and not self.isReadOnly() and self.invoices():
            QTimer.singleShot(0, self._offer)

    def panel_shown(self) -> bool:
        return self._panel is not None and self._panel.isVisible()

    def _open(self, text: str, everything: bool = False) -> None:
        invoices = self.invoices()
        if self.isReadOnly() or not invoices:
            self._close()
            return
        opening = not self.panel_shown()
        if opening:
            self._begin(invoices)
        typed = "" if everything else text.strip()
        if typed:
            self.ticked = []  # a number typed chooses by itself
            invoices = [i for i in invoices if fold(typed) in fold(i.invoice)]
            if not invoices:
                self._close()
                return
        self._rows = by_match(invoices, self._named, self._amount)
        if typed:
            current = 0
        elif opening:
            current = self._first_to_look_at()
        else:
            current = self._panel.current() if self._panel is not None else -1
        self._show(current)

    def _begin(self, invoices: Sequence[OpenInvoice]) -> None:
        """The table opens: the payment as it is now; ticked — what was taken, else what
        the purpose names."""
        amount, memo = self.payment()
        self._amount = amount or None
        self._named = named_in(memo, invoices)
        text = self.text().strip()
        if not text:
            self.applied = []
        elif text in {i.invoice for i in invoices}:
            self.applied = [text]
        self.ticked = list(self.applied) or ([] if text else list(self._named))

    def _first_to_look_at(self) -> int:
        """The first ticked row; with none — the only one a sum of which the payment
        equals (Enter takes it); else no row: Enter goes on without an e-qaimə."""
        numbers = [i.invoice for i in self._rows]
        if self.ticked:
            return next((n for n, number in enumerate(numbers) if number in self.ticked), -1)
        if self.text().strip():
            return -1  # a number not of the table: Enter keeps it
        agree = [n for n, i in enumerate(self._rows) if matched_part(self._amount, [i])]
        return agree[0] if len(agree) == 1 else -1

    def _show(self, current: int) -> None:
        window = self.window()
        if self._panel is None or self._panel.parentWidget() is not window:
            if self._panel is not None:
                self._panel.deleteLater()
            self._panel = InvoicePanel(window)
            self._panel.toggled.connect(self.toggle)
            self._panel.done.connect(self._done_clicked)
        self._panel.fill([self._row(i) for i in self._rows], current)
        self._panel.summary.setText(summary(self._ticked_invoices(), self._amount))
        self._place(self._panel, window)
        self._panel.show()
        self._panel.raise_()

    def _row(self, i: OpenInvoice) -> tuple[list[str], bool, set[int]]:
        named = i.invoice in self._named
        marks = [tr("в назначении")] if named else []
        if i.source in SOURCES:
            marks.append(tr(SOURCES[i.source]))
        if i.invoice in self.later:
            marks.append(tr("позже оплаты"))
        texts = ["", "", "", "", "", ""]
        texts[NUMBER], texts[DAY], texts[MARKS] = i.invoice, ru_date(i.doc_date), " · ".join(marks)
        for which, column in COLUMN.items():
            value = part(i, which)
            texts[column] = format_minor(value) if value or which == TOTAL else ""
        green = {NUMBER} if named else set()
        agrees = matched_part(self._amount, [i])
        if agrees is not None:
            green.add(COLUMN[agrees])
        return texts, i.invoice in self.ticked, green

    def _place(self, panel: InvoicePanel, window: QWidget) -> None:
        """Under the field; with no room there (the entry line at the bottom) — over it."""
        below = self.mapTo(window, QPoint(0, self.height() + 4))
        x = max(8, min(below.x(), window.width() - panel.width() - 8))
        y = below.y()
        if y + panel.height() > window.height() - 8:
            y = max(8, self.mapTo(window, QPoint(0, 0)).y() - panel.height() - 4)
        panel.move(x, y)

    def _close(self) -> None:
        if self._panel is not None:
            self._panel.hide()

    def _ticked_invoices(self) -> list[OpenInvoice]:
        """Oldest first, as a payment is spread — not as the table sorts them."""
        return [i for i in self.invoices() if i.invoice in self.ticked]

    def toggle(self, row: int) -> None:
        if not 0 <= row < len(self._rows):
            return
        number = self._rows[row].invoice
        if number in self.ticked:
            self.ticked.remove(number)
        else:
            self.ticked.append(number)
        self._show(row)

    # ---- what the table shows, for tests and screenshots ---------------------------------

    def shown_rows(self) -> list[list[str]]:
        return [self._row(i)[0] for i in self._rows] if self.panel_shown() else []

    def green_cells(self) -> dict[str, set[int]]:
        return {i.invoice: self._row(i)[2] for i in self._rows if self._row(i)[2]}

    def summary_text(self) -> str:
        return summary(self._ticked_invoices(), self._amount)

    # ---- taking --------------------------------------------------------------------------

    def accept(self) -> bool:
        """Take the ticked e-qaimə, or the row the cursor is on; False — nothing to take."""
        row = self._panel.current() if self._panel is not None else -1
        numbers = self.ticked or ([self._rows[row].invoice] if 0 <= row < len(self._rows) else [])
        chosen = [i for i in self.invoices() if i.invoice in numbers]
        if not chosen:
            return False
        self._close()
        self.applied = [i.invoice for i in chosen]
        self.ticked = list(self.applied)
        if len(chosen) == 1:
            self._choose(self.findData(chosen[0]))
        else:
            self._index = -1
            self.setText(tr("{n} e-qaimə", n=len(chosen)))
            self.picked.emit(chosen)
        return True

    def _taken_already(self) -> bool:
        """The ticks are what the field holds: there is nothing to take."""
        return bool(self.applied) and self.ticked == self.applied

    def _done_clicked(self) -> None:
        if self.accept():
            self.focusNextChild()
        else:
            self._close()

    def _typed(self) -> None:
        """The field is left: what is ticked is taken; else what is typed stays."""
        if self.panel_shown() and self.ticked and self.ticked != self.applied:
            self.accept()
            return
        self._close()
        super()._typed()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        panel = self._panel
        if panel is None or not panel.isVisible():
            if key in OPEN:
                self._open(self.text(), everything=True)
                return
            super().keyPressEvent(event)
            return
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            step = 1 if key == Qt.Key.Key_Down else -1
            at = panel.current()
            panel.set_current((at + step) % len(self._rows) if at >= 0 else 0)
        elif key == Qt.Key.Key_Space:
            self.toggle(panel.current())
        elif key == Qt.Key.Key_Escape:
            self.ticked = list(self.applied)
            self._close()
        elif key in ENTER and not event.modifiers() and self._taken_already():
            self._close()  # passed by: nothing is chosen anew
            super().keyPressEvent(event)
        elif key in ENTER and not event.modifiers() and self.accept():
            self.focusNextChild()
        else:
            if key in ENTER:
                self._close()  # nothing ticked, no row: on, with what is typed
            super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        self._close()
        super().hideEvent(event)
