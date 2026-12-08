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
        "card": tr("Карточка счёта"),
        "date": tr("Дата"),
        "number": tr("№"),
        "memo": tr("Содержание"),
        "corrAccount": tr("Корр. счёт"),
        "balance": tr("Сальдо"),
        "status": tr("Статус"),
        "sum": tr("Сумма"),
        "search": tr("Поиск"),
        "document": tr("Документ"),
        "debitFull": tr("Дебет"),
        "creditFull": tr("Кредит"),
        "leftOut": tr("Ещё {n} строк не показано — выберите период короче", n="{n}"),
    }


def _page(view: View, **report: Any) -> str:
    """A report with what every page shows around it."""
    books = [{"code": c, "name": n} for c, n in book_names().items()] if view.books else []
    return _json(
        {
            "language": i18n.language(),
            "company": view.company,
            "many": view.many,
            "period": view.period,
            "books": books,
            "labels": labels(),
            **report,
        }
    )


def trial_balance(view: View) -> str:
    osv = answers.trial_balance(view.conn, view.company_id, view.date_from, view.date_to, view.book)
    return _page(view, rows=osv["rows"], total=osv["total"])


def account_card(view: View, account: str) -> str:
    card = answers.account_card(
        view.conn, view.company_id, account, view.date_from, view.date_to, view.book
    )
    return _page(view, card=card)


def problem(message: str) -> str:
    return _json({"error": message, "labels": labels()})


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)


def journal(view: View) -> str:
    found = answers.documents(view.conn, view.company_id, view.date_from, view.date_to, view.search)
    return _page(view, documents=found["documents"], left_out=found["left_out"])


def document(view: View, number: int) -> str:
    return _page(view, document=answers.document(view.conn, view.company_id, number))
