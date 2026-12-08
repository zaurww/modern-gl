"""The opening balances the statements give (D-new-start-balances), offered once the files
are loaded: «Начальные остатки на 01.09.2026 по выпискам: PAŞA Bank AZN 1 000.00, …»
and a button that takes them. A currency's rate of the day before is fetched first."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date

from PySide6.QtWidgets import QLabel, QPushButton

from modern_gl.application.bank.file_openings import FileOpenings, file_openings
from modern_gl.application.bank.files import BankFile
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.currencies import rate_on
from modern_gl.application.queries import load_document
from modern_gl.desktop.import_window import say
from modern_gl.desktop.session import Session
from modern_gl.domain.dates import ru_date
from modern_gl.domain.errors import LedgerError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr


class FileOpeningsOffer:
    """The note and the button of the window; `taken` — called once they are in."""

    def __init__(
        self, session: Session, note: QLabel, button: QPushButton, taken: Callable[[], None]
    ) -> None:
        self.s, self.note, self.button, self.taken = session, note, button, taken
        self.found: FileOpenings | None = None
        button.clicked.connect(self.take)
        button.hide()

    def show(self, files: Sequence[BankFile], places: Mapping[str, BankPlace]) -> None:
        self.found = file_openings(self.s.conn, self.s.company_id, files, places)
        if self.found is None or self.s.read_only:
            return
        balances = ", ".join(
            " ".join(filter(None, (o.place.name, format_minor(o.amount), o.place.currency)))
            for o in self.found.lines
        )
        say(
            self.note,
            tr(
                "Начальных остатков на {date} в программе нет. По выпискам: {balances}.",
                date=ru_date(self.found.start),
                balances=balances,
            ),
            "warning",
        )
        self.button.show()

    def take(self) -> None:
        found = self.found
        if found is None:
            return
        try:
            self._rates(found)
            doc_id = self.s.ledger.bank.take_file_openings(self.s.company_id, found)
        except LedgerError as e:
            say(self.note, str(e), "warning")
            return
        number = load_document(self.s.conn, self.s.company_id, doc_id).number
        say(
            self.note,
            tr(
                "Начальные остатки на {date} взяты из выписок — документ №{n}.",
                date=ru_date(found.start),
                n=number,
            ),
        )
        self.button.hide()
        self.found = None
        self.taken()

    def _rates(self, found: FileOpenings) -> None:
        """The day before the start: a currency's rate fetched when it is not there."""
        day = found.day_before
        for line in found.lines:
            currency = line.place.currency_id
            if currency is None:
                continue
            rate = rate_on(self.s.conn, self.s.company_id, currency, day)
            if rate is None or rate.rate_date != day:
                when = date.fromisoformat(day)
                self.s.ledger.import_rates(self.s.company_id, when, self.s.fetch_rates(when))
                return
