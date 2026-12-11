"""«ƏDV depozit с портала» in the browser (D112, D115, D272): the deposit account's
operations read from the tax portal for a period, what each becomes — nothing written —
then the ones ticked loaded. The portal is signed in by the program's own window on this
computer, for this company's VÖEN only (D113, D273); the token never reaches the browser.
`application.bank` decides everything; here it is said as JSON.

Reading the portal takes a while (a page of operations at a time): it runs outside the reader
(`Write(alone=True)`), holding no connection, and says how far it got (`progress`) — the
page asks every second; what was read is kept a few minutes (`_READ`), so a tick and
«Провести» do not read the portal again (2026-12-10: the user could not tell whether the
load went on or stood)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from modern_gl.application.bank.deposit_commands import DepositImported
from modern_gl.application.bank.deposit_import import (
    DepositFetched,
    PortalLoad,
    fetch_deposit,
    next_to_load,
    portal_loads,
)
from modern_gl.application.bank.deposit_reconciliation import changed_since
from modern_gl.application.bank.deposit_review import known_before, review
from modern_gl.application.bank.deposit_words import (
    balance_text,
    loaded_text,
    preview_summary,
    summary,
)
from modern_gl.application.bank.imported import KNOWN, POSTED, ImportRow
from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.statement import place_balance
from modern_gl.application.bank.statements import bank_statements
from modern_gl.application.ledger import Ledger
from modern_gl.application.queries import document_numbers
from modern_gl.domain.dates import ru_date
from modern_gl.domain.money import format_minor
from modern_gl.domain.period_presets import portal_presets
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.infrastructure.etaxes import EtaxesClient, PortalError, TokenExpiredError
from modern_gl.infrastructure.etaxes import company_name as firm_name
from modern_gl.infrastructure.etaxes import company_tin as firm_tin
from modern_gl.web.bank import opening, reconciled, types
from modern_gl.web.bank.places import account_names, place_of
from modern_gl.web.bank.review import groups_json, kinds, totals
from modern_gl.web.bank.rows import rows_json
from modern_gl.web.shared.periods import presets
from modern_gl.web.shared.portal import any_firm, forget, kept_token, sign_in, signed_in


def deposit_place(conn: Connection, company_id: int, key: str) -> BankPlace:
    place = place_of(conn, company_id, key)
    if place.account_type != "vat_deposit":
        raise ValueError(tr("Это не депозитный счёт ƏDV"))
    return place


def page(
    conn: Connection,
    company_id: int,
    key: str,
    today: date,
    asked: Mapping[str, str] | None = None,
    where: Where | None = None,
) -> dict[str, Any]:
    """The page before loading: what was loaded before, the period to load — the one the
    account's page showed (`asked`: its address), up to today; none — from the day after
    the last one loaded up to today; nothing loaded yet — this month. `start`: the period
    came with «Загрузить с портала» of the account's page and is new — the page reads the
    portal at once, the button is not pressed twice; a period loaded already waits for the
    person (D115). `kept`: the portal was read a moment ago and not loaded (`where`) — the
    page that comes back shows that period as it was read, the portal is not read again."""
    place = deposit_place(conn, company_id, key)
    loads = portal_loads(conn, company_id, place)
    passed = _asked_period(asked or {}, today)
    kept = kept_period(where) if where else None
    if kept and passed in (None, kept):
        passed = None
        first, last = kept
    else:
        kept = None
        first, last = passed or _next_period(loads, today)
    text, again = loaded_text(loads, first, last)
    return {
        "account": {"key": key, "title": place.name},
        "period": {"from": first, "to": last},
        "presets": presets([(k, c, (a, min(b, today))) for k, c, (a, b) in portal_presets(today)]),
        "loaded": text,
        "again": again,
        "start": passed is not None and not again,
        "kept": kept is not None,
        "changes": changed_since(conn, company_id, place),
    }


def _asked_period(asked: Mapping[str, str], today: date) -> tuple[str, str] | None:
    """The period the account's page passed on, its end no later than today."""
    try:
        first = date.fromisoformat(asked.get("from", ""))
        last = min(date.fromisoformat(asked.get("to", "")), today)
    except ValueError:
        return None
    return (first.isoformat(), last.isoformat()) if first <= last else None


def _next_period(loads: list[PortalLoad], today: date) -> tuple[str, str]:
    start = next_to_load(loads)
    first = start if start and start <= today.isoformat() else today.replace(day=1).isoformat()
    return first, today.isoformat()


def _period(data: Mapping[str, Any], today: date) -> tuple[date, date]:
    try:
        first = date.fromisoformat(str(data.get("from") or ""))
        last = min(date.fromisoformat(str(data.get("to") or "")), today)
    except ValueError as e:
        raise ValueError(tr("Неверный период")) from e
    if last < first:
        raise ValueError(tr("начало периода позже конца"))
    return first, last


Where = tuple[str, str]  # the company (its file's name), the account's key

_STEPS: dict[Where, str] = {}  # what the reading of the portal does now, by company and account
_READ: dict[Where, tuple[tuple[str, str], DepositFetched, float]] = {}  # the last read
_HELD = threading.Lock()  # both: held a moment only
KEEP_READ = 10 * 60  # seconds: as long as the portal's token lives


def say(where: Where, text: str) -> None:
    """How far the reading of the portal got; '' — done."""
    with _HELD:
        if text:
            _STEPS[where] = text
        else:
            _STEPS.pop(where, None)


def progress(where: Where) -> dict[str, Any]:
    """What the page shows while it waits."""
    with _HELD:
        return {"step": _STEPS.get(where, "")}


def read_portal(
    where: Where, tin: str, data: Mapping[str, Any], today: date, again: bool
) -> DepositFetched:
    """The portal's operations of the period by the token kept for this company's VÖEN
    (D113): the page signed in just before (`signin`), nothing here waits for the portal's
    window. `again` — read anew; else the period read a moment ago is taken as it was."""
    first, last = _period(data, today)
    period = (first.isoformat(), last.isoformat())
    with _HELD:
        kept = _READ.get(where)
    if not again and kept and kept[0] == period and time.monotonic() - kept[2] < KEEP_READ:
        return kept[1]
    token = kept_token(tin)
    try:
        fetched = fetch_deposit(
            EtaxesClient(token), first, today, tin, lambda text: say(where, text), last
        )
    except TokenExpiredError as e:
        forget(tin)
        raise ValueError(
            tr("Портал не принял вход — нажмите ещё раз, откроется окно портала")
        ) from e
    except PortalError as e:
        raise ValueError(str(e)) from e
    finally:
        say(where, "")
    with _HELD:
        _READ[where] = (period, fetched, time.monotonic())
    return fetched


def kept_period(where: Where) -> tuple[str, str] | None:
    """The period read from the portal a moment ago and still kept (`KEEP_READ`)."""
    with _HELD:
        kept = _READ.get(where)
    return kept[0] if kept and time.monotonic() - kept[2] < KEEP_READ else None


def forget_read(where: Where) -> None:
    """The books changed by what was read: the next check reads the portal anew."""
    with _HELD:
        _READ.pop(where, None)


def signin(tin: str | None, company: str) -> dict[str, Any]:
    """The portal signed in for the company (D273), the program's window on this computer
    when no token lives — minutes, maybe: called outside the reader (`Write(alone=True)`),
    with no connection open. A company whose VÖEN is not known: the window for any firm,
    then the question whether the firm chosen there is this company (as the program asks,
    D113)."""
    if tin:
        sign_in(tin)
        return {"done": True}
    token = any_firm()
    question = tr(
        "Портал открыт для «{name}» · VÖEN {tin}.\n\nЭто компания «{company}»? VÖEN "
        "запомнится, и данные другой фирмы в неё уже не загрузятся.",
        name=firm_name(token) or "—",
        tin=firm_tin(token),
        company=company,
    )
    return {"ask": question, "askTin": firm_tin(token)}


def bind(ledger: Ledger, company_id: int, data: Mapping[str, Any]) -> dict[str, Any]:
    """«Да»: the firm signed in on the portal is this company — its VÖEN remembered (D113).
    Only a firm signed in now: the page cannot name any VÖEN it likes."""
    tin = str(data.get("tin") or "")
    if not signed_in(tin):
        raise ValueError(tr("Вход на портал устарел — нажмите ещё раз, откроется окно портала"))
    ledger.set_company_tax_id(company_id, tin)
    return {"done": True}


def check(
    ledger: Ledger,
    company_id: int,
    key: str,
    data: Mapping[str, Any],
    today: date,
    fetched: DepositFetched,
) -> dict[str, Any]:
    """What loading the period would do, nothing written; `take` — the references ticked
    (None — all): the balances are said as they will be. The portal read before
    (`read_portal`)."""
    place = deposit_place(ledger.conn, company_id, key)
    period = (fetched.date_from, fetched.date_to)
    seen = ledger.bank.preview_vat_deposit(
        company_id,
        place,
        fetched.operations,
        fetched.balance,
        period,
        _accounts(data),
        _kinds(data),
    )
    take = data.get("take")
    ticked = [r for r in seen.rows if take is None or r.op.reference in take]
    books = _books(ledger, company_id, place, today)
    after = books + sum(r.op.net for r in ticked if r.state == POSTED)
    can_write = any(r.state != KNOWN for r in seen.rows)
    groups = review(seen.rows, known_before(ledger.conn, company_id, place))
    own = types.company_types(ledger, company_id)
    return {
        **_answer(ledger, company_id, place, fetched, seen.rows, ticked, today, after, {}),
        **_start(ledger.conn, company_id, place, fetched, after),
        "summary": totals(seen.rows, groups, seen.known) if can_write else preview_summary(seen),
        "groups": groups_json(groups, account_names(ledger.conn, company_id)),
        "kinds": kinds(own),
        "canWrite": can_write,
        # nothing left to load: how the period agrees with the portal (D118)
        "reconciliation": None
        if can_write
        else reconciled.seen(ledger.conn, company_id, place, fetched),
    }


def _start(
    conn: Connection, company_id: int, place: BankPlace, fetched: DepositFetched, after: int
) -> dict[str, Any]:
    """An account the books have nothing on: what it lacks after the load is what the
    portal had at the start — not a difference, the opening balance it will offer."""
    start = fetched.balance - sum(op.net for op in fetched.operations if op.done)
    if not start or fetched.balance - after != start or bank_statements(conn, company_id, place):
        return {}
    text = tr(
        "На начало {date} на портале было {amount} ₼ — начальный остаток. Программа "
        "предложит ввести его сразу после проведения.",
        date=ru_date(fetched.date_from),
        amount=format_minor(start),
    )
    return {"balances": text, "differs": False}


def load(
    ledger: Ledger,
    company_id: int,
    key: str,
    data: Mapping[str, Any],
    today: date,
    fetched: DepositFetched,
    step: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    """The operations ticked into the books: posted, or all of them drafts (`post`);
    `step` — how many are being written, said to the page meanwhile."""
    place = deposit_place(ledger.conn, company_id, key)
    take = data.get("take")
    count = len(fetched.operations) if take is None else len(take)
    step(tr("Записываю в книгу операций: {n}…", n=count))
    done = ledger.bank.import_vat_deposit(
        company_id,
        place,
        fetched.operations,
        fetched.balance,
        (fetched.date_from, fetched.date_to),
        take=None if take is None else {str(t) for t in take},
        post=bool(data.get("post", True)),
        accounts=_accounts(data),
        kinds=_kinds(data),
        confirmed=_confirmed(data),
    )
    ids = (r.document_id for r in done.rows if r.document_id)
    numbers = document_numbers(ledger.conn, company_id, ids)
    answer = _answer(ledger, company_id, place, fetched, done.rows, done.rows, today, None, numbers)
    opening = _opening(ledger, company_id, place, fetched, today)
    waits = _waits(done)
    for said in (answer, opening):
        if said and said["differs"] and waits:
            said["balances"] += " " + waits
    return {
        **answer,
        "opening": opening,
        "summary": summary(done),
        "canWrite": False,
        "written": True,
        "reconciliation": reconciled.seen(ledger.conn, company_id, place, fetched),
    }


def _waits(done: DepositImported) -> str:
    """The drafts of the load, in words: they do not move the balance — the books differ
    from the portal by them until a person answers (D292)."""
    if not done.drafts:
        return ""
    return tr(
        "Не проведено операций: {n} — ответьте на них в выписке: пока они черновики, "
        "остаток с порталом не сойдётся.",
        n=len(done.drafts),
    )


def _opening(
    ledger: Ledger, company_id: int, place: BankPlace, fetched: DepositFetched, today: date
) -> dict[str, Any] | None:
    """The opening balance to take, and how the books agree with the portal once taken."""
    offered = opening.offer(ledger.conn, company_id, place)
    if offered is None:
        return None
    books = _books(ledger, company_id, place, today) + offered.pop("minor")
    text, differs = balance_text(books, fetched.balance, None)
    return {**offered, "balances": text, "differs": differs}


def _confirmed(data: Mapping[str, Any]) -> list[str]:
    """The doubts the person answered on the page (the groups' keys, D290)."""
    said = data.get("confirmed") or []
    return [str(key) for key in said] if isinstance(said, list) else []


def _accounts(data: Mapping[str, Any]) -> dict[str, int]:
    """The accounts the user chose on the page: the counterparty (`party` of a row) → the
    GL account."""
    chosen = data.get("accounts") or {}
    if not isinstance(chosen, dict):
        raise ValueError(tr("Неверный выбор счетов"))
    try:
        return {str(party): int(account) for party, account in chosen.items()}
    except (TypeError, ValueError) as e:
        raise ValueError(tr("Неверный выбор счетов")) from e


def _kinds(data: Mapping[str, Any]) -> dict[str, str | int]:
    """What the user said a counterparty's operations are: `party` of a row → the kind
    (the core refuses one the deposit has not)."""
    said = data.get("kinds") or {}
    if not isinstance(said, dict):
        raise ValueError(tr("Неверный тип операции"))
    return {str(party): types.said(kind) for party, kind in said.items()}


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
        "rows": rows_json(
            rows,
            ticked,
            after is None,
            numbers,
            account_names(ledger.conn, company_id),
            deposit=True,
        ),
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
