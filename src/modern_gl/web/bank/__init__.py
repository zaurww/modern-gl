"""«Банк и касса» in the browser (D78, D268): the bank accounts by group, the statements
of one, a statement with its lines — `application.bank` read, nothing decided here."""

from __future__ import annotations

from modern_gl.web.bank.answers import accounts_page, statement_page, statements_page
from modern_gl.web.bank.labels import labels
from modern_gl.web.sections import Read, Section, register

register(
    Section(
        "bank",
        reads=(
            Read("bank", accounts_page, page=True),
            Read("bank/{key}", statements_page, page=True),
            Read("bank/{key}/statement", statement_page, page=True),
        ),
        labels=labels,
        nav=True,
    )
)
