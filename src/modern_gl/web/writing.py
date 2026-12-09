"""Writing to a company file from the browser (D259), one `Ledger` scenario a request."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from modern_gl.application.ledger import Ledger
from modern_gl.assistant.companies import Companies


@contextmanager
def writing(companies: Companies, name: str) -> Iterator[tuple[Ledger, int]]:
    """The company file itself, briefly (as the assistant's drafts, D84): the program may
    have it open — SQLite lets both write in turn. The reports read their snapshot again."""
    conn, company_id = companies.workspace.open(companies.path(name), lock=False)
    try:
        yield Ledger(conn), company_id
    finally:
        conn.close()
