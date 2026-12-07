"""Ctrl+Tab: the pages shown lately, the last one first — as Alt+Tab among windows."""

from __future__ import annotations

from datetime import date

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent, QShortcut
from PySide6.QtWidgets import QApplication

from modern_gl.application.workspace import Workspace
from modern_gl.desktop import theme
from modern_gl.desktop.main_window import MainWindow
from modern_gl.desktop.page import EmptyPage
from modern_gl.desktop.page_switcher import PageSwitcher
from modern_gl.i18n import set_language
from tests.helpers.qt import running_app

NONE = Qt.KeyboardModifier.NoModifier
CTRL = Qt.KeyboardModifier.ControlModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier


@pytest.fixture
def window(qtbot, tmp_path, make_demo):
    set_language("ru")
    make_demo(tmp_path / "ДЕМО ООО.gl")
    theme.apply(running_app())
    win = MainWindow(Workspace(tmp_path))
    qtbot.addWidget(win)
    win.start()
    assert win.session is not None
    win.session.working_date = date(2026, 2, 28)
    win.show()
    yield win
    win.shutdown()


def switcher(window, step: int = 1) -> PageSwitcher:
    s = window.switch_page(step)
    assert s is not None
    return s


def press(s: PageSwitcher, key: Qt.Key, modifiers=CTRL) -> None:
    QApplication.sendEvent(s, QKeyEvent(QEvent.Type.KeyPress, key, modifiers))


def release_ctrl(s: PageSwitcher) -> None:
    QApplication.sendEvent(s, QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Control, NONE))


def test_one_page_has_nowhere_to_go(window):
    assert list(window.pages) == [("home",)]
    assert window.switch_page() is None


def test_ctrl_tab_is_the_page_before_this_one_and_again_is_back(window):
    """Places are pages too: «Сегодня» → «Журнал» → a document, and between the last two."""
    window.show_place(("journal",))
    doc = window.pages[("journal",)].model.docs[0]
    window.open_document(doc.id)
    s = switcher(window)
    assert s.titles() == [window.pages[("doc", doc.id)].title(), "Журнал", "Сегодня"]
    assert s.current_key() == ("journal",)  # the page before this one, chosen at once
    release_ctrl(s)
    assert window.page_stack.current_key() == ("journal",)
    assert window.sidebar.nav.currentItem().text() == "Журнал"
    s = switcher(window)
    assert s.current_key() == ("doc", doc.id)
    release_ctrl(s)
    assert window.page_stack.current_key() == ("doc", doc.id)


def test_tab_goes_on_while_ctrl_is_held_and_shift_goes_back(window):
    window.show_place(("journal",))
    window.show_place(("bank",))
    window.show_place(("chart",))  # shown: chart, bank, journal, home
    s = switcher(window)
    assert s.current_key() == ("bank",)
    press(s, Qt.Key.Key_Tab)
    assert s.current_key() == ("journal",)
    press(s, Qt.Key.Key_Tab)
    press(s, Qt.Key.Key_Tab)  # round: past «Сегодня» to the page shown
    assert s.current_key() == ("chart",)
    press(s, Qt.Key.Key_Backtab, CTRL | SHIFT)
    assert s.current_key() == ("home",)
    press(s, Qt.Key.Key_Up, NONE)
    assert s.current_key() == ("journal",)
    assert window.page_stack.current_key() == ("chart",)  # nothing shown until Ctrl is let go
    release_ctrl(s)
    assert window.page_stack.current_key() == ("journal",)
    assert [k for k, _, _ in window.page_stack.history()] == [
        ("journal",),
        ("chart",),
        ("bank",),
        ("home",),
    ]


def test_ctrl_shift_tab_starts_from_the_oldest(window):
    window.show_place(("journal",))
    window.show_place(("bank",))
    s = switcher(window, -1)
    assert s.current_key() == ("home",)
    press(s, Qt.Key.Key_Return, NONE)  # Enter shows it as well
    assert window.page_stack.current_key() == ("home",)


def test_esc_stays_on_the_page_shown(window):
    window.show_place(("journal",))
    s = switcher(window)
    press(s, Qt.Key.Key_Escape, NONE)
    assert window.page_stack.current_key() == ("journal",)
    assert not s.isVisible()


def test_a_closed_page_is_not_offered(window):
    window.show_place(("journal",))
    docs = window.pages[("journal",)].model.docs
    window.open_document(docs[0].id)
    first = window.page_stack.current_key()
    window.show_place(("journal",))
    window.open_document(docs[1].id)
    second = window.page_stack.current_key()
    window.close_page(first, ask=False)
    assert first not in [k for k, _, _ in window.page_stack.history()]
    window.close_page(second, ask=False)
    assert [k for k, _, _ in window.page_stack.history()] == [("journal",), ("home",)]


def test_a_new_document_keeps_its_place_when_it_gets_a_number(window):
    """The page of a new document is kept under another key once saved (`rekey`)."""
    page = EmptyPage(("new", 1), "Новый документ", "")
    window.page_stack.add(page.key, page, open_item=True)
    window.page_stack.activate(page.key)
    window.show_place(("journal",))
    page.key = ("doc", 999_999)
    window.page_stack.rekey(page)
    assert [k for k, _, _ in window.page_stack.history()] == [
        ("journal",),
        ("doc", 999_999),
        ("home",),
    ]
    window.close_page(("doc", 999_999), ask=False)


def test_the_keys_are_bound_to_the_window(window):
    bound = {s.key().toString() for s in window.findChildren(QShortcut)}
    assert {"Ctrl+Tab", "Ctrl+Shift+Tab"} <= bound


def test_ctrl_k_offers_it_with_its_keys(window):
    window.show_place(("journal",))
    palette = window.command_palette()
    entry = next(e for e in palette.entries_shown() if e.title == "Открытые страницы")
    assert entry.hint == "Ctrl+Tab"
    palette.close()
    entry.run()  # no Ctrl held: Enter or a click shows the page
    s = next(w for w in window.findChildren(PageSwitcher) if w.isVisible())
    press(s, Qt.Key.Key_Return, NONE)
    assert window.page_stack.current_key() == ("home",)


def test_another_company_starts_anew(window):
    window.show_place(("journal",))
    window.reread()
    assert [k for k, _, _ in window.page_stack.history()] == [("home",)]
