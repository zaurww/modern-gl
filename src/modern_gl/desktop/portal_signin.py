"""`modern-gl --portal-login <VÖEN> [--lang az|ru]` (D273): the program's portal window
alone, for the browser's pages. The web server on this computer starts it when a page needs
the tax portal: the user signs in as in the program (ASAN İmza, the firm chosen), the
window closes, the token goes to the server by the pipe of its output — one line — and
nowhere else. Exit 0 — signed in; 1 — the window was closed."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from modern_gl import i18n
from modern_gl.desktop import theme
from modern_gl.desktop.portal_login import sign_in

FLAG = "--portal-login"


def _value(args: list[str], flag: str) -> str:
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else ""


def main(args: list[str] | None = None) -> int:
    """`args` — the command line without the program's name."""
    args = sys.argv[1:] if args is None else args
    company = "".join(ch for ch in _value(args, FLAG) if ch.isdigit())
    lang = _value(args, "--lang")
    i18n.set_language(lang if lang in i18n.LANGUAGES else i18n.DEFAULT)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    found = QApplication.instance()
    app = found if isinstance(found, QApplication) else QApplication(sys.argv[:1])
    # the program's names: the portal's cookies are the program's, kept between sign-ins
    app.setApplicationName("Modern GL")
    app.setOrganizationName("ModernGL")
    theme.apply(app)
    token = sign_in(None, company)
    if not token:
        return 1
    out = sys.stdout or open(1, "w", closefd=False)  # noqa: SIM115 a GUI build has no sys.stdout
    out.write(token + "\n")
    out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
