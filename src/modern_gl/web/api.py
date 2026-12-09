"""What the React pages read (D258): `reporting.answers` and the page around, as JSON.
Words come translated (`tr`): the browser has no dictionary of its own."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

from modern_gl import i18n
from modern_gl.application.catalog import Catalog
from modern_gl.i18n import tr
from modern_gl.reporting import answers
from modern_gl.reporting.reports import CORR, MONTH, SUBCONTO_KINDS, Step
from modern_gl.web import bank, entry, entry_invoices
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
        "bank": tr("Банк и касса"),
        "lastStatement": tr("Последняя выписка"),
        "withBank": tr("Сверка с банком"),
        "remainder": tr("Остаток"),
        "statement": tr("Выписка"),
        "atStart": tr("На начало"),
        "moneyIn": tr("Приход"),
        "moneyOut": tr("Расход"),
        "atEnd": tr("На конец"),
        "lines": tr("Строк"),
        "counterparty": tr("Контрагент"),
        "purpose": tr("Назначение"),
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
            "writable": view.writable,
            **report,
        }
    )


def trial_balance(view: View) -> str:
    osv = answers.trial_balance(view.conn, view.company_id, view.date_from, view.date_to, view.book)
    cat = Catalog(view.conn, view.company_id)
    for row in osv["rows"]:  # what an account row opens by (D190)
        row["kinds"] = answers.split_kinds(cat, row["code"], view.date_from, view.date_to)
    return _page(view, rows=osv["rows"], total=osv["total"])


def osv_split(view: View, query: dict[str, str]) -> str:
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
    return _json(split)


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
    return _page(view, card=card)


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


def problem(message: str, line: int | None = None, cell: str | None = None) -> str:
    """An error as JSON; `line` and `cell` — where in the form, when the rules say."""
    return _json({"error": message, "line": line, "cell": cell, "labels": labels()})


def as_json(data: dict[str, Any]) -> str:
    return _json(data)


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)


def bank_accounts(view: View) -> str:
    """«Банк»: the bank accounts by group, balances at the end of the period."""
    return _page(view, **bank.accounts(view.conn, view.company_id, view.date_to))


def bank_statements(view: View, key: str) -> str:
    """The statements of one bank account in the period."""
    return _page(view, **bank.statements(view.conn, view.company_id, key, *_dates(view)))


def bank_statement(view: View, key: str) -> str:
    """One statement (`?from=…&to=…`) with its lines."""
    return _page(view, **bank.one_statement(view.conn, view.company_id, key, *_dates(view)))


def _dates(view: View) -> tuple[str, str]:
    return view.date_from, view.date_to


def journal(view: View) -> str:
    found = answers.documents(view.conn, view.company_id, view.date_from, view.date_to, view.search)
    return _page(view, documents=found["documents"], left_out=found["left_out"])


def document(view: View, number: int) -> str:
    doc = answers.document(view.conn, view.company_id, number)
    cat = Catalog(view.conn, view.company_id)
    form = entry.draft_form(cat, number) if view.writable else None
    none = {"copy": False, "unpost": False, "delete": False}
    actions = entry.actions(cat, entry.load(cat, number)) if view.writable else none
    return _page(view, document=doc, form=form, actions=actions)


def new_document(view: View, query: dict[str, str]) -> str:
    """The form of a new document of the journal: today, one empty line — or (`?copy=<n>`)
    the lines of document №n."""
    copy = query.get("copy", "")
    if copy.isdecimal():
        return _page(view, form=entry.copy_form(Catalog(view.conn, view.company_id), int(copy)))
    return _page(
        view, form={"number": None, "date": date.today().isoformat(), "memo": "", "lines": []}
    )


def choices(view: View, query: dict[str, str]) -> str:
    """What a cell of the form offers for the text typed: accounts, or the elements of a
    directory (a contract — of the chosen counterparty)."""
    cat = Catalog(view.conn, view.company_id)
    text = query.get("q", "")
    if query.get("what") == "account":
        return _json({"items": entry.account_choices(cat, text)})
    if query.get("what") == "invoice":
        return _json({"items": _invoice_choices(cat, query)})
    if query.get("what") == "currency":
        return _json({"items": entry.currency_choices(cat, text)})
    kind, owner = query.get("kind", ""), query.get("owner", "")
    account, pos = query.get("account", ""), query.get("pos", "")
    if not kind.isdecimal() or not all(x.isdecimal() for x in (owner, account, pos) if x):
        raise ValueError(tr("Неверный запрос списка"))
    recent = entry.recent_values(cat, int(account), int(pos)) if account and pos else []
    found = entry.value_choices(cat, int(kind), int(owner) if owner else None, text, recent)
    return _json({"items": found})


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
    return entry_invoices.invoice_choices(cat, side, int(account), values, day, query.get("q", ""))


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
        or len(values) > entry.POSITIONS
        or not all(v is None or type(v) is int for v in values)
    ):
        raise ValueError(tr("Неверный запрос списка"))
    return _json(entry.last_line(Catalog(view.conn, view.company_id), side, int(account), values))
