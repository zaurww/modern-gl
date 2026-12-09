"""«Банк и касса» in the browser (D78, D268, D269): the bank accounts by group, the
statements of one, a statement with its lines; a statement loaded from the bank's files —
`application.bank` decides, nothing is decided here."""

from __future__ import annotations

from modern_gl.web.bank.answers import (
    accounts_page,
    file_check,
    file_load,
    file_page,
    statement_page,
    statements_page,
)
from modern_gl.web.bank.labels import labels
from modern_gl.web.sections import Read, Section, Write, register

MAX_FILES = 30_000_000  # statement files, base64: a year of a busy account in Excel

register(
    Section(
        "bank",
        reads=(
            Read("bank", accounts_page, page=True),
            Read("bank/{key}", statements_page, page=True),
            Read("bank/{key}/statement", statement_page, page=True),
            Read("bank/file", file_page, page=True, writable=True),
        ),
        writes=(
            Write("bank/file", file_load, max_body=MAX_FILES),
            Write("bank/file/check", file_check, max_body=MAX_FILES),
        ),
        labels=labels,
        nav=True,
    )
)
