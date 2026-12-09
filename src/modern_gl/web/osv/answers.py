"""«Оборотно-сальдовая ведомость» (D190): the trial balance and the rows under a row."""

from __future__ import annotations

import json

from modern_gl.application.catalog import Catalog
from modern_gl.i18n import tr
from modern_gl.reporting import answers
from modern_gl.reporting.reports import CORR, MONTH, SUBCONTO_KINDS, Step
from modern_gl.web.sections import Answer, Asked


def trial_balance(asked: Asked) -> Answer:
    view = asked.view
    osv = answers.trial_balance(view.conn, view.company_id, view.date_from, view.date_to, view.book)
    cat = Catalog(view.conn, view.company_id)
    for row in osv["rows"]:  # what an account row opens by (D190)
        row["kinds"] = answers.split_kinds(cat, row["code"], view.date_from, view.date_to)
    return {"rows": osv["rows"], "total": osv["total"]}


def osv_split(asked: Asked) -> Answer:
    view, query = asked.view, asked.query
    """The rows under a row of the trial balance (D190); only the figures, no page around."""
    split = answers.osv_split(
        view.conn,
        view.company_id,
        query.get("account", ""),
        view.date_from,
        view.date_to,
        view.book,
        steps_of(query.get("steps", "")),
        query.get("by", ""),
    )
    return split


def steps_of(text: str) -> tuple[Step, ...]:
    """The steps of the address: JSON [[kind, value], …] — a subconto value or a corr
    account by id (null — «не указано»), a month as "YYYY-MM"."""
    try:
        items = json.loads(text or "[]")
    except json.JSONDecodeError:
        items = None
    steps: list[Step] = []
    for item in items if isinstance(items, list) else [None]:
        match item:
            case [str(kind), (int() | None) as value] if kind in (*SUBCONTO_KINDS, CORR):
                steps.append((kind, value))
            case [str(kind), str(value)] if kind == MONTH and len(value) == 7:
                steps.append((kind, value))
            case _:
                raise ValueError(tr("Неверный разворот в адресе"))
    return tuple(steps)
