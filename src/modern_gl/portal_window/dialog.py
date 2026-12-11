"""Signing in to new.e-taxes.gov.az inside the program: the portal's own page in a built-in
browser (ASAN İmza as always); when the page has its token, the window takes it and closes.

The same thing etaxes-ext does in Chrome (`lib/auth.js`: the token is in the page's
`localStorage['aztax-jwt']`). The browser keeps its profile (cookies) in the program's
data folder, so a second sign-in within the portal session is quick.

Only the sign-in is seen (D289): a small window with the portal's own form — ASAN İmza,
SİMA Token or SİMA İmza, from the second time at once the one of last time («Geri» — the
three). The code from the phone and the choice of the firm are its pages too. The whole
portal is shown only if the firm was not chosen there."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from modern_gl.i18n import N_, tr
from modern_gl.infrastructure.etaxes import (
    BASE_URL,
    PORTAL_TOKEN_KEY,
    company_name,
    company_tin,
    token_alive,
    token_payload,
)

__all__ = ["company_name", "company_tin", "token_alive", "token_payload"]


class PortalLoginDialog(QDialog):
    """The portal page; `token` is set when the user has signed in."""

    def __init__(self, parent: QWidget | None = None, company: str = "") -> None:
        super().__init__(parent)
        self.company = company  # the VÖEN wanted (D113): a token of another firm waits
        # imported here: the web engine is big and only this window needs it
        from PySide6.QtWebEngineWidgets import QWebEngineView

        self.token: str | None = None
        self.setWindowTitle(tr("Вход на портал e-taxes"))
        self.resize(*SMALL)
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 16)
        hint = QLabel(
            tr(
                "Войдите для компании с VÖEN {tin} — окно закроется само.",
                tin=company,
            )
            if company
            else tr("Войдите на портал — окно закроется само.")
        )
        hint.setWordWrap(True)
        hint.setObjectName("secondary")
        hint.setFont(_small())
        # the browser first: the button and the timer below refer to it
        self.view = QWebEngineView(self)
        self.view.setPage(_page_class()(_profile(), self.view))
        top = QHBoxLayout()
        top.addWidget(hint, 1)
        reload = QPushButton(tr("Обновить страницу"))
        reload.setObjectName("flat")
        reload.setCursor(Qt.CursorShape.PointingHandCursor)
        reload.clicked.connect(self.view.reload)
        top.addWidget(reload)
        root.addLayout(top)
        self.state = QLabel(waiting_for(None, company))  # what the window waits for now
        self.state.setFont(_small())
        self.state.setWordWrap(True)
        root.addWidget(self.state)
        root.addWidget(self.view, 1)
        self.method = last_method()
        self.signing = True  # the portal's sign-in page is open, not the portal behind it
        self.view.urlChanged.connect(self._went)
        self.view.load(QUrl(f"{LOGIN_URL}/{self.method}".rstrip("/")))
        root.addStretch()  # keeps the words at the top while the page is hidden
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._look_for_token)
        self.timer.start(1000)

    def _went(self, url: QUrl) -> None:
        """The page went elsewhere: from the sign-in into the portal — hidden, the token is
        there in a moment; a firm to choose first — the portal shown after all."""
        path = url.path()
        was = self.signing
        # SİMA Token may ask on a site of its own: not the portal yet
        self.signing = path.startswith(LOGIN_PATH) or url.host() != QUrl(BASE_URL).host()
        if self.signing:
            self.method = method_of(path) or self.method
            self.view.show()
        elif was:
            self.view.hide()
            QTimer.singleShot(SHOW_AFTER, self, self.show_portal)

    def show_portal(self) -> None:
        """No token of the firm yet: the user chooses it on the portal's page, in full."""
        if self.token is not None or self.signing:
            return
        self.view.show()
        self.resize(*LARGE)
        screen = self.screen()
        if screen is not None:
            frame = self.frameGeometry()
            frame.moveCenter(screen.availableGeometry().center())
            self.move(frame.topLeft())

    def _look_for_token(self) -> None:
        key = json.dumps(PORTAL_TOKEN_KEY)  # an error page has no storage: no token yet
        script = (
            f"(() => {{ try {{ return localStorage.getItem({key}); }} "
            "catch (e) { return null; } })()"
        )
        self.view.page().runJavaScript(script, 0, self._found)

    def _found(self, token: object) -> None:
        # a token of the portal user is there before a company is chosen: wait for its VÖEN
        found = token if isinstance(token, str) else None
        waiting = waiting_for(found, self.company)
        self.state.setText(waiting)
        if not waiting and found:
            self.timer.stop()
            self.token = found
            remember_method(self.method)
            self.accept()


def _small() -> QFont:
    """The small text of hints: a point below the application's font."""
    font = QFont()
    font.setPointSizeF(max(font.pointSizeF() - 1, 7))
    return font


def waiting_for(token: str | None, company: str = "") -> str:
    """What the sign-in window still waits for, said to the user; '' — the token is taken.
    A window that waits silently looks hung."""
    if not token:
        return tr("Ждём входа на портал…")
    if not token_alive(token):
        return tr("Вход на портал устарел — войдите ещё раз или обновите страницу")
    tin = company_tin(token)
    if not tin:
        return tr("Вход выполнен — выберите на портале компанию")
    if company and tin != company:
        return tr(
            "На портале выбрана фирма с VÖEN {tin}, а нужна VÖEN {own} — выберите её",
            tin=tin,
            own=company,
        )
    return ""


LOGIN_PATH = "/eportal/login"
LOGIN_URL = f"{BASE_URL}{LOGIN_PATH}"
METHODS = ("asan", "sima-token", "sima-sign")  # the portal's pages the users sign in by
SMALL, LARGE = (460, 700), (1100, 780)  # the sign-in alone; the portal to choose a firm on
SHOW_AFTER = 3000  # ms after the sign-in: the token usually comes sooner


def method_of(path: str) -> str:
    """Which of `METHODS` a page of the sign-in belongs to; '' — none, their list."""
    found = re.match(rf"{LOGIN_PATH}/([a-z-]+)(?:/|$)", path)
    return found[1] if found and found[1] in METHODS else ""


def last_method() -> str:
    """How the user signed in last time; '' — not yet: the list."""
    try:
        return method_of(f"{LOGIN_PATH}/{_method_file().read_text(encoding='utf-8').strip()}")
    except (OSError, UnicodeDecodeError):
        return ""


def remember_method(method: str) -> None:
    """Kept beside the window's cookies; one that cannot be written is only asked again."""
    try:
        _method_file().parent.mkdir(parents=True, exist_ok=True)
        _method_file().write_text(method, encoding="utf-8")
    except OSError:
        return


def _folder() -> Path:
    """The program's data folder: the window's cookies and its way to sign in."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))


def _method_file() -> Path:
    return _folder() / "portal-sign-in.txt"


# the portal's sign-in page without what is around the form and the two ways not used here
# (the identity card; the code and passwords), the cursor in the first field. Another page
# of the portal has none of these classes
ONLY_THE_FORM = """(() => {
  const style = document.createElement("style");
  style.textContent = `.login-page__header, .login-page__footer, .login-page .brand-logo,
    .login-page-image, .login-page a[href$="/login/pin"],
    .login-page a[href$="/login/password"] { display: none !important }
    .login-page__body, .login-form-container { padding-top: 0 !important;
      margin-top: 0 !important }`;
  document.documentElement.append(style);
  let tries = 0;
  const wait = setInterval(() => {
    const field = document.querySelector('.login-form-card form input');
    if (field) field.focus();
    if (field || ++tries > 50) clearInterval(wait);
  }, 200);
})()"""

NO_BROWSER = N_(
    "В этой сборке программы нет встроенного браузера — вход на портал невозможен. "
    "Установите полную версию: github.com/zaurww/modern-gl/releases"
)

_PAGE: list = []


def _page_class():
    """A page that opens links meant for a new tab («Daxil ol» on the portal is one) in
    itself: a built-in browser has no tabs, and without this such a click does nothing."""
    if not _PAGE:
        from PySide6.QtWebEngineCore import QWebEnginePage

        class SingleTabPage(QWebEnginePage):
            def createWindow(self, _type):
                # the new page only learns where it goes: send that address here
                popup = QWebEnginePage(self.profile(), self)
                popup.urlChanged.connect(lambda url: self._take(popup, url))
                return popup

            def _take(self, popup, url: QUrl) -> None:
                if url.isValid() and not url.isEmpty():
                    self.setUrl(url)
                    popup.deleteLater()

        _PAGE.append(SingleTabPage)
    return _PAGE[0]


_PROFILE: list = []


def _only_the_form():
    from PySide6.QtWebEngineCore import QWebEngineScript

    script = QWebEngineScript()
    script.setName("only-the-form")
    script.setSourceCode(ONLY_THE_FORM)
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentReady)
    script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
    return script


def _profile():
    """One browser profile for the program's life, its cookies kept on disk: it must outlive
    every page that uses it, so it belongs to the application, not to a window."""
    from PySide6.QtWebEngineCore import QWebEngineProfile
    from PySide6.QtWidgets import QApplication

    if not _PROFILE:
        profile = QWebEngineProfile("modern-gl-etaxes", QApplication.instance())
        profile.setPersistentStoragePath(str(_folder() / "etaxes-browser"))
        profile.scripts().insert(_only_the_form())
        _PROFILE.append(profile)
    return _PROFILE[0]


def sign_in(parent: QWidget | None = None, company: str = "") -> str | None:
    """Open the portal and wait for the user to sign in (for the firm with the VÖEN
    `company`, if given); the token, or None."""
    try:
        dialog = PortalLoginDialog(parent, company)
    except ImportError:  # a build without QtWebEngine (0.1.1 was one)
        QMessageBox.warning(parent, tr("Вход на портал e-taxes"), tr(NO_BROWSER))
        return None
    if parent is None:  # alone, for the browser (D273): Windows would leave it behind
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        # on top only to come forward: then an ordinary window, so that KeePass and other
        # windows can be put over it (the password is typed from them)
        QTimer.singleShot(1500, lambda: let_others_over(dialog))
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return dialog.token
    return None


def let_others_over(dialog: QDialog) -> None:
    """Drop «always on top» from a window already shown: through its native window, which
    changes the flag in place (the widget's own setter would hide and recreate it)."""
    handle = dialog.windowHandle()
    if handle is not None:
        handle.setFlag(Qt.WindowType.WindowStaysOnTopHint, False)


_TOKEN: list[str] = []  # the portal session open in the program: in memory only (D72)


def portal_token(
    parent: QWidget | None = None,
    ask: Callable[..., str | None] | None = None,
    company: str = "",
) -> str | None:
    """The token of the portal session open in the program, or a sign-in: the portal's
    page, which closes by itself at once while the portal still knows the browser (D112).
    `company`: the VÖEN wanted — a token of another firm is not taken (D113)."""
    if _TOKEN and token_alive(_TOKEN[0]) and company in ("", company_tin(_TOKEN[0])):
        return _TOKEN[0]
    token = ask(parent) if ask else sign_in(parent, company)
    if token:
        _TOKEN[:] = [token]
    return token


def forget_token() -> None:
    """The portal refused the token: the next call signs in again."""
    _TOKEN.clear()
