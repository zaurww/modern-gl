"""The stock page's frame: the header, the operations and the layout; its parts fill it.

Everything the warehouse does starts here (D88): a client may keep only the warehouse,
so purchases and sales are typed from this page too, and the postings make themselves."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from modern_gl.application.inventory import Inventory
from modern_gl.desktop.inventory_page.unused_items import delete_unused_items
from modern_gl.desktop.page import PageWidget
from modern_gl.desktop.preferences import prefs
from modern_gl.desktop.session import Session
from modern_gl.desktop.status_filter import StatusFilter
from modern_gl.desktop.theme import fonts
from modern_gl.desktop.widgets import (
    PageHeader,
    button,
    hide_when_viewing,
    menu_button,
    trailing_icon,
)
from modern_gl.i18n import N_, tr
from modern_gl.reporting.inventory import StockBalance

# what each operation does, in one phrase for a beginner
OPERATIONS = (
    (
        N_("+ Покупка"),
        "receipt",
        N_(
            "Товар пришёл от поставщика — по e-qaimə или таможенной декларации; "
            "проводки создаются сами"
        ),
    ),
    (
        N_("+ Продажа"),
        "sale",
        N_("Товар продан покупателю: выручка, ƏDV и себестоимость проводятся сами"),
    ),
    (
        N_("Оприходование"),
        "incoming",
        N_("Товар пришёл не от поставщика: излишки, вклад учредителя, своё производство, подарок"),
    ),
    (
        N_("Списание"),
        "issue",
        N_("Товар израсходован или испорчен: его стоимость уходит в расходы"),
    ),
    (N_("Перемещение"), "transfer", N_("Товар переехал на другой склад; стоимость не меняется")),
    (
        N_("Инвентаризация"),
        "count",
        N_(
            "Пересчитали склад: учёт подставлен, впишите факт — излишки и недостача проведутся сами"
        ),
    ),
    (
        N_("Доп. расходы"),
        "landed_cost",
        N_("Доставка, таможня, сертификация — увеличивают стоимость полученного товара"),
    ),
    (N_("Начальные остатки"), "opening", N_("Что было на складе в день начала учёта в программе")),
)


class InventoryForm(PageWidget):
    key = ("inventory",)
    open_inventory_document = Signal(int)
    new_inventory_document = Signal(str)
    open_landed_report = Signal()
    open_report = Signal(str)  # a warehouse report of «Все отчёты»
    buy_missing = Signal(object)  # the items under their minimum: a purchase of them

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.setObjectName("page")
        self.s = session
        self.inventory = Inventory(session.conn, actor=session.ledger.actor)
        self.low: list = []  # the items under their minimum stock (`refresh`)
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 30, 40, 24)
        root.setSpacing(14)
        self.header = PageHeader(tr("Склад"), "")
        self.search = QLineEdit()  # D86: the search first in the header
        self.search.setObjectName("search")
        self.search.setPlaceholderText(tr("Товар, склад или группа"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _text: self.refresh())
        self.header.add_action(self.search)
        reports = menu_button(  # the warehouse's own reports, not the sidebar's
            trailing_icon(button(tr("Отчёты"), "flatMenu")),
            lambda: [
                (tr("Ведомость по складу"), lambda: self.open_report.emit("stock_statement")),
                (tr("Валовая прибыль по товарам"), lambda: self.open_report.emit("gross_profit")),
                (tr("Дополнительные расходы"), self.open_landed_report.emit),
            ],
        )
        self.header.add_action(reports)
        add_item = self.header.primary(tr("+ Товар"), self.add_item)
        more = self.header.more(  # what is set up once, rarely
            lambda: [
                *(
                    [(tr("Купить до минимума: {n}", n=len(self.low)), self._buy_missing), None]
                    if self.low
                    else []
                ),
                (self._idle_mark() + tr("Товары без остатка"), self._toggle_idle),
                (tr("Удалить неиспользованные товары…"), self._delete_unused),
                None,
                (tr("+ Единица"), self.add_unit),
                (tr("+ Склад"), self.add_warehouse),
                (tr("+ Вид расходов"), self.add_landed_cost_type),
                (tr("Настройки склада…"), self.settings),
            ]
        )
        hide_when_viewing(session.read_only, add_item, more)
        root.addWidget(self.header)

        self._build_operations(root)
        self._build_stock(root)
        self._build_below(root)
        hint = QLabel(
            tr("Остатки считаются по проведённым документам.")
            if session.stock_only  # the books are not shown (D90)
            else tr(
                "Остатки считаются по проведённым документам; "
                "проводки в бухгалтерии создаются сами."
            )
        )
        hint.setObjectName("tertiary")
        hint.setFont(fonts().small)
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.refresh()

    def _build_operations(self, root: QVBoxLayout) -> None:
        operations = QHBoxLayout()
        operations.setSpacing(6)
        self.operation_buttons: dict[str, QPushButton] = {}
        for title, operation, tip in OPERATIONS:
            control = button(tr(title), "flat", tr(tip))
            control.clicked.connect(lambda _=False, op=operation: self.operation(op))
            operations.addWidget(control)
            hide_when_viewing(self.s.read_only, control)
            self.operation_buttons[operation] = control
        operations.addStretch(1)
        self.landed_report_button = button(  # reading only: shown when viewing too
            tr("Все доп. расходы"), "flat", tr("Поступления с расходами: что и на сколько добавили")
        )
        self.landed_report_button.clicked.connect(lambda _=False: self.open_landed_report.emit())
        operations.addWidget(self.landed_report_button)
        root.addLayout(operations)

    def _build_below(self, root: QVBoxLayout) -> None:
        """Under the stock: the chosen item's movements, or all the warehouse documents."""
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.views = QButtonGroup(self)
        self.movements_button = button(tr("Движения"), "segment")
        self.documents_button = button(tr("Документы"), "segment")
        for view in (self.movements_button, self.documents_button):
            view.setCheckable(True)
            view.clicked.connect(self._show_view)
            self.views.addButton(view)
            bar.addWidget(view)
        self.movements_button.setChecked(True)
        bar.addSpacing(12)
        self.document_kind = QComboBox()  # with «Документы»; filled by `_show_documents`
        self.document_kind.currentIndexChanged.connect(lambda _index: self._show_documents())
        bar.addWidget(self.document_kind)
        self.document_status = StatusFilter()  # with «Документы» too
        self.document_status.changed.connect(self._show_documents)
        bar.addWidget(self.document_status)
        self.below_title = QLabel()  # «Printer kartrici 85A · Mərkəzi anbar»
        self.below_title.setFont(fonts().heading)
        keep_room = self.below_title.sizePolicy()
        keep_room.setRetainSizeWhenHidden(True)  # hidden, it still holds the switch left
        self.below_title.setSizePolicy(keep_room)
        bar.addWidget(self.below_title, 1)
        self.remove = button(tr("Удалить документ"), "danger")
        self.remove.clicked.connect(self.delete_document)
        bar.addWidget(self.remove)
        root.addLayout(bar)
        self.below = QStackedLayout()
        self.movements_page = self._build_movements()
        self.documents_page = self._build_documents()
        self.below.addWidget(self.movements_page)
        self.below.addWidget(self.documents_page)
        root.addLayout(self.below, 1)
        self._show_view()

    def _show_view(self) -> None:
        documents = self.documents_button.isChecked()
        self.below.setCurrentWidget(self.documents_page if documents else self.movements_page)
        self.remove.setVisible(documents and not self.s.read_only)
        self.below_title.setVisible(not documents)
        self.document_kind.setVisible(documents)
        self.document_status.setVisible(documents)

    def title(self) -> str:
        return tr("Склад")

    def activated(self) -> None:
        self.refresh()
        self.focus_table()

    def operation(self, operation: str) -> None:
        self.new_inventory_document.emit(operation)

    def _buy_missing(self) -> None:
        self.buy_missing.emit(list(self.low))

    def idle_shown(self) -> bool:
        """Items with nothing in stock are listed too (muted) — a new item is seen at once;
        «⋯» hides them, remembered (D106)."""
        return prefs().idle_items_shown()

    def _idle_mark(self) -> str:
        return "✓  " if self.idle_shown() else "    "

    def _delete_unused(self) -> None:
        if delete_unused_items(self.s, self):
            self.refresh()

    def _toggle_idle(self) -> None:
        prefs().set_idle_items_shown(not self.idle_shown())
        self.refresh()

    # ---- made by the groups of the page; each group may call the others --------------

    def _build_stock(self, root: QVBoxLayout) -> None:
        raise NotImplementedError

    def _build_movements(self) -> QWidget:
        raise NotImplementedError

    def _build_documents(self) -> QWidget:
        raise NotImplementedError

    def refresh(self) -> None:
        raise NotImplementedError

    def chosen_balance(self) -> StockBalance | None:
        raise NotImplementedError

    def has_stock(self) -> bool:
        raise NotImplementedError

    def _show_movements(self) -> None:
        raise NotImplementedError

    def _show_documents(self) -> None:
        raise NotImplementedError

    def delete_document(self) -> None:
        raise NotImplementedError

    def add_item(self) -> None:
        raise NotImplementedError

    def add_unit(self) -> None:
        raise NotImplementedError

    def add_warehouse(self) -> None:
        raise NotImplementedError

    def add_landed_cost_type(self) -> None:
        raise NotImplementedError

    def settings(self) -> None:
        raise NotImplementedError
