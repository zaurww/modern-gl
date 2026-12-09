"""«Карточка счёта»: the postings of an account, by its elements when asked."""

from __future__ import annotations

import json

from modern_gl.i18n import tr
from modern_gl.reporting import answers
from modern_gl.reporting.reports import SUBCONTO_KINDS
from modern_gl.web.answer import page
from modern_gl.web.view import View


def account_card(view: View, account: str, subconto: str = "") -> str:
    card = answers.account_card(
        view.conn,
        view.company_id,
        account,
        view.date_from,
        view.date_to,
        view.book,
        subconto_values(subconto),
    )
    return page(view, card=card)


def subconto_values(text: str) -> tuple[int | None, ...]:
    """The card's filter of the address: JSON [id or null, …] from the first position on."""
    try:
        items = json.loads(text or "[]")
    except json.JSONDecodeError:
        items = None
    if not isinstance(items, list) or len(items) > len(SUBCONTO_KINDS):
        raise ValueError(tr("Неверный отбор в адресе"))
    values: list[int | None] = []
    for item in items:
        match item:
            case bool():
                raise ValueError(tr("Неверный отбор в адресе"))
            case int() | None:
                values.append(item)
            case _:
                raise ValueError(tr("Неверный отбор в адресе"))
    return tuple(values)
