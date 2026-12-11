"""The portal window (D45): built without the real browser — a fake engine stands in."""

from __future__ import annotations

import sys
import types

import pytest
from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QWidget

from modern_gl.portal_window import dialog as portal_login
from tests.helpers.eqaime import fake_token


class FakeView(QWidget):
    """What PortalLoginDialog asks of QWebEngineView."""

    urlChanged = Signal(QUrl)  # noqa: N815 — the Qt name

    def __init__(self, parent=None):
        super().__init__(parent)
        self.loaded = None
        self.reloads = 0

    def setPage(self, page):  # noqa: N802 — the Qt name
        self._page = page

    def page(self):
        return self._page

    def load(self, url):
        self.loaded = url

    def reload(self):
        self.reloads += 1


@pytest.fixture
def window(qtbot, monkeypatch, tmp_path):
    """The sign-in window for the firm 1234567890; nobody has signed in before."""
    fake = types.ModuleType("PySide6.QtWebEngineWidgets")
    fake.QWebEngineView = FakeView  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "PySide6.QtWebEngineWidgets", fake)
    monkeypatch.setattr(portal_login, "_page_class", lambda: lambda _profile, _parent: object())
    monkeypatch.setattr(portal_login, "_profile", lambda: None)
    monkeypatch.setattr(portal_login, "_folder", lambda: tmp_path / "new")

    def build():
        dialog = portal_login.PortalLoginDialog(None, "1234567890")
        qtbot.addWidget(dialog)
        dialog.timer.stop()
        dialog.show()
        return dialog

    return build


def go(dialog, path):
    dialog.view.urlChanged.emit(QUrl(portal_login.BASE_URL + path))


def test_only_the_sign_in_is_seen_until_a_firm_must_be_chosen(window):
    """2026-12-11, the user: «not the whole portal, only the login and the password». In a
    small window; signed in — the portal stays hidden; no firm in the token — it is shown."""
    dialog = window()
    assert dialog.width() == portal_login.SMALL[0]
    for page in ("", "/asan", "/asan/otp", "/asan/certificates"):  # the last — the firm
        go(dialog, f"/eportal/login{page}")
        assert dialog.view.isVisible()
    dialog.view.urlChanged.emit(QUrl("https://eimzaeportal.e-taxes.gov.az/x"))  # SİMA Token
    assert dialog.view.isVisible()
    go(dialog, "/eportal/home")
    assert not dialog.view.isVisible()
    assert dialog.width() == portal_login.SMALL[0]
    dialog.show_portal()  # what the timer does: still no token
    assert dialog.view.isVisible()
    assert dialog.width() > portal_login.SMALL[0]


def test_the_way_to_sign_in_is_remembered_once_it_worked(window):
    dialog = window()
    go(dialog, "/eportal/login/asan/certificates")
    assert portal_login.last_method() == ""  # not signed in yet: the list
    go(dialog, "/eportal/home")
    dialog._found(fake_token("1234567890"))
    assert dialog.token
    assert window().view.loaded.toString() == f"{portal_login.LOGIN_URL}/asan"


def test_the_portal_window_builds_its_browser_first(window):
    """0.1.2 at the colleague's: «Обновить страницу» was connected to the browser before
    it existed — AttributeError 'view' and no portal at all."""
    dialog = window()
    assert isinstance(dialog.view, FakeView)
    assert dialog.view.loaded is not None
    assert dialog.view.loaded.toString() == portal_login.LOGIN_URL
    assert "1234567890" in dialog.state.text() or dialog.state.text()


def test_the_lone_portal_window_lets_keepass_over_it(qtbot):
    """2026-12-10: the window for the browser stayed «always on top» — KeePass, from which
    the password is typed, could not be put over it. On top only to come forward."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog

    dialog = QDialog()
    qtbot.addWidget(dialog)
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    dialog.show()
    qtbot.waitExposed(dialog)

    portal_login.let_others_over(dialog)

    handle = dialog.windowHandle()
    assert not handle.flags() & Qt.WindowType.WindowStaysOnTopHint
    assert dialog.isVisible()
