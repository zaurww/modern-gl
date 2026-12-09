"""What the cells of a form read (D259): the lists they offer, «as the last time»."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from modern_gl.application.catalog import Catalog
from modern_gl.i18n import tr
from modern_gl.web.answer import as_json
from modern_gl.web.cells import lists
from modern_gl.web.shared.cells import POSITIONS
from modern_gl.web.view import View


def choices(view: View, query: dict[str, str]) -> str:
    """What a cell of the form offers for the text typed: accounts, or the elements of a
    directory (a contract — of the chosen counterparty)."""
    cat = Catalog(view.conn, view.company_id)
    text = query.get("q", "")
    if query.get("what") == "account":
        return as_json({"items": lists.account_choices(cat, text)})
    if query.get("what") == "invoice":
        return as_json({"items": _invoice_choices(cat, query)})
    if query.get("what") == "currency":
        return as_json({"items": lists.currency_choices(cat, text)})
    kind, owner = query.get("kind", ""), query.get("owner", "")
    account, pos = query.get("account", ""), query.get("pos", "")
    if not kind.isdecimal() or not all(x.isdecimal() for x in (owner, account, pos) if x):
        raise ValueError(tr("Неверный запрос списка"))
    recent = lists.recent_values(cat, int(account), int(pos)) if account and pos else []
    found = lists.value_choices(cat, int(kind), int(owner) if owner else None, text, recent)
    return as_json({"items": found})


def _invoice_choices(cat: Catalog, query: dict[str, str]) -> list[dict[str, Any]]:
    """`?what=invoice&side=debit&account=7&subconto=[12]&date=2026-03-10&q=`."""
    side, account = query.get("side", ""), query.get("account", "")
    try:
        values = json.loads(query.get("subconto") or "[]")
        day = date.fromisoformat(query.get("date", "")).isoformat()
    except ValueError:
        values, day = None, ""
    if (
        side not in ("debit", "credit")
        or not account.isdecimal()
        or not isinstance(values, list)
        or not all(v is None or type(v) is int for v in values)
    ):
        raise ValueError(tr("Неверный запрос списка"))
    return lists.invoice_choices(cat, side, int(account), values, day, query.get("q", ""))


def last_time(view: View, query: dict[str, str]) -> str:
    """«As the last time» for a side of a line: `?side=debit&account=7&subconto=[12,null]`."""
    side, account = query.get("side", ""), query.get("account", "")
    try:
        values = json.loads(query.get("subconto") or "[]")
    except ValueError:
        values = None
    if (
        side not in ("debit", "credit")
        or not account.isdecimal()
        or not isinstance(values, list)
        or len(values) > POSITIONS
        or not all(v is None or type(v) is int for v in values)
    ):
        raise ValueError(tr("Неверный запрос списка"))
    return as_json(lists.last_line(Catalog(view.conn, view.company_id), side, int(account), values))
