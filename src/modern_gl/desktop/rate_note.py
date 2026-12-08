"""«На дату курс не загружен» under a currency form (a document, a bank operation, a
conversion) and its button: the Central Bank's rates of the date loaded right from there."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from modern_gl.desktop.portal_worker import PortalRun, run_on_portal
from modern_gl.desktop.session import Session
from modern_gl.desktop.widgets import button
from modern_gl.domain.dates import ru_date
from modern_gl.domain.errors import LedgerError
from modern_gl.i18n import tr
from modern_gl.infrastructure.cbar import RatesUnavailableError
from modern_gl.infrastructure.etaxes import PortalError

Rates = dict[str, tuple[int, int]]  # {code: (rate, nominal)}


def rate_note(tooltip: str) -> tuple[QFrame, QLabel, QPushButton]:
    """The note (hidden until a rate is missing), its text and «Загрузить курс ЦБА»."""
    frame = QFrame()
    frame.setObjectName("note")
    row = QHBoxLayout(frame)
    row.setContentsMargins(14, 8, 8, 8)
    text = QLabel()
    text.setWordWrap(True)
    row.addWidget(text, 1)
    load = button(tr("Загрузить курс ЦБА"), "flat", tooltip)
    row.addWidget(load)
    frame.hide()
    return frame, text, load


def fetch_day_rates(
    session: Session,
    owner: QObject,
    day: date,
    fetched: Callable[[Rates], None],
    failed: Callable[[str], None],
) -> PortalRun:
    """The Central Bank's rates of `day` asked off the window's thread (cbar.az may keep
    it waiting up to its timeout): to `fetched` — or what went wrong to `failed` — back
    on the window's thread, unless `owner` is gone by then."""
    fetch = session.fetch_rates

    def job(_say: Callable[[str], None]) -> Rates:
        try:
            return fetch(day)
        except RatesUnavailableError as e:  # no connection, no rates of the day: said
            raise PortalError(str(e)) from e

    return run_on_portal(owner, job, lambda _text: None, fetched, failed)


def load_day_rates(
    session: Session,
    load: QPushButton,
    day: date,
    show_error: Callable[[str], None],
    done: Callable[[], None],
) -> PortalRun:
    """The rates of `day` into the company, told in a toast; an error goes to
    `show_error`. Loaded — `done` (the form takes them). `load` waits meanwhile."""
    load.setEnabled(False)

    def failed(message: str) -> None:
        load.setEnabled(True)
        show_error(message)

    def fetched(rates: Rates) -> None:
        load.setEnabled(True)
        try:
            count = session.ledger.import_rates(session.company_id, day, rates)
        except LedgerError as e:
            show_error(str(e))
            return
        when = ru_date(day.isoformat())
        session.notify(tr("Курсы ЦБА на {date} загружены: {n}", date=when, n=count))
        done()

    return fetch_day_rates(session, load, day, fetched, failed)
