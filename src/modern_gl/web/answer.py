"""The answer of every page the React pages read (D258): the figures of a section and the
page around them, as JSON. Words come translated (`tr`): the browser has no dictionary."""

from __future__ import annotations

import json
from typing import Any

from modern_gl import i18n
from modern_gl.i18n import tr
from modern_gl.web.bank import labels as bank
from modern_gl.web.view import View, book_names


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
        "expand": tr("Развернуть"),
        "collapse": tr("Свернуть"),
        "splitBy": tr("развернуть по…"),
        "wholeAccount": tr("Весь счёт"),
        "newDocument": tr("Новый документ"),
        "addDocument": tr("+ Документ"),
        "post": tr("Провести"),
        "copy": tr("Копировать"),
        "more": tr("Ещё"),
        "unpost": tr("Отменить проведение"),
        "delete": tr("Удалить"),
        "cancel": tr("Отмена"),
        "reason": tr("Причина"),
        "unpostAsk": tr("Отменить проведение документа №{n}?", n="{n}"),
        "deleteDraftAsk": tr("Удалить черновик №{n}?", n="{n}"),
        "deletePostedAsk": tr(
            "Удалить проведённый документ №{n}? Его проводки исчезнут из отчётов, "
            "а полная копия останется в журнале действий.",
            n="{n}",
        ),
        "saveDraft": tr("Сохранить черновик"),
        "subconto": tr("Субконто"),
        "quantity": tr("Кол-во"),
        "currency": tr("Валюта"),
        "inCurrency": tr("В валюте"),
        "rate": tr("Курс"),
        "invoice": tr("E-qaimə"),
        "invoiceNumber": tr("Номер «{name}»", name="{name}"),
        "addLine": tr("Добавить строку"),
        "removeLine": tr("Удалить строку"),
        "noMatches": tr("Ничего не найдено"),
        "addValue": tr("+ Добавить «{name}» в «{kind}»", name="{name}", kind="{kind}"),
        "draft": tr("Черновик"),
        "preview": tr("Проводки"),
        "previewHint": tr("F7 — проводки документа"),
        "willPost": tr("Проведётся  ✓"),
        "wontPost": tr("не проведётся"),
        "restored": tr("Восстановлен несохранённый ввод — Ctrl+Z вернёт сохранённое"),
        **bank.labels(),
        "leftOut": tr("Ещё {n} строк не показано — выберите период короче", n="{n}"),
    }


def page(view: View, **report: Any) -> str:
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
            "writable": view.writable,
            **report,
        }
    )


def problem(message: str, line: int | None = None, cell: str | None = None) -> str:
    """An error as JSON; `line` and `cell` — where in the form, when the rules say."""
    return _json({"error": message, "line": line, "cell": cell, "labels": labels()})


def as_json(data: dict[str, Any]) -> str:
    return _json(data)


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)
