"""The request to a company the React pages read (D258): which company, the period, the
book, the search — read from the address, the same for every section."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from modern_gl.application.books import BOOKS
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection


def book_names() -> dict[str, str]:
    return {"common": tr("Общий учёт"), "ifrs": tr("МСФО"), "tax": tr("Налоговый учёт")}


@dataclass(frozen=True)
class View:
    """One request to a company: which one, for what period, in which book."""

    conn: Connection
    company_id: int
    company: str
    many: bool  # there are other companies to go back to
    date_from: str
    date_to: str
    book: str
    books: bool  # the company keeps parallel books
    search: str = ""
    writable: bool = False  # started with --write: the journal's documents can be entered
    stock_only: bool = False  # the company keeps only stock (D90): no section of the books

    @property
    def period(self) -> dict[str, str]:
        return {"from": self.date_from, "to": self.date_to, "book": self.book}


def iso_date(text: str, default: str) -> str:
    """A date of the address; anything else — the default."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return default


def book_of(text: str) -> str:
    return text if text in BOOKS else "common"
