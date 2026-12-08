"""What the React pages read (D-new): `reporting.answers` and the page around, as JSON.
Words come translated (`tr`): the browser has no dictionary of its own."""

from __future__ import annotations

import json
from typing import Any

from modern_gl import i18n
from modern_gl.i18n import tr
from modern_gl.reporting import answers
from modern_gl.web.pages import View, book_names


def labels() -> dict[str, str]:
    return {
        "osv": tr("Оборотно-сальдовая ведомость"),
        "journal": tr("Журнал"),
        "allCompanies": tr("Все компании"),
        "failed": tr("Не удалось показать страницу"),
        "period": tr("Период"),
        "book": tr("Книга"),
        "account": tr("Счёт"),
        "opening": tr("Сальдо на начало"),
        "turnover": tr("Обороты"),
        "closing": tr("Сальдо на конец"),
        "debit": tr("Дт"),
        "credit": tr("Кт"),
        "total": tr("Итого"),
        "balanced": tr("Дебет и кредит сходятся  ✓"),
        "unbalanced": tr("Дебет и кредит не сходятся"),
        "nothing": tr("Нет данных"),
    }


def trial_balance(view: View) -> str:
    osv = answers.trial_balance(view.conn, view.company_id, view.date_from, view.date_to, view.book)
    books = [{"code": c, "name": n} for c, n in book_names().items()] if view.books else []
    return _json(
        {
            "language": i18n.language(),
            "company": view.company,
            "many": view.many,
            "period": view.period,
            "books": books,
            "labels": labels(),
            "rows": osv["rows"],
            "total": osv["total"],
        }
    )


def problem(message: str) -> str:
    return _json({"error": message, "labels": labels()})


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)
