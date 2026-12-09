"""«ƏDV depozit с портала» in the browser (D112, D115, D272): the deposit account's
operations read from the tax portal for a period, what each becomes — nothing written —
then the ones ticked loaded. The browser signs in as always (the portal's page in
Chrome, ASAN İmza) and the user's etaxes-ext extension hands the page the portal's token;
the token is taken only for this company's VÖEN (D113). `application.bank` decides
everything; here it is said as JSON."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from modern_gl.application.bank.deposit_import import (
    DepositFetched,
    fetch_deposit,
    next_to_load,
    portal_loads,
)
from modern_gl.application.bank.deposit_reconciliation import changed_since
from modern_gl.application.bank.deposit_words import (
    balance_text,
    loaded_text,
    preview_summary,
    summary,
)
from modern_gl.application.bank.imported import KNOWN, POSTED, ImportRow
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import company_tax_id, document_numbers
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.infrastructure.etaxes import (
    EtaxesClient,
    PortalError,
    company_name,
    company_tin,
    token_alive,
)
from modern_gl.web.bank.places import place_of
from modern_gl.web.bank.rows import rows_json


def deposit_place(conn: Connection, company_id: int, key: str) -> BankPlace:
    place = place_of(conn, company_id, key)
    if place.account_type != "vat_deposit":
        raise ValueError(tr("Это не депозитный счёт ƏDV"))
    return place


def page(conn: Connection, company_id: int, key: str, today: date) -> dict[str, Any]:
    """The page before loading: what was loaded before, the period to load next — from
    the day after the last one loaded up to today; nothing loaded yet — this month."""
    place = deposit_place(conn, company_id, key)
    loads = portal_loads(conn, company_id, place)
    start = next_to_load(loads)
    first = start if start and start <= today.isoformat() else today.replace(day=1).isoformat()
    text, again = loaded_text(loads, first, today.isoformat())
    return {
        "account": {"key": key, "title": place.name},
        "tin": company_tax_id(conn, company_id) or "",
        "period": {"from": first, "to": today.isoformat()},
        "loaded": text,
        "again": again,
        "changes": changed_since(conn, company_id, place),
    }


def _period(data: Mapping[str, Any], today: date) -> tuple[date, date]:
    try:
        first = date.fromisoformat(str(data.get("from") or ""))
        last = min(date.fromisoformat(str(data.get("to") or "")), today)
    except ValueError as e:
        raise ValueError(tr("Неверный период")) from e
    if last < first:
        raise ValueError(tr("начало периода позже конца"))
    return first, last


def _client(conn: Connection, company_id: int, token: str) -> tuple[EtaxesClient, str]:
    """The portal signed in for this company, not another (D113)."""
    if not token:
        raise ValueError(
            tr(
                "Нет входа на портал: откройте new.e-taxes.gov.az в Chrome, войдите (ASAN "
                "İmza) и выберите компанию; нужно расширение E-Taxes Reporter"
            )
        )
    if not token_alive(token):
        raise ValueError(tr("Вход на портал устарел — обновите страницу портала в Chrome"))
    own, tin = company_tax_id(conn, company_id), company_tin(token)
    if not own:
        raise ValueError(tr("У компании не указан VÖEN — укажите его в настройках компании"))
    if tin != own:
        raise ValueError(
            tr(
                "Портал открыт для «{name}» · VÖEN {tin}, а у этой компании VÖEN {own}. "
                "Выберите на портале нужную фирму.",
                name=company_name(token) or "—",
                tin=tin or "—",
                own=own,
            )
        )
    return EtaxesClient(token), tin


def _fetch(
    conn: Connection, company_id: int, data: Mapping[str, Any], today: date
) -> DepositFetched:
    first, last = _period(data, today)
    client, tin = _client(conn, company_id, str(data.get("token") or ""))
    try:
        return fetch_deposit(client, first, today, tin, lambda _: None, last)
    except PortalError as e:
        raise ValueError(str(e)) from e


def check(
    ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any], today: date
) -> dict[str, Any]:
    """What loading the period would do, nothing written; `take` — the references ticked
    (None — all): the balances are said as they will be."""
    place = deposit_place(ledger.conn, company_id, key)
    fetched = _fetch(ledger.conn, company_id, data, today)
    period = (fetched.date_from, fetched.date_to)
    seen = ledger.bank.preview_vat_deposit(
        company_id, place, fetched.operations, fetched.balance, period
    )
    take = data.get("take")
    ticked = [r for r in seen.rows if take is None or r.op.reference in take]
    after = _books(ledger, company_id, place, today) + sum(
        r.op.net for r in ticked if r.state == POSTED
    )
    return {
        **_answer(ledger, company_id, place, fetched, seen.rows, ticked, today, after, {}),
        "summary": preview_summary(seen),
        "canWrite": any(r.state != KNOWN for r in seen.rows),
    }


def load(
    ledger: Ledger, company_id: int, key: str, data: Mapping[str, Any], today: date
) -> dict[str, Any]:
    """The operations ticked into the books: posted, or all of them drafts (`post`)."""
    place = deposit_place(ledger.conn, company_id, key)
    fetched = _fetch(ledger.conn, company_id, data, today)
    take = data.get("take")
    done = ledger.bank.import_vat_deposit(
        company_id,
        place,
        fetched.operations,
        fetched.balance,
        (fetched.date_from, fetched.date_to),
        take=None if take is None else {str(t) for t in take},
        post=bool(data.get("post", True)),
    )
    ids = (r.document_id for r in done.rows if r.document_id)
    numbers = document_numbers(ledger.conn, company_id, ids)
    return {
        **_answer(ledger, company_id, place, fetched, done.rows, done.rows, today, None, numbers),
        "summary": summary(done),
        "canWrite": False,
        "written": True,
    }


def _books(ledger: Ledger, company_id: int, place: BankPlace, today: date) -> int:
    return place_balance(ledger.conn, company_id, place, today.isoformat())


def _answer(  # noqa: PLR0913 what one answer of the page says
    ledger: Ledger,
    company_id: int,
    place: BankPlace,
    fetched: DepositFetched,
    rows: list[ImportRow],
    ticked: list[ImportRow],
    today: date,
    after: int | None,
    numbers: Mapping[int, int],
) -> dict[str, Any]:
    books = _books(ledger, company_id, place, today)
    text, differs = balance_text(books, fetched.balance, after)
    loads = portal_loads(ledger.conn, company_id, place)
    loaded, _ = loaded_text(loads, fetched.date_from, fetched.date_to, asked=after is not None)
    return {
        "rows": rows_json(rows, ticked, after is None, numbers),
        "balances": text,
        "differs": differs,
        "loaded": loaded,
        "changes": changed_since(
            ledger.conn,
            company_id,
            place,
            fetched.operations,
            fetched.balance,
            fetched.date_from,
        ),
    }
