"""«Банк» in the browser, reading (D78, D268): the bank accounts by group, the
statements of one, a statement with its lines — `application.bank` read, nothing decided
here. An account is known in the address by its key: the GL account and the element of the
bank account directory, "21-41" ("21" — an account without the directory)."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank import bank_accounts, bank_places, bank_statements
from modern_gl.application.bank.accounts import ACCOUNT_KINDS, BankAccount
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.statement import StatementLine, statement
from modern_gl.application.bank.statements import BankStatement
from modern_gl.application.bank.words import checks_text, checks_tone, status_text, status_tone
from modern_gl.domain.errors import NotFoundError
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.answer import page
from modern_gl.web.view import View


def _plain(minor: int) -> str:
    return format_minor(minor).replace(" ", "")


def key_of(place: BankPlace) -> str:
    return (
        str(place.account_id) if place.value_id is None else f"{place.account_id}-{place.value_id}"
    )


def place_of(conn: Connection, company_id: int, key: str) -> BankPlace:
    """The bank account of an address's key; NotFoundError — none."""
    found = next((p for p in bank_places(conn, company_id) if key_of(p) == key), None)
    if found is None:
        raise NotFoundError(tr("Такого банковского счёта нет"))
    return found


def accounts(conn: Connection, company_id: int, day: str) -> dict[str, Any]:
    """The list of the bank accounts on the day: by group, closed ones at the end of theirs."""
    found = bank_accounts(conn, company_id, day)
    groups = []
    for kind, name in ACCOUNT_KINDS:
        mine = sorted((a for a in found if a.kind == kind), key=lambda a: a.closed)
        if mine:
            groups.append({"kind": kind, "name": tr(name), "accounts": [_account(a) for a in mine]})
    return {"groups": groups}


def _account(a: BankAccount) -> dict[str, Any]:
    return {
        "key": key_of(a.place),
        "title": a.title,
        "code": a.place.account_code,
        "currency": a.place.currency,
        "balance": _plain(a.balance),
        "last": a.last_statement,
        "unchecked": a.unchecked,
        "differences": a.differences,
        "closed": a.closed,
        "cash": a.place.is_cash,
        "checks": checks_text(a),  # how far it agrees with the bank, in words
        "tone": checks_tone(a),
    }


def statements(
    conn: Connection, company_id: int, key: str, date_from: str, date_to: str
) -> dict[str, Any]:
    """The statements of one account in the period, newest first."""
    place = place_of(conn, company_id, key)
    rows = [
        s
        for s in bank_statements(conn, company_id, place)
        if s.date_to >= date_from and s.date_from <= date_to
    ]
    return {"account": _place(place), "statements": [_statement(s) for s in reversed(rows)]}


def _place(place: BankPlace) -> dict[str, Any]:
    return {
        "key": key_of(place),
        "title": place.name,
        "code": place.account_code,
        "currency": place.currency,
        "cash": place.is_cash,
    }


def _statement(s: BankStatement) -> dict[str, Any]:
    return {
        "from": s.date_from,
        "to": s.date_to,
        "opening": _plain(s.opening),
        "in": _plain(s.money_in),
        "out": _plain(s.money_out),
        "closing": _plain(s.closing),
        "lines": s.lines,
        "drafts": s.drafts,
        "bank_closing": None if s.bank_closing is None else _plain(s.bank_closing),
        "difference": None if s.difference is None else _plain(s.difference),
        "status": s.status,
        "removed": s.removed,
        "words": status_text(s),
        "tone": status_tone(s),
    }


def one_statement(
    conn: Connection, company_id: int, key: str, date_from: str, date_to: str
) -> dict[str, Any]:
    """A statement — a day or a period — with its lines and the running balance; what the
    bank said of it, when there is such a statement."""
    place = place_of(conn, company_id, key)
    read = statement(conn, company_id, place, date_from, date_to, removed=True)
    every = bank_statements(conn, company_id, place, (date_from, date_to))
    at = next(
        (i for i, s in enumerate(every) if (s.date_from, s.date_to) == (date_from, date_to)), None
    )
    shown = _statement(every[at]) if at is not None else {}
    before = every[at - 1] if at else None
    after = every[at + 1] if at is not None and at + 1 < len(every) else None
    return {
        "account": _place(place),
        "statement": {
            **shown,
            "from": date_from,
            "to": date_to,
            "opening": _plain(read.opening),
            "closing": _plain(read.closing),
            "lines": [_line(x) for x in read.lines],
        },
        # the statements beside it (Alt+← / Alt+→): their periods, None — none
        "before": None if before is None else {"from": before.date_from, "to": before.date_to},
        "after": None if after is None else {"from": after.date_from, "to": after.date_to},
    }


def _line(x: StatementLine) -> dict[str, Any]:
    return {
        "number": x.number if x.removal_id is None else None,
        "date": x.doc_date,
        "memo": x.memo,
        "status": x.status,
        "in": _plain(x.money_in),
        "out": _plain(x.money_out),
        "balance": None if x.balance is None else _plain(x.balance),
        "counterparty": x.counterparty,
        "corr": x.corr,
        "checked": x.checked,
        "note": x.note,
        "duplicate": x.duplicate,
    }


def accounts_page(view: View) -> str:
    """«Банк»: the bank accounts by group, balances at the end of the period."""
    return page(view, **accounts(view.conn, view.company_id, view.date_to))


def statements_page(view: View, key: str) -> str:
    """The statements of one bank account in the period."""
    return page(view, **statements(view.conn, view.company_id, key, *_dates(view)))


def statement_page(view: View, key: str) -> str:
    """One statement (`?from=…&to=…`) with its lines."""
    return page(view, **one_statement(view.conn, view.company_id, key, *_dates(view)))


def _dates(view: View) -> tuple[str, str]:
    return view.date_from, view.date_to
