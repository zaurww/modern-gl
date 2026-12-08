"""A company open for viewing only (D80): every page opens, nothing offers to change it."""

from datetime import date

import pytest
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QInputDialog,
    QMenu,
    QMessageBox,
    QPushButton,
)

from modern_gl.application.queries import list_documents
from modern_gl.application.workspace import Workspace
from modern_gl.desktop import theme
from modern_gl.desktop.main_window import PLACE_KEYS, MainWindow
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import writes
from modern_gl.reporting.trade import PURCHASE, SALE, trade_documents
from tests.helpers.qt import running_app

# what changes a company: none of it is shown while viewing
WRITES = [
    "Провести",
    "Сохранить черновик",
    "Удалить",
    "Отменить проведение",
    "+ Новый счёт",
    "+ Новый элемент",
    "+ Новый справочник",
    "+ Новый шаблон",
    "+ Курс",
    "+ Товар",
    "+ Приход денег",
    "+ Расход денег",
    "Импорт из Excel…",
    "E-qaimə с портала…",
    "+",
]

# the keys that change a company (shortcuts.KEYS): pressed while viewing, they open
# nothing that would change it, and write nothing
WRITE_KEYS = {
    "insert",
    "edit",
    "delete",
    "save",
    "post",
    "post_and_new",
    "duplicate_row",
    "split_row",
    "fee",
    "remove_line",
    "paste",
    "paste_rows",
    "copy_document",
    "add_charge",
    "check_row",
}


@pytest.fixture
def company(tmp_path, make_demo):
    ws = Workspace(tmp_path / "data")
    path = ws.new_path("ДЕМО ООО")
    make_demo(path)
    return ws, path


@pytest.fixture
def viewer(qtbot, company):
    ws, path = company
    theme.apply(running_app())
    win = MainWindow(ws)
    qtbot.addWidget(win)
    win.view_company(path)
    win.open_session.working_date = date(2026, 3, 5)
    win.show()
    yield win
    win.shutdown()


def offered_writes(win) -> list[str]:
    page = win.stack.currentWidget()
    words = {tr(w) for w in WRITES}
    return sorted(
        b.text() for b in page.findChildren(QPushButton) if b.isVisible() and b.text() in words
    )


def test_the_company_is_shown_as_viewed(viewer):
    assert viewer.open_session.read_only
    assert viewer.sidebar.viewing.isVisible()
    assert tr("только просмотр") in viewer.windowTitle()


@pytest.mark.parametrize("key", PLACE_KEYS)
def test_every_place_opens_without_offering_changes(viewer, key):
    viewer.show_place(key)
    assert offered_writes(viewer) == []


def test_every_document_opens_without_offering_changes(viewer):
    s = viewer.open_session
    for doc in list_documents(s.conn, s.company_id):
        viewer.open_document(doc.id)
        assert offered_writes(viewer) == [], doc.number
    for kind in (PURCHASE, SALE):
        for row in trade_documents(s.conn, s.company_id, kind):
            viewer.open_inventory_document(row.id)
            assert offered_writes(viewer) == [], row.number


def test_nothing_new_is_started(viewer):
    pages = len(viewer.pages)
    viewer.new_document()
    viewer.new_bank_operation()
    viewer.new_conversion()
    viewer.new_inventory_document("receipt")
    viewer.open_template(None)
    viewer.show_import()
    assert len(viewer.pages) == pages
    assert viewer.toast.message() == tr("Компания открыта только для просмотра")


def test_the_file_is_left_as_it_was(qtbot, company):
    ws, path = company
    before = path.read_bytes()
    win = MainWindow(ws)
    qtbot.addWidget(win)
    win.view_company(path)
    for key in PLACE_KEYS:
        win.show_place(key)
    win.reread()
    win.shutdown()
    assert path.read_bytes() == before
    assert ws.backups(path) == []  # closing a viewed company makes no backup


def test_working_on_a_company_again_after_viewing(qtbot, company):
    ws, path = company
    win = MainWindow(ws)
    qtbot.addWidget(win)
    win.view_company(path)
    win.open_company(path)
    assert not win.open_session.read_only
    assert not win.sidebar.viewing.isVisibleTo(win.sidebar)
    win.shutdown()


class Probe(QObject):
    """Menus and dialogs of a page, caught as they are shown and closed at once: what a
    right click or «⋯» offers, and which dialog an action opened (one to change the
    company, while viewing). PySide does not let `QMenu.exec` be patched: an event filter
    of the application sees them come up instead."""

    def __init__(self, monkeypatch) -> None:
        super().__init__()
        self.menus: list[QMenu] = []
        self.dialogs: list[str] = []

        def asked(*a, **k):
            self.dialogs.append("QInputDialog")
            return ("", False)

        yes = QMessageBox.StandardButton.Yes  # «Удалить?» — yes: deleting must not be offered
        monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: yes))
        for name in ("getText", "getItem", "getInt", "getDouble", "getMultiLineText"):
            monkeypatch.setattr(QInputDialog, name, staticmethod(asked))
        monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
        monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
        running_app().installEventFilter(self)

    def stop(self) -> None:
        running_app().removeEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 — the Qt name
        if event.type() == QEvent.Type.Show:
            if isinstance(watched, QMenu):
                if watched not in self.menus:
                    self.menus.append(watched)
                QTimer.singleShot(0, watched.close)
            elif isinstance(watched, QDialog):
                if not isinstance(watched, QMessageBox):  # a note: told to nobody
                    self.dialogs.append(type(watched).__name__)
                QTimer.singleShot(0, watched.reject)
        return False

    def offered(self, page) -> list[QAction]:
        """Every action of the page's right-click menus (on the first row of each list)
        and of its «⋯», submenus included."""
        self.menus.clear()
        for view in page.findChildren(QAbstractItemView):
            model = view.model()
            if not view.isVisible() or model is None or model.rowCount() == 0:
                continue
            if view.contextMenuPolicy() != Qt.ContextMenuPolicy.CustomContextMenu:
                continue
            index = model.index(0, 0)
            view.setCurrentIndex(index)
            view.customContextMenuRequested.emit(view.visualRect(index).center())
        for b in page.findChildren(QPushButton):
            if b.isVisible() and b.text() == "" and b.toolTip() == tr("Ещё"):
                b.click()
        return [a for m in self.menus for a in _actions(m)]


def _actions(menu: QMenu) -> list[QAction]:
    found = []
    for a in menu.actions():
        sub = a.menu()
        if isinstance(sub, QMenu):
            found += _actions(sub)
        elif not a.isSeparator() and a.isEnabled():
            found.append(a)
    return found


def _first_rows(page) -> None:
    for view in page.findChildren(QAbstractItemView):
        model = view.model()
        if view.isVisible() and model is not None and model.rowCount():
            view.setCurrentIndex(model.index(0, 0))


@pytest.mark.parametrize("key", PLACE_KEYS, ids="-".join)
def test_no_menu_or_key_of_a_place_changes_the_company(viewer, monkeypatch, request, key):
    """A right click, «⋯» and the keys that change things (Ins, F2, Del, Ctrl+S…) of
    every place: while viewing none opens a dialog to change the company or writes."""
    probe = Probe(monkeypatch)
    request.addfinalizer(probe.stop)
    conn = viewer.open_session.conn
    before = writes(conn)
    viewer.show_place(key)
    page = viewer.stack.currentWidget()
    changes: list[tuple[str, list[str]]] = []

    def check(what: str) -> None:
        if probe.dialogs or writes(conn) != before:
            changes.append((what, list(probe.dialogs)))
        probe.dialogs.clear()
        viewer.show_place(key)
        _first_rows(page)

    for action in probe.offered(page):
        text = action.text()
        action.trigger()
        check(text)
    _first_rows(page)
    for shortcut in page.findChildren(QShortcut):
        if shortcut.objectName() in WRITE_KEYS and shortcut.isEnabled():
            shortcut.activated.emit()
            check(shortcut.key().toString())
    assert changes == []


def test_no_key_of_a_document_changes_the_company(viewer, monkeypatch, request):
    """Ctrl+S, Ctrl+Enter, Ins, Del… on every document opened while viewing (a journal
    one, a bank operation, a purchase or a sale): nothing opens to change it, nothing is
    written."""
    probe = Probe(monkeypatch)
    request.addfinalizer(probe.stop)
    s = viewer.open_session
    before = writes(s.conn)
    opened = [
        lambda d=doc.id: viewer.open_document(d) for doc in list_documents(s.conn, s.company_id)
    ]
    for kind in (PURCHASE, SALE):
        opened += [
            lambda d=row.id: viewer.open_inventory_document(d)
            for row in trade_documents(s.conn, s.company_id, kind)
        ]
    changes = []
    for open_it in opened:
        open_it()
        page = viewer.stack.currentWidget()
        _first_rows(page)
        for shortcut in page.findChildren(QShortcut):
            if shortcut.objectName() in WRITE_KEYS and shortcut.isEnabled():
                shortcut.activated.emit()
                if probe.dialogs or writes(s.conn) != before:
                    changes.append((page.title(), shortcut.key().toString(), probe.dialogs[:]))
                probe.dialogs.clear()
                open_it()
    assert changes == []
