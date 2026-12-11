"""The year demo for the tests: built once in a test process (~10 s), then copied."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from modern_gl.application.ledger import Ledger
from modern_gl.demo_year import create_year_demo
from modern_gl.i18n import set_document_language, set_language
from modern_gl.infrastructure.db import Connection, connect

YearDemo = Callable[..., tuple[Connection, int]]


@pytest.fixture(scope="session")
def year_demo() -> YearDemo:
    """`year_demo()`: the year demo (2026, every module, closed through 30.06) in memory,
    `year_demo(path)` — in a file; Russian, as the tests read it. The connection is the
    test's own: what it changes, no other test sees."""
    built: list[tuple[bytes, int]] = []

    def copy(path: str | Path = ":memory:") -> tuple[Connection, int]:
        if not built:
            set_language("ru")
            set_document_language(None)
            first = connect(":memory:")
            company_id = create_year_demo(Ledger(first))
            built.append((first.serialize(), company_id))
            first.close()
        data, company_id = built[0]
        conn = connect(path)
        source = sqlite3.connect(":memory:")
        try:
            source.deserialize(data)
            source.backup(conn)
        finally:
            source.close()
        return conn, company_id

    return copy
