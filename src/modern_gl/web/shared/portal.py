"""The tax portal for the browser's pages (D273): deposit, purchases, sales — whatever reads
new.e-taxes.gov.az asks here for the token of the company's VÖEN.

The browser cannot sign in for the program: a page of 127.0.0.1 cannot read the portal's
storage. So the server opens the program's own portal window on this computer
(`modern-gl --portal-login`, `desktop/portal_signin`): the user signs in as in the program,
the token comes back by the window's output. It is kept here, in memory only, by VÖEN, while
it lives (10 minutes), and never goes to the browser. A server on another computer than the
user's (D260) would open the window there: not for it yet.

The window may stay open for minutes: only a request of its own waits for it (a section's
`Write(alone=True)`, `sign_in`); the pages that read the portal take the token kept
(`kept_token`) and never wait — the rest of the site goes on answering meanwhile."""

from __future__ import annotations

import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from modern_gl import i18n
from modern_gl.i18n import tr
from modern_gl.infrastructure.etaxes import company_name, company_tin, token_alive

WAIT = 15 * 60  # seconds for the user to sign in: ASAN İmza waits for the phone


def sign_in_command(tin: str, lang: str) -> list[str]:
    """The program's portal window alone: the installed program, or the sources."""
    if getattr(sys, "frozen", False):
        program = Path(sys.executable).with_name("modern-gl.exe")
        return [str(program), "--portal-login", tin, "--lang", lang]
    module = "modern_gl.desktop.portal_signin"
    return [sys.executable, "-m", module, "--portal-login", tin, "--lang", lang]


def window_sign_in(tin: str) -> str | None:
    """The portal's window on this computer; the token, or None — closed."""
    command = sign_in_command(tin, i18n.language())
    try:
        done = subprocess.run(  # noqa: S603 our own program, the VÖEN only digits
            command, capture_output=True, text=True, timeout=WAIT, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    token = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else ""
    return token or None


SIGN_IN: Callable[[str], str | None] = window_sign_in  # the tests put a portal of their own

_TOKENS: dict[str, str] = {}  # VÖEN → the token: in memory only (D72)
_KEEP = threading.Lock()  # the tokens kept: held a moment only
_WINDOW = threading.Lock()  # one window at a time: two pages do not open two


def _digits(tin: str) -> str:
    return "".join(ch for ch in tin if ch.isdigit())


def _alive(tin: str) -> str | None:
    with _KEEP:
        token = _TOKENS.get(tin)
    return token if token and token_alive(token) else None


def _keep(tin: str, token: str) -> None:
    with _KEEP:
        _TOKENS[tin] = token


def sign_in(tin: str) -> None:
    """The portal signed in for the firm with the VÖEN `tin`: at once when a token lives,
    else the portal's window (it may take minutes: this request waits, alone). A refusal —
    ValueError."""
    tin = _digits(tin)
    if not tin:
        raise ValueError(tr("У компании не указан VÖEN — укажите его в настройках компании"))
    with _WINDOW:
        if _alive(tin):
            return
        token = SIGN_IN(tin)
        if not token:
            raise ValueError(tr("Вход на портал не выполнен — окно портала закрыто"))
        if company_tin(token) != tin:
            raise ValueError(
                tr(
                    "Портал открыт для «{name}» · VÖEN {theirs}, а у этой компании VÖEN {own}. "
                    "Выберите на портале нужную фирму.",
                    name=company_name(token) or "—",
                    theirs=company_tin(token) or "—",
                    own=tin,
                )
            )
        _keep(tin, token)


def any_firm() -> str:
    """For a company whose VÖEN is not known yet: the portal's window for whatever firm the
    user chooses there; its token, kept by its VÖEN — the page then asks whether that firm
    is this company (as the program does, D113)."""
    with _WINDOW:
        token = SIGN_IN("")
        tin = company_tin(token) if token else ""
        if not token or not tin:
            raise ValueError(tr("Вход на портал не выполнен — окно портала закрыто"))
        _keep(tin, token)
        return token


def kept_token(tin: str) -> str:
    """The token kept for the VÖEN `tin`; none living — ValueError: the page signs in
    first (`sign_in`), nothing here waits for a window."""
    token = _alive(_digits(tin))
    if not token:
        raise ValueError(tr("Вход на портал устарел — нажмите ещё раз, откроется окно портала"))
    return token


def signed_in(tin: str) -> bool:
    """The portal is signed in for the firm with the VÖEN `tin` now."""
    return _alive(_digits(tin)) is not None


def forget(tin: str) -> None:
    """The portal refused the token (401): the next request signs in again."""
    with _KEEP:
        _TOKENS.pop(_digits(tin), None)
