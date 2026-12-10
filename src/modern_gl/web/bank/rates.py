"""«Курсы валют» in the browser: the company's currencies with their latest rate, the
Central Bank's rates (cbar.az) loaded for the days that lack one — a request a day, off
the reader, saying how far it is — and a rate typed by hand. The rules are
`application.currencies` and `Ledger`; here only JSON."""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from modern_gl.application.currencies import (
    days_needing_rates,
    days_to_load,
    latest_rates,
    list_currencies,
)
from modern_gl.application.ledger import Ledger
from modern_gl.domain.currency import format_rate, parse_rate
from modern_gl.domain.dates import ru_date
from modern_gl.i18n import tr
from modern_gl.infrastructure import cbar
from modern_gl.infrastructure.cbar import RatesUnavailableError
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.line import form_id

MAX_DAYS = 366  # a year at most: one request a day
Rates = dict[str, tuple[int, int]]
FETCH: Callable[[date], Rates] = cbar.fetch  # the tests put their own

_STEPS: dict[str, str] = {}  # how far the loading got, by company
_HELD = threading.Lock()


def progress(company: str) -> dict[str, Any]:
    with _HELD:
        return {"step": _STEPS.get(company, "")}


def _say(company: str, text: str) -> None:
    with _HELD:
        if text:
            _STEPS[company] = text
        else:
            _STEPS.pop(company, None)


def page(conn: Connection, company_id: int, date_from: str, date_to: str) -> dict[str, Any]:
    """The active currencies with the latest rate of each; `needed` — days an operation in
    a currency has no rate of its own for; `toLoad` — days of the page's period (up to
    today) the Central Bank is to be asked for."""
    latest = latest_rates(conn, company_id)
    today = date.today()
    first, last = date.fromisoformat(date_from), min(date.fromisoformat(date_to), today)
    shown = []
    for c in list_currencies(conn, company_id):
        if not c.active or c.code == "AZN":
            continue
        rate = latest.get(c.id)
        shown.append(
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "rate": "" if rate is None else format_rate(rate.rate, rate.nominal),
                "date": "" if rate is None else rate.rate_date,
                "source": ""
                if rate is None
                else tr("ЦБА (cbar.az)")
                if rate.source == "cbar"
                else tr("вручную"),
            }
        )
    to_load = days_to_load(conn, company_id, first, last) if first <= last else []
    return {
        "currencies": shown,
        "needed": len(days_needing_rates(conn, company_id, today.isoformat())),
        "toLoad": len(to_load),
        "today": today.isoformat(),
    }


def wanted(conn: Connection, company_id: int, data: Mapping[str, Any]) -> list[str]:
    """The days to ask the Central Bank for: `days` — the ones named (a statement's file
    lacks them), else those of `from`–`to` (up to today) that lack a rate."""
    named = data.get("days")
    if isinstance(named, list):
        try:
            days = sorted({date.fromisoformat(str(d)).isoformat() for d in named})  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
        except ValueError as e:
            raise ValueError(tr("Неверный период")) from e
    else:
        try:
            first = date.fromisoformat(str(data.get("from") or ""))
            last = min(date.fromisoformat(str(data.get("to") or "")), date.today())
        except ValueError as e:
            raise ValueError(tr("Неверный период")) from e
        if last < first:
            raise ValueError(tr("начало периода позже конца"))
        if (last - first).days >= MAX_DAYS:
            raise ValueError(tr("Слишком длинный период: не больше {n} дней", n=MAX_DAYS))
        days = days_to_load(conn, company_id, first, last)
    if len(days) > MAX_DAYS:
        raise ValueError(tr("Слишком длинный период: не больше {n} дней", n=MAX_DAYS))
    return days


def fetch(company: str, days: list[str]) -> dict[str, Rates]:
    """The rates of the days from cbar.az — no connection held meanwhile. A day the bank
    has no rates of is skipped; no connection — said at once, not tried every day."""
    got: dict[str, Rates] = {}
    try:
        for n, day in enumerate(days, 1):
            _say(company, tr("Курсы ЦБА: {n} из {total}", n=n, total=len(days)))
            try:
                got[day] = FETCH(date.fromisoformat(day))
            except RatesUnavailableError as e:
                if "cbar.az" in str(e):
                    raise ValueError(str(e)) from e
    finally:
        _say(company, "")
    return got


def write(ledger: Ledger, company_id: int, got: Mapping[str, Rates]) -> dict[str, Any]:
    """The rates fetched into the books (one `Ledger` scenario)."""
    done = ledger.import_rates_of_days(company_id, got) if got else 0
    said = (
        tr("Загружены курсы ЦБА за {n} дн.", n=done) if done else tr("ЦБА не дал курсов за эти дни")
    )
    return {"done": True, "loaded": done, "message": said}


def set_rate(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """`{currency, date, rate}`: a rate typed by hand (one `Ledger` scenario)."""
    currency = form_id(data.get("currency"))
    if currency is None:
        raise ValueError(tr("Выберите валюту"))
    try:
        day = date.fromisoformat(str(data.get("date") or ""))
    except ValueError as e:
        raise ValueError(tr("Неверная дата")) from e
    typed = str(data.get("rate") or "").strip()
    if not typed:
        raise ValueError(tr("Впишите курс"))
    ledger.set_rate(company_id, currency, day, parse_rate(typed))
    return {"done": True, "message": tr("Курс на {date} записан", date=ru_date(day.isoformat()))}
