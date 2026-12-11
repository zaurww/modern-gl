"""The answer of every page the React pages read (D258): the figures of a section and the
page around them, as JSON. Words come translated (`tr`): the browser has no dictionary."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from modern_gl import i18n
from modern_gl.domain.period_presets import report_presets
from modern_gl.i18n import tr
from modern_gl.web import sections
from modern_gl.web.shared.periods import calendar, presets
from modern_gl.web.view import View, book_names


def labels() -> dict[str, str]:
    """The words of the frame of every page — the sidebar, the period, the columns most
    reports have — and of every section (`sections.labels`)."""
    return {**_frame_labels(), **sections.labels()}


def _frame_labels() -> dict[str, str]:
    return {
        "allCompanies": tr("Все компании"),
        "settings": tr("Настройки"),
        "failed": tr("Не удалось показать страницу"),
        "period": tr("Период"),
        "book": tr("Книга"),
        "account": tr("Счёт"),
        "debit": tr("Дт"),
        "credit": tr("Кт"),
        "opening": tr("Сальдо на начало"),
        "closing": tr("Сальдо на конец"),
        "nothing": tr("Нет данных"),
        "date": tr("Дата"),
        "number": tr("№"),
        "memo": tr("Содержание"),
        "sum": tr("Сумма"),
        "cancel": tr("Отмена"),
        "save": tr("Сохранить"),
        "leftOut": tr("Ещё {n} строк не показано — выберите период короче", n="{n}"),
        # the period window (D105)
        "choosePeriod": tr("Выбрать период"),
        "previousPeriod": tr("Предыдущий период  ↑"),
        "nextPeriod": tr("Следующий период  ↓"),
        "previousYear": tr("Прошлый год"),
        "nextYear": tr("Следующий год"),
        "wholeYear": tr("Весь год"),
        "quarterShort": tr("{n} кв", n="{n}"),
        "quarterLong": tr("{n} квартал {year}", n="{n}", year="{year}"),
        "dateFrom": tr("С"),
        "dateTo": tr("по"),
        "ready": tr("Готово"),
        "extendMonth": tr("Shift+щелчок — от начала периода до этого месяца"),
    }


def page(view: View, report: dict[str, Any]) -> str:
    """A section's answer with what every page shows around it."""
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
            "nav": sections.nav(view.stock_only),
            "presets": presets(report_presets(date.today())),
            "calendar": calendar(),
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
