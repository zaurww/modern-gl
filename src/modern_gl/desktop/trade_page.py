"""«Покупки / Alış» and «Продажи / Satış»: two sections apart from the warehouse (D46).
A purchase is a receipt (goods, services, fixed assets), a sale a sale document; lines with
an item still move stock."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLineEdit, QMessageBox

from modern_gl.application.inventory import Inventory
from modern_gl.application.journal.preview import PreviewPosting, owned_postings
from modern_gl.application.trade_batch import (
    BulkPosting,
    BulkReturn,
    open_lines,
    post_drafts,
    return_to_drafts,
)
from modern_gl.desktop.batch_post_dialog import BatchPostDialog
from modern_gl.desktop.eqaime_import_page import EqaimeImportDialog
from modern_gl.desktop.eqaime_reconciliation_page import EqaimeReconciliationDialog
from modern_gl.desktop.reports_page import Column, ReportPage, ReportParams
from modern_gl.desktop.session import Session
from modern_gl.desktop.shortcuts import bind
from modern_gl.desktop.status_filter import StatusFilter
from modern_gl.desktop.table_sort import sortable
from modern_gl.desktop.ticks import bind_space
from modern_gl.desktop.widgets import (
    EmptyState,
    MenuItem,
    button,
    hide_when_viewing,
    status_icon,
)
from modern_gl.domain.dates import ru_date
from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import N_, tr, word_filter
from modern_gl.infrastructure.db import Connection
from modern_gl.reporting.trade import (
    PURCHASE,
    RETURNS_OF,
    SALE,
    TradeDocument,
    trade_documents,
)


def _date_key(r: TradeDocument) -> tuple[str, int]:
    """By the day, then the number: a day's documents in their order."""
    return r.doc_date, r.number


@dataclass(frozen=True)
class TradeKind:
    doc_type: str
    key: tuple
    title: str
    new: str
    counterparty: str
    empty: str
    empty_hint: str
    footer: str


KINDS = {
    PURCHASE: TradeKind(
        PURCHASE,
        ("purchases",),
        N_("Покупки"),
        N_("+ Покупка"),
        N_("Поставщик"),
        N_("Покупок пока нет"),
        N_("Товары, услуги и ОС от поставщика."),
        N_("Проведено покупок: {total}"),
    ),
    SALE: TradeKind(
        SALE,
        ("sales",),
        N_("Продажи"),
        N_("+ Продажа"),
        N_("Покупатель"),
        N_("Продаж пока нет"),
        N_("Товары и услуги покупателю."),
        N_("Проведено продаж: {total}"),
    ),
}


class TradePage(ReportPage):
    has_book = False  # documents of the module, not of a book
    _read: list[TradeDocument] | None = None  # the period's documents, before the filters
    open_inventory_document = Signal(int)
    new_inventory_document = Signal(str)
    imported = Signal()  # drafts created from the portal or posted: the other section too
    own_period = True  # a list to work in, not a report: the year, whatever was chosen

    def __init__(self, session: Session, doc_type: str) -> None:
        self.kind = KINDS[doc_type]
        self.key = self.kind.key
        # the year by default: drafts of an earlier month are not out of sight
        year = session.working_date.year
        super().__init__(
            session, tr(self.kind.title), ReportParams(date(year, 1, 1), date(year, 12, 31))
        )
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText(tr("№, контрагент, VÖEN или e-qaimə"))
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip(
            tr("Несколько слов — строки со всеми сразу; «-AA» — без строк с «AA». Esc очищает")
        )
        self.search.textChanged.connect(lambda _text: self._filter())
        self.header.add_action(self.search)
        self.status_filter = StatusFilter()
        self.status_filter.changed.connect(self._filter)
        self.header.add_action(self.status_filter)
        # drafts of one supplier are booked alike: filter them, post them at once (D73)
        self.post_button = button("", "flat")
        self.post_button.setToolTip(
            tr(
                "Все черновики списка, а с галочками — только отмеченные. Строкам без счёта — "
                "выбранный счёт или как в прошлой покупке у этого поставщика"
            )
        )
        self.post_button.clicked.connect(self.post_drafts)
        self.header.add_action(self.post_button)
        # the other way, for a batch posted by mistake: the marked posted ones
        self.unpost_button = button("", "flat")
        self.unpost_button.setToolTip(
            tr("Отмеченные галочкой проведённые документы снова станут черновиками")
        )
        self.unpost_button.clicked.connect(lambda: self.return_to_drafts(several=True))
        self.header.add_action(self.unpost_button)
        self.new_button = self.header.primary(
            tr(self.kind.new), lambda: self.new_inventory_document.emit(doc_type)
        )
        hide_when_viewing(session.read_only, self.new_button)
        self.stack.removeWidget(self.empty)
        self.empty = EmptyState("○", tr(self.kind.empty), tr(self.kind.empty_hint))
        self.stack.addWidget(self.empty)
        self.table.as_list()  # a list of documents, not a report (D133, D249)
        sortable(self.table)  # a caption click: by supplier, amount, status…
        if not session.read_only:
            # documents are marked by a tick, not by the selection: a click on a row is
            # only the cursor (several rows selected — Ctrl+C copies them)
            self.model.tick_key = lambda r: r.id
            self.model.ticks_changed.connect(self._show_post_button)
            bind_space(self.table, self.tick_selected)
        bind(self.table, "delete", self.delete_selected)  # not while typing a search
        self.refresh()

    def more_items(self) -> list[MenuItem]:
        """The portal (ASAN İmza): e-qaimə of a period as drafts; the month against the
        book — in the report's own «⋯», not in a second one."""
        returns = RETURNS_OF[self.kind.doc_type]
        portal: list[MenuItem] = [
            (
                tr("+ Возврат поставщику")
                if self.kind.doc_type == PURCHASE
                else tr("+ Возврат от покупателя"),
                lambda: self.new_inventory_document.emit(returns),
            ),
            None,
            (tr("E-qaimə с портала…"), self.import_eqaime),
            (tr("Сверка с порталом…"), self.reconcile),
            None,
            (tr("Вернуть отмеченные в черновики"), self.return_to_drafts),
            (tr("Удалить отмеченные…  Del"), self.delete_selected),
            None,
        ]
        return ([] if self.s.read_only else portal) + super().more_items()

    def title(self) -> str:
        return tr(self.kind.title)

    def job(self) -> Callable[[Connection], list[TradeDocument]]:
        period = (self.params.date_from.isoformat(), self.params.date_to.isoformat())
        cid, doc_type = self.s.company_id, self.kind.doc_type
        return lambda conn: trade_documents(conn, cid, doc_type, period=period)

    def fetch(self, conn: Connection) -> list[TradeDocument]:
        return self.job()(conn)

    def _filter(self) -> None:
        """The search or the status changed: what was read is filtered, not read again
        (a key typed must not wait for the file)."""
        if self._read is None:
            self.refresh()
            return
        self.present(self._read)
        filtering = self.search.text().strip() or self.status_filter.wanted
        self.stack.setCurrentWidget(self.table if self.model.rows or filtering else self.empty)
        self.table.layout_columns()

    def present(self, data: list[TradeDocument]) -> None:
        self._read = data
        rows = [r for r in data if self.status_filter.keeps(r.status)]
        if self.search.text().strip():  # «qaralama» / «черновик» — the drafts only
            keep = word_filter(self.search.text())
            rows = [
                r
                for r in rows
                if keep(
                    f"№{r.number} {r.counterparties} {r.tax_ids} {self._invoice(r)} "
                    f"{self._status(r)}"
                )
            ]
            # «32»: the document №32 first, then where 32 is a part of a VÖEN or an e-qaimə
            number = self.search.text().strip().removeprefix("№").strip()
            rows.sort(key=lambda r: str(r.number) != number)
        self.model.ticked &= {r.id for r in rows}  # a tick out of sight would act unseen
        at = self.table.currentIndex()  # read again, the cursor stays on its document
        was = self.model.rows[at.row()].id if at.isValid() else None
        self.model.set(
            [
                Column(tr("Дата"), lambda r: ru_date(r.doc_date), width=100, sort=_date_key),
                Column(tr("№"), lambda r: r.number, width=60),
                Column(tr(self.kind.counterparty), self._counterparty),
                Column(
                    tr("E-qaimə"),
                    self._invoice,
                    width=150,
                    # goods came before their e-qaimə (D119): what is left to do, louder
                    tone=lambda r: "amber" if r.awaits_invoice else None,
                ),
                Column(tr("Сумма"), lambda r: r.amount, money=True, width=120),
                Column(tr("ƏDV"), lambda r: r.vat, money=True, width=100),
                Column(tr("Итого"), lambda r: r.total, money=True, width=120),
                Column(
                    tr("Статус"),
                    self._status,
                    width=120,
                    icon=lambda r: status_icon(r.status == "posted"),
                    # what is left to check reads as usual; posted ones go quiet
                    tone=lambda r: "secondary" if r.status == "posted" else None,
                ),
            ],
            rows,
        )
        row = next((i for i, r in enumerate(self.model.rows) if r.id == was), None)
        if row is not None:  # the rows as sorted
            self.table.setCurrentIndex(self.model.index(row, at.column()))
        self.header.subtitle.setText(tr("Документов: {n}", n=len(rows)))
        total = sum(r.total for r in rows if r.status == "posted")
        self.footer.setText(tr(self.kind.footer, total=format_minor(total)))
        self._show_post_button()

    def _shown(self) -> None:
        super()._shown()
        if self.search.text().strip() or self.status_filter.wanted:
            self.stack.setCurrentWidget(self.table)  # nothing found: not «none yet»

    def ticked(self) -> list[TradeDocument]:
        return self.model.ticked_rows()

    def tick_selected(self) -> None:
        """Space: the selected rows ticked, or cleared when they all are."""
        chosen = self.selected_rows()
        ticked = {r.id for r in self.ticked()}
        self.model.tick(chosen, not all(r.id in ticked for r in chosen))

    def selected_rows(self) -> list[TradeDocument]:
        rows = self.model.rows
        selected = {i.row() for i in self.table.selectionModel().selectedRows()}
        return [rows[i] for i in sorted(selected) if i < len(rows)]

    def drafts_to_post(self) -> list[TradeDocument]:
        """The drafts among the ticked rows, else all the drafts of the list (as the
        search left it)."""
        rows = self.ticked() or self.model.rows
        return [r for r in rows if r.status != "posted" and not r.is_return]

    def posted_to_return(self) -> list[TradeDocument]:
        """The posted documents among the ticked rows."""
        return [r for r in self.ticked() if r.status == "posted"]

    def _show_post_button(self) -> None:
        n = len(self.drafts_to_post())
        text = tr("Провести отмеченные: {n}", n=n) if self.ticked() else ""
        self.post_button.setText(text or tr("Провести черновики: {n}", n=n))
        self.post_button.setVisible(n > 0 and not self.s.read_only)
        back = len(self.posted_to_return())
        self.unpost_button.setText(tr("Вернуть в черновики: {n}", n=back))
        self.unpost_button.setVisible(back > 0 and not self.s.read_only)

    def keyPressEvent(self, event) -> None:
        """Esc takes the search away — the whole list again; without one it goes on."""
        if event.key() == Qt.Key.Key_Escape and self.search.text():
            self.search.clear()
            self.table.setFocus()
            return
        super().keyPressEvent(event)

    def post_drafts(self) -> None:
        drafts = self.drafts_to_post()
        if not drafts:
            return
        names = ", ".join(sorted({r.counterparties for r in drafts if r.counterparties}))
        inventory = Inventory(self.s.conn, actor=self.s.ledger.actor)
        ids = [r.id for r in drafts]
        # where the lines without an account go: chosen once for all of them (D87)
        lines = open_lines(inventory, self.s.company_id, ids)
        kinds = inventory.sale_kinds(self.s.company_id)
        dialog = BatchPostDialog(self.s, len(drafts), names, lines, kinds, self)
        if not dialog.exec():
            return
        result = post_drafts(inventory, self.s.company_id, ids, dialog.booking)
        self.model.ticked.clear()  # done with them
        self.refresh()
        self.imported.emit()
        self._report(result, chosen=dialog.booking is not None)

    def return_to_drafts(self, several: bool = False) -> None:
        """The ticked posted documents are drafts again («⋯»: without ticks, the one
        under the cursor); «Undo» posts them back."""
        if self.s.read_only:
            return
        rows = self.posted_to_return() if several else self.marked()
        ids = [r.id for r in rows if r.status == "posted"]
        if not ids:
            self.s.notify(tr("Отметьте проведённые документы галочкой"))
            return
        self.model.ticked.clear()
        self._returned(return_to_drafts(self._inventory(), self.s.company_id, ids))

    def _returned(self, result: BulkReturn) -> None:
        self._reread()
        text = tr("Возвращено в черновики: {n}", n=len(result.returned))
        if result.returned:
            self.s.notify_undoable(text, lambda: self._post_again(result.returned))
        else:
            self.s.notify(text)
        if result.failed:
            reasons = "\n".join(f"№{number}: {why}" for number, why in result.failed)
            QMessageBox.warning(
                self,
                tr("Вернуть в черновики"),
                tr(
                    "Остались проведёнными: {n}\n\n{reasons}",
                    n=len(result.failed),
                    reasons=reasons,
                ),
            )

    def _post_again(self, ids: list[int]) -> None:
        """«Undo» of the return: the same documents posted as they were."""
        result = post_drafts(self._inventory(), self.s.company_id, ids)
        self._reread()
        self._report(result)

    def _unpost_posted(self, ids: list[int]) -> None:
        """«Undo» of the batch: what it posted is drafts again."""
        self._returned(return_to_drafts(self._inventory(), self.s.company_id, ids))

    def _inventory(self) -> Inventory:
        return Inventory(self.s.conn, actor=self.s.ledger.actor)

    def _reread(self) -> None:
        self.refresh()
        self.imported.emit()

    def marked(self) -> list[TradeDocument]:
        """The ticked rows; without ticks, the one under the cursor."""
        row = self.current_row()
        return self.ticked() or ([row] if isinstance(row, TradeDocument) else [])

    def delete_selected(self) -> None:
        """The marked documents deleted at once — drafts from the portal not needed, say:
        all of them or none (one in the closed period or with its goods sold keeps them
        all). A posted one leaves its full copy in the audit trail."""
        if self.s.read_only:
            return
        marked = self.marked()
        if not marked:
            self.s.notify(tr("Отметьте документы галочкой"))
            return
        question = tr("Удалить отмеченные документы: {n}?", n=len(marked))
        posted = sum(r.status == "posted" for r in marked)
        if posted:
            question += "\n\n" + tr(
                "Проведённых среди них: {n} — их проводки и движение товаров уйдут.", n=posted
            )
        if QMessageBox.question(self, tr("Удалить"), question) != QMessageBox.StandardButton.Yes:
            return
        inventory = Inventory(self.s.conn, actor=self.s.ledger.actor)
        try:
            inventory.delete_documents(self.s.company_id, [r.id for r in marked])
        except LedgerError as e:
            QMessageBox.warning(self, tr("Удалить"), tr("Ничего не удалено: {e}", e=str(e)))
            return
        self.model.ticked.clear()
        self.refresh()
        self.imported.emit()
        self.s.notify(tr("Удалено документов: {n}", n=len(marked)))

    def _report(self, result: BulkPosting, chosen: bool = False) -> None:
        text = tr("Проведено: {n}", n=len(result.posted))
        if result.filled and chosen:
            text += " · " + tr("выбранный счёт — строк: {n}", n=result.filled)
        elif result.filled:
            text += " · " + tr("счёт как в прошлый раз — строк: {n}", n=result.filled)
        if result.posted:  # a batch posted by mistake: one click takes it back
            self.s.notify_undoable(text, lambda: self._unpost_posted(result.posted))
        else:
            self.s.notify(text)
        if result.failed:
            reasons = "\n".join(f"№{number}: {why}" for number, why in result.failed)
            QMessageBox.warning(
                self,
                tr("Провести"),
                tr("Остались черновиками: {n}\n\n{reasons}", n=len(result.failed), reasons=reasons),
            )

    @staticmethod
    def _counterparty(r: TradeDocument) -> str:
        """A return says so before whose it is: «Возврат · Alfa»."""
        return f"{tr('Возврат')} · {r.counterparties}" if r.is_return else r.counterparties

    @staticmethod
    def _invoice(r: TradeDocument) -> str:
        return tr("ждёт e-qaimə") if r.awaits_invoice else r.invoice or r.basis_note

    @staticmethod
    def _status(r: TradeDocument) -> str:
        return tr("Проведён") if r.status == "posted" else tr("Черновик")

    def import_eqaime(self) -> None:
        dialog = EqaimeImportDialog(self.s, self, direction=self.kind.doc_type)
        if dialog.exec() and (dialog.created or dialog.attached):
            self.refresh()
            self.imported.emit()
            self.s.notify(dialog.outcome())

    def reconcile(self) -> None:
        dialog = EqaimeReconciliationDialog(self.s, self, direction=self.kind.doc_type)
        dialog.exec()
        self.refresh()  # drafts may have been made from it
        self.imported.emit()
        if dialog.chosen_document is not None:
            self.open_document.emit(dialog.chosen_document)

    def row_postings(self) -> list[PreviewPosting] | None:
        row = self.current_row()
        if not isinstance(row, TradeDocument):
            return None
        return owned_postings(self.s.conn, self.s.company_id, "inventory", [row.id])

    def drill(self, row: TradeDocument | None) -> None:
        if row is not None:
            self.open_inventory_document.emit(row.id)
