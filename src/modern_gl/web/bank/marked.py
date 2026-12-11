"""The marked lines of a statement in the browser (D256, D243, D285): the search of its
lines, the marked changed at once — another counterparty, kind, element of a directory —
or deleted with «Geri al», a deleted line of the bank restored or said a duplicate. Each is
one scenario of `BankModule`, all the marked or none; here only JSON."""

from __future__ import annotations

import secrets
from collections.abc import Mapping
from typing import Any

from modern_gl.application.bank import (
    BulkPosted,
    NotThisAccount,
    Removed,
    load_bank_operations,
    transfer_targets,
)
from modern_gl.application.bank.marked import (
    kinds_offered,
    line_accounts,
    marked_operations,
    marked_removals,
    value_directories,
)
from modern_gl.application.bank.operation_types import operation_type
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.search import found_lines, found_summary
from modern_gl.application.bank.statement import statement
from modern_gl.application.bank.words import not_this_text, reasons, removed_text
from modern_gl.application.catalog import Catalog
from modern_gl.application.ledger import Ledger
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank import types
from modern_gl.web.bank.places import key_of, place_of

# what «Geri al» takes back, by its token: a line typed by hand leaves no trace in the
# file, a batch posted — none of which were drafts; the few last ones are kept here while
# the site runs
Undo = tuple[str, Removed | NotThisAccount | BulkPosted]  # what was done, and its trace
_UNDO: dict[str, tuple[str, str, Undo]] = {}
_KEPT = 20


def frame(conn: Connection, company_id: int, place: BankPlace) -> dict[str, Any]:
    """What the statement's page needs to change the marked: the kinds of the account,
    the other accounts of its currency its lines can be moved to."""
    targets = transfer_targets(conn, company_id, place.key, place.currency_id)
    return {
        "kinds": [{"kind": kind, "label": tr(name)} for kind, name in kinds_offered(place)],
        "targets": [{"key": key_of(p), "title": p.name} for p in targets],
    }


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
    """`?numbers=3,4`: the directories of the marked lines' accounts, the counterparty
    whose contracts are offered (`value_directories`), and the accounts themselves."""
    if not all(n.isdecimal() for n in numbers.split(",")):
        raise ValueError(tr("Неверный запрос списка"))
    place = place_of(conn, company_id, key)
    ids = marked_operations(conn, company_id, place, [int(n) for n in numbers.split(",")])
    cat = Catalog(conn, company_id)
    operations = list(load_bank_operations(conn, company_id, ids).values())
    kinds, owner = value_directories(cat, operations)
    return {
        "directories": [{"kind": k, "name": cat.kinds[k]} for k in kinds],
        "owner": owner,
        # the accounts their lines are on, the most used first — by name (D276)
        "accounts": [{"id": a, "label": cat.accounts[a].name} for a in line_accounts(operations)],
    }


CHANGES = ("counterparty", "kind", "value", "account", "line-account", "move")
REMOVALS = ("remove", "duplicates", "not-this")
ACTIONS = (*CHANGES, *REMOVALS, "post", "unpost", "checked")


def change(
    ledger: Ledger, company_id: int, company: str, key: str, data: Mapping[str, Any]
) -> dict[str, Any]:
    """`{action, numbers, value}`: the marked operations changed, posted, moved, deleted;
    `undo` — the token of «Geri al», when it can be taken back."""
    action = data.get("action")
    if action not in ACTIONS:
        raise ValueError(tr("Неверные данные формы"))
    place = place_of(ledger.conn, company_id, key)
    crossed = data.get("removals") if action == "not-this" else None
    numbers = [] if crossed and not data.get("numbers") else _ids(data.get("numbers"))
    ids = marked_operations(ledger.conn, company_id, place, numbers)
    if action in CHANGES:
        return {"message": _changed(ledger, company_id, ids, action, data.get("value"))}
    if action == "checked":  # a person saw the lines the import posted: no strip
        n = ledger.bank.mark_checked(company_id, ids, True)
        return {"message": tr("Проверено: {n}", n=n)}
    if action in ("post", "unpost"):
        message, back = _posted(ledger, company_id, ids, action)
    else:
        removals = marked_removals(ledger.conn, company_id, place, _ids(crossed)) if crossed else []
        message, back = _removed(ledger, company_id, ids, removals, action)
    return {"message": message, "undo": _keep(company, key, back)}


def _changed(ledger: Ledger, company_id: int, ids: list[int], action: str, value: object) -> str:
    """The marked operations with another counterparty, kind, element, account — or on
    another bank account; what is said of it."""
    bank = ledger.bank
    if action == "move" and isinstance(value, str):
        target = place_of(ledger.conn, company_id, value)
        bank.move_bank_operations(company_id, ids, target.account_id, target.subconto)
        return tr("Перенесено на {name}: {n}", name=target.name, n=len(ids))
    if action == "kind" and isinstance(value, str):
        kind = types.said(value)  # «#12» — the company's own kind, under its nature
        if isinstance(kind, int):
            nature = operation_type(ledger.conn, company_id, kind).nature
            n = bank.change_kind(company_id, ids, nature, kind)
        else:
            n = bank.change_kind(company_id, ids, kind)
    elif action == "line-account" and type(value) is int:  # a draft's own line answered
        n = bank.set_line_account(company_id, ids, value)
    elif action == "account" and isinstance(value, list) and len(value) == 2:  # pyright: ignore[reportUnknownArgumentType]
        old, new = _ids(value)
        return tr(
            "Счёт сменён у операций: {n}", n=bank.change_line_account(company_id, ids, old, new)
        )
    elif action in ("counterparty", "value") and type(value) is int:
        by = bank.change_counterparty if action == "counterparty" else bank.change_line_value
        n = by(company_id, ids, value)
    else:
        raise ValueError(tr("Неверные данные формы"))
    return tr("Изменено операций: {n}", n=n)


def _posted(ledger: Ledger, company_id: int, ids: list[int], action: str) -> tuple[str, Undo]:
    """The marked drafts posted, or the posted made drafts again — each on its own: one
    that cannot stays as it was, and the message says why."""
    if action == "post":
        done = ledger.bank.post_bank_operations(company_id, ids)
        nothing = tr("Отметьте черновики банковских операций галочкой")
        text = tr("Проведено: {n}", n=len(done.posted))
        left = tr(
            "Остались черновиками: {n}\n\n{reasons}", n=len(done.failed), reasons=reasons(done)
        )
    else:
        done = ledger.bank.unpost_bank_operations(company_id, ids)
        nothing = tr("Отметьте проведённые банковские операции галочкой")
        text = tr("Возвращено в черновики: {n}", n=len(done.posted))
        left = tr(
            "Остались проведёнными: {n}\n\n{reasons}", n=len(done.failed), reasons=reasons(done)
        )
    if not done.posted and not done.failed:
        raise ValueError(nothing)
    if done.failed:
        text += "\n" + left
    return text, ("posted" if action == "post" else "unposted", done)


def _removed(
    ledger: Ledger, company_id: int, ids: list[int], removals: list[int], action: str
) -> tuple[str, Undo]:
    if action == "not-this":
        gone = ledger.bank.remove_not_this_account(company_id, ids, removals)
        return not_this_text(gone), ("not-this", gone)
    duplicate = action == "duplicates"
    done = ledger.bank.remove_bank_operations(company_id, ids, duplicate)
    return removed_text(done, 0, duplicate), ("removed", done)


def _keep(company: str, key: str, back: Undo) -> str | None:
    """The token «Geri al» comes back with; None — nothing was done to take back."""
    if isinstance(back[1], BulkPosted) and not back[1].posted:
        return None
    token = secrets.token_urlsafe(12)
    _UNDO[token] = (company, key, back)
    for old in list(_UNDO)[:-_KEPT]:
        del _UNDO[old]
    return token


def undo(
    ledger: Ledger, company_id: int, company: str, key: str, data: Mapping[str, Any]
) -> dict[str, Any]:
    """«Geri al», once: what was deleted is written back, what was posted is a draft again
    (with the import's note it had), what went to drafts is posted."""
    token = str(data.get("token") or "")
    kept = _UNDO.get(token)
    if kept is None or kept[:2] != (company, key):
        raise ValueError(tr("Вернуть уже нельзя — восстановите строки в выписке"))
    bank, (what, done) = ledger.bank, kept[2]
    if isinstance(done, Removed):
        said = tr("Возвращено операций: {n}", n=len(bank.undo_removal(company_id, done)))
    elif isinstance(done, NotThisAccount):
        saved = bank.undo_not_this_account(company_id, done)
        said = tr("Возвращено операций: {n}", n=len(saved))
    elif what == "posted":
        back = bank.unpost_bank_operations(company_id, done.posted, done.notes)
        said = tr("Возвращено в черновики: {n}", n=len(back.posted))
    else:
        again = bank.post_bank_operations(company_id, done.posted)
        said = tr("Проведено: {n}", n=len(again.posted))
    del _UNDO[token]
    return {"message": said}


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
