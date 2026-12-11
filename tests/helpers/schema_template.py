"""A new, empty database gets its schema from a copy, not from the migrations again.

Every test makes at least one database, and each one ran all the migrations (78 scripts,
841 statements — 0.4 s, most of an average test). Here the migrations build the schema
once in a test process; every later empty database is a page-for-page copy of that
(1 ms). A database that is not empty — an older file being updated — and a test that
gives the program other migrations go the real way, so what is tested stays the same.
"""

from __future__ import annotations

import sqlite3

from modern_gl.infrastructure import db

_migrate = db.migrate
_MIGRATIONS = db.MIGRATIONS_DIR
_built: list[bytes] = []  # the schema as the migrations made it, once it was made


def _is_new(conn: db.Connection) -> bool:
    return db.schema_version(conn) == 0 and not db.table_names(conn)


def migrate(conn: db.Connection) -> None:
    """`db.migrate` for the tests: the same schema, copied when it was already built."""
    if db.MIGRATIONS_DIR != _MIGRATIONS or not _is_new(conn):
        _migrate(conn)
        return
    if not _built:
        _migrate(conn)
        _built.append(conn.serialize())
        return
    source = sqlite3.connect(":memory:")
    try:
        source.deserialize(_built[0])
        source.backup(conn)
    finally:
        source.close()


def install() -> None:
    """From now on `db.connect` in this process takes the schema from the copy."""
    db.migrate = migrate
