"""The marked lines of a statement in the browser (D256, D243, D285): the search of its
lines, the marked changed at once — another counterparty, kind, element of a directory —
or deleted with «Geri al», a deleted line of the bank restored or said a duplicate. Each is
one scenario of `BankModule`, all the marked or none; here only JSON."""

from __future__ import annotations

import secrets
from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import Removed, load_bank_operations
from modern_gl.application.bank.marked import (
    kinds_offered,
    marked_operations,
    marked_removals,
    value_directories,
)
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.search import found_lines, found_summary
from modern_gl.application.bank.statement import statement
from modern_gl.application.bank.words import removed_text
from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import place_of

# what «Geri al» of a deletion writes back, by its token: a line typed by hand leaves no
# trace in the file — the few last deletions are kept here while the site runs
_UNDO: dict[str, tuple[str, str, Removed]] = {}
_KEPT = 20


def frame(place: BankPlace) -> dict[str, Any]:
    """What the statement's page needs to change the marked: the kinds of the account."""
    return {"kinds": [{"kind": kind, "label": tr(name)} for kind, name in kinds_offered(place)]}


def found(
    conn: Connection, company_id: int, key: str, date_from: str, date_to: str, query: str
) -> dict[str, Any]:
    """The lines of the statement the search leaves: their documents' numbers, the removed
    ones by their removals, and the sum of what was found."""
    place = place_of(conn, company_id, key)
    read = statement(conn, company_id, place, date_from, date_to, removed=True)
    kept = found_lines(read.lines, query)
    return {
        "numbers": [x.number for x in kept if x.removal_id is None],
        "removals": [x.removal_id for x in kept if x.removal_id is not None],
        "summary": found_summary(kept),
    }


def _ids(sent: object) -> list[int]:
    """The numbers a request names; ValueError — none, or not numbers."""
    if not isinstance(sent, list) or not sent:
        raise ValueError(tr("Отметьте строки банковских операций галочкой"))
    ids: list[int] = []
    for value in sent:  # pyright: ignore[reportUnknownVariableType]
        if type(value) is not int:  # pyright: ignore[reportUnknownArgumentType]
            raise ValueError(tr("Неверные данные формы"))
        ids.append(value)
    return ids


def directories(conn: Connection, company_id: int, key: str, numbers: str) -> dict[str, Any]:
    """`?numbers=3,4`: the directories of the marked lines' accounts and the counterparty
    whose contracts are offered (`value_directories`)."""
    if not all(n.isdecimal() for n in numbers.split(",")):
        raise ValueError(tr("Неверный запрос списка"))
    place = place_of(conn, company_id, key)
    ids = marked_operations(conn, company_id, place, [int(n) for n in numbers.split(",")])
    cat = Catalog(conn, company_id)
    kinds, owner = value_directories(cat, load_bank_operations(conn, company_id, ids).values())
    return {"directories": [{"kind": k, "name": cat.kinds[k]} for k in kinds], "owner": owner}


def change(
    ledger: Ledger, company_id: int, company: str, key: str, data: Mapping[str, Any]
) -> dict[str, Any]:
    """`{action, numbers, value}`: the marked operations changed or deleted."""
    action, value = data.get("action"), data.get("value")
    if action not in ("counterparty", "kind", "value", "remove", "duplicates"):
        raise ValueError(tr("Неверные данные формы"))
    place = place_of(ledger.conn, company_id, key)
    ids = marked_operations(ledger.conn, company_id, place, _ids(data.get("numbers")))
    bank = ledger.bank
    if action in ("remove", "duplicates"):
        duplicate = action == "duplicates"
        done = bank.remove_bank_operations(company_id, ids, duplicate)
        return {"message": removed_text(done, 0, duplicate), "undo": _keep(company, key, done)}
    if action == "kind":
        if not isinstance(value, str):
            raise ValueError(tr("Неверные данные формы"))
        n = bank.change_kind(company_id, ids, value)
    else:
        if type(value) is not int:
            raise ValueError(tr("Неверные данные формы"))
        by = bank.change_counterparty if action == "counterparty" else bank.change_line_value
        n = by(company_id, ids, value)
    return {"message": tr("Изменено операций: {n}", n=n)}


def _keep(company: str, key: str, done: Removed) -> str:
    token = secrets.token_urlsafe(12)
    _UNDO[token] = (company, key, done)
    for old in list(_UNDO)[:-_KEPT]:
        del _UNDO[old]
    return token


def undo(
    ledger: Ledger, company_id: int, company: str, key: str, data: Mapping[str, Any]
) -> dict[str, Any]:
    """«Geri al» of a deletion, once: the bank's lines restored, the typed written again."""
    kept = _UNDO.get(str(data.get("token") or ""))
    if kept is None or kept[:2] != (company, key):
        raise ValueError(tr("Вернуть уже нельзя — восстановите строки в выписке"))
    saved = ledger.bank.undo_removal(company_id, kept[2])
    del _UNDO[str(data["token"])]
    return {"message": tr("Возвращено операций: {n}", n=len(saved))}


def removed(ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{action, removals}`: the deleted lines of the bank restored, said duplicates
    (`duplicate`) or money missing again (`missing`)."""
    action = data.get("action")
    if action not in ("restore", "duplicate", "missing"):
        raise ValueError(tr("Неверные данные формы"))
    place = place_of(ledger.conn, company_id, key)
    ids = marked_removals(ledger.conn, company_id, place, _ids(data.get("removals")))
    if action == "restore":
        saved = ledger.bank.restore_bank_operations(company_id, ids)
        return {"message": tr("Восстановлено операций: {n}", n=len(saved))}
    ledger.bank.mark_removed_duplicates(company_id, ids, action == "duplicate")
    return {"message": ""}
