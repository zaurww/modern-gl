"""«Банк» in the browser, reading (D78, D268): the bank accounts by group, the
statements of one, a statement with its lines — `application.bank` read, nothing decided
here. An account is known in the address by its key: the GL account and the element of the
bank account directory, "21-41" ("21" — an account without the directory)."""

from __future__ import annotations

from datetime import date
from typing import Any

from modern_gl.application.bank import bank_accounts, bank_statements
from modern_gl.application.bank.accounts import ACCOUNT_KINDS, BankAccount
from modern_gl.application.bank.deposit_import import DepositFetched
from modern_gl.application.bank.deposit_words import KIND_WORDS
from modern_gl.application.bank.draft_answers import DraftAnswer, draft_answers
from modern_gl.application.bank.file_review import KIND_WORDS as FILE_WORDS
from modern_gl.application.bank.operation_types import (
    OperationType,
    operation_types,
    typed_documents,
)
from modern_gl.application.bank.operations import KIND_NAMES, TRANSFER
from modern_gl.application.bank.places import BankPlace, bank_places
from modern_gl.application.bank.statement import StatementLine, statement
from modern_gl.application.bank.statements import BankStatement
from modern_gl.application.bank.waiting import draft_causes
from modern_gl.application.bank.words import (
    answer_text,
    checks_text,
    checks_tone,
    same_gap,
    status_text,
    status_tone,
)
from modern_gl.application.catalog import Catalog
from modern_gl.application.conversion.facts import exchange_facts
from modern_gl.application.queries import company_name, company_tax_id
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank import (
    advances,
    closing,
    details,
    edit,
    exchange,
    file,
    folders,
    line,
    marked,
    new,
    opening,
    portal,
    rates,
    reconciled,
    split,
    types,
    waiting,
)
from modern_gl.web.bank.places import key_of, place_of
from modern_gl.web.bank.review import statement_kinds
from modern_gl.web.bank.types import OWN
from modern_gl.web.sections import Answer, Asked, Sent
from modern_gl.web.shared.money import plain
from modern_gl.web.view import View, iso_date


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
        "currency": a.place.currency,
        "balance": plain(a.balance),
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
    portal = place.account_type == "vat_deposit"
    every = bank_statements(conn, company_id, place)
    rows, shown = [], []
    for before, s in zip([None, *every], every, strict=False):
        if s.date_to < date_from or s.date_from > date_to:
            continue
        row = _statement(s, portal)
        if same_gap(s, before) and shown:  # the first one shown says it whatever was before
            row |= {"words": tr("та же разница"), "tone": None}
        shown.append(row)
        if s.is_opening:  # what was there, not money that came: no turnover of the period
            row |= {"opening": plain(0), "in": plain(0), "out": plain(0)}
        else:
            rows.append(s)
    drafts = sum(s.drafts for s in rows)
    return {
        "account": _place(place),
        "statements": shown[::-1],
        "total": {
            "in": plain(sum(s.money_in for s in rows)),
            "out": plain(sum(s.money_out for s in rows)),
            "lines": sum(s.lines for s in rows),
            "drafts": drafts,
        },
        **waiting.notes(conn, company_id, place, drafts, (date_from, date_to)),
    }


def _place(place: BankPlace) -> dict[str, Any]:
    return {
        "key": key_of(place),
        "title": place.name,
        "currency": place.currency,
        "cash": place.is_cash,
        "deposit": place.account_type == "vat_deposit",  # loaded from the portal (D272)
    }


def _statement(s: BankStatement, portal: bool = False) -> dict[str, Any]:
    tone = status_tone(s)
    return {
        "from": s.date_from,
        "to": s.date_to,
        "opening": plain(s.opening),
        "in": plain(s.money_in),
        "out": plain(s.money_out),
        "closing": plain(s.closing),
        "lines": s.lines,
        "drafts": s.drafts,
        "bank_closing": None if s.bank_closing is None else plain(s.bank_closing),
        "difference": None if s.difference is None else plain(s.difference),
        "status": s.status,
        "removed": s.removed,
        "words": status_text(s, portal),
        # agreed — done, and what is done is quiet: colour is for a day that differs
        "tone": "done" if tone == "green" else tone,
    }


def one_statement(
    conn: Connection,
    company_id: int,
    key: str,
    date_from: str,
    date_to: str,
    *,
    answers: bool = False,
) -> dict[str, Any]:
    """A statement — a day or a period — with its lines and the running balance; what the
    bank said of it, when there is such a statement. `answers` — a draft says what a
    person can answer it with (the page may write)."""
    place = place_of(conn, company_id, key)
    read = statement(conn, company_id, place, date_from, date_to, removed=True)
    drafts = [x.document_id for x in read.lines if x.status == "draft"]
    answer = draft_answers(conn, company_id, drafts) if answers and drafts else {}
    every = bank_statements(conn, company_id, place, (date_from, date_to))
    at = next(
        (i for i, s in enumerate(every) if (s.date_from, s.date_to) == (date_from, date_to)), None
    )
    shown = _statement(every[at], place.account_type == "vat_deposit") if at is not None else {}
    names = {a.code: a.name for a in Catalog(conn, company_id).accounts.values() if a.code}
    deposit = place.account_type == "vat_deposit"
    own = {t.id: t for t in operation_types(conn, company_id)}
    typed = typed_documents(conn, company_id, [x.document_id for x in read.lines if x.kind])
    converted = [x.document_id for x in read.lines if x.kind == "conversion"]
    exchanges = exchange_facts(conn, company_id, converted)
    places = bank_places(conn, company_id) if exchanges else []
    kinds = {doc: own[t] for doc, t in typed.items() if t in own}
    causes = draft_causes(conn, company_id, place, date_from, date_to)
    before = every[at - 1] if at else None
    after = every[at + 1] if at is not None and at + 1 < len(every) else None
    return {
        "account": _place(place),
        "statement": {
            **shown,
            "from": date_from,
            "to": date_to,
            "opening": plain(read.opening),
            "closing": plain(read.closing),
            "lines": [
                _line(x, answer.get(x.document_id), names, deposit, kinds.get(x.document_id))
                | exchange.line(exchanges.get(x.document_id), place, places)
                | {"cause": causes.get(x.document_id)}  # why a draft waits (D301)
                for x in read.lines
            ],
        },
        "hints": waiting.hints(conn, company_id, place, causes, (date_from, date_to)),
        # the statements beside it (Alt+← / Alt+→): their periods, None — none
        "before": None if before is None else {"from": before.date_from, "to": before.date_to},
        "after": None if after is None else {"from": after.date_from, "to": after.date_to},
    }


def _kind(x: StatementLine, deposit: bool, own: OperationType | None = None) -> str:
    """What the operation is, in the words the person chose it by when it was loaded — as
    the money goes (D282, D293), the company's own kind after them; "" — not a bank
    operation."""
    by_way = (KIND_WORDS if deposit else FILE_WORDS).get(x.direction, ())
    said = dict(by_way).get(x.kind) or KIND_NAMES.get(x.kind)
    words = tr(said) if said else ""
    return f"{words} · {own.name}" if own and words else words


def _choice(x: StatementLine, own: OperationType | None) -> str | None:
    """The kind of a draft as its line's list has it — a nature, «#12» the company's own:
    a draft is a question, and its kind is answered on the line as when it was loaded
    (D290). None — nothing to choose: posted, or a transfer (the accounts say what it is)."""
    if x.status != "draft" or x.kind in ("", "conversion", TRANSFER):
        return None
    return f"{OWN}{own.id}" if own else x.kind


def _line(
    x: StatementLine,
    answer: DraftAnswer | None = None,
    names: dict[str, str] | None = None,
    deposit: bool = False,
    own: OperationType | None = None,
) -> dict[str, Any]:
    codes = [c.strip() for c in x.corr.split(",") if c.strip()]
    return {
        # what the person decided of the line — the kind, and the account by its name (D276)
        "kind": _kind(x, deposit, own),
        "choice": _choice(x, own),
        "direction": x.direction,
        "account": ", ".join((names or {}).get(c, c) for c in codes),
        "number": x.number if x.removal_id is None else None,
        "date": x.doc_date,
        "memo": x.memo,
        "status": x.status,
        "in": plain(x.money_in),
        "out": plain(x.money_out),
        "balance": None if x.balance is None else plain(x.balance),
        "counterparty": x.counterparty,
        "corr": x.corr,
        "checked": x.checked,
        "note": x.note,
        "duplicate": x.duplicate,
        # what can be marked (D256): a bank operation; a line deleted — by its removal (D243)
        "operation": x.removal_id is None and x.kind not in ("", "conversion"),
        "removal": x.removal_id,
        # a draft's answers (2026-12-10): the button that posts it as it is, in its words,
        # and whether an e-qaimə can be chosen
        "answer": answer and {"post": answer_text(answer), "invoices": answer.invoices},
    }


def accounts_page(asked: Asked) -> Answer:
    """«Банк»: the bank accounts by group, balances at the end of the period."""
    view = asked.view
    found = accounts(view.conn, view.company_id, view.date_to)
    if view.writable:
        found["newAccount"] = new.form(view.conn, view.company_id)
    return found


def statements_page(asked: Asked) -> Answer:
    """The statements of one bank account in the period."""
    view = asked.view
    key = asked.params["key"]
    shown = statements(view.conn, view.company_id, key, *_dates(view))
    if view.writable:
        place = place_of(view.conn, view.company_id, key)
        shown["details"] = details.shown(view.conn, view.company_id, place, view.date_to)
    return {**shown, "opening": _opening(view, key)}


def _opening(view: View, key: str) -> dict[str, Any] | None:
    """The opening balance the first statement offers — only to a user who may write."""
    if not view.writable:
        return None
    return opening.offer(view.conn, view.company_id, place_of(view.conn, view.company_id, key))


def statement_page(asked: Asked) -> Answer:
    """One statement (`?from=…&to=…`) with its lines; a line can be typed under it (D270)."""
    view = asked.view
    key = asked.params["key"]
    shown = one_statement(view.conn, view.company_id, key, *_dates(view), answers=view.writable)
    if view.writable:
        shown["entry"] = line.entry_frame(Catalog(view.conn, view.company_id))
        place = place_of(view.conn, view.company_id, asked.params["key"])
        shown["marked"] = marked.frame(view.conn, view.company_id, place)
        shown["kinds"] = statement_kinds(operation_types(view.conn, view.company_id), place)
    shown["opening"] = _opening(view, asked.params["key"])
    return shown


def line_lists(what: str, asked: Asked) -> Answer:
    """What the statement's line offers: `accounts`, `last`, `invoices` (`line.lists`)."""
    view = asked.view
    return line.lists(view.conn, view.company_id, asked.params["key"], what, asked.query)


def account_add(sent: Sent) -> Answer:
    """A new bank account (`new.add`)."""
    with sent.ledger() as (ledger, company_id):
        return new.add(ledger, company_id, sent.data)


def opening_take(sent: Sent) -> Answer:
    """The bank's balance at the start into the opening balances (`opening.take`)."""
    with sent.ledger() as (ledger, company_id):
        return opening.take(ledger, company_id, sent.params["key"])


def opening_remove(sent: Sent) -> Answer:
    """The opening balance of the account taken back (`opening.remove`)."""
    with sent.ledger() as (ledger, company_id):
        return opening.remove(ledger, company_id, sent.params["key"])


def rates_page(asked: Asked) -> Answer:
    """«Курсы валют» (`rates.page`)."""
    view = asked.view
    return rates.page(view.conn, view.company_id, *_dates(view))


def rates_progress(asked: Asked) -> Answer:
    """How far the loading of the Central Bank's rates got."""
    return rates.progress(asked.view.company)


def rates_load(sent: Sent) -> Answer:
    """The Central Bank's rates of the days that lack one — cbar.az is asked with no
    connection held (this runs alone), then written at once."""
    with sent.ledger() as (ledger, company_id):
        days = rates.wanted(ledger.conn, company_id, sent.data)
    if not days:
        return {"done": True, "loaded": 0, "message": tr("Курсы ЦБА за этот период уже загружены")}
    got = rates.fetch(sent.company, days)
    with sent.ledger() as (ledger, company_id):
        return rates.write(ledger, company_id, got)


def rates_set(sent: Sent) -> Answer:
    """A rate typed by hand (`rates.set_rate`)."""
    with sent.ledger() as (ledger, company_id):
        return rates.set_rate(ledger, company_id, sent.data)


def details_take(sent: Sent) -> Answer:
    """The details of a bank account corrected (`details.take`)."""
    with sent.ledger() as (ledger, company_id):
        return details.take(ledger, company_id, sent.params["key"], sent.data)


def closing_take(sent: Sent) -> Answer:
    """The bank's balance at the end of a statement (`closing.take`)."""
    with sent.ledger() as (ledger, company_id):
        return closing.take(ledger, company_id, sent.params["key"], sent.data)


def type_add(sent: Sent) -> Answer:
    """A kind of the company's own (D282, `types.add`)."""
    with sent.ledger() as (ledger, company_id):
        return types.add(ledger, company_id, sent.data)


def folder_take(sent: Sent) -> Answer:
    """The counterparties of a load put into a folder (D297, `folders.take`)."""
    with sent.ledger() as (ledger, company_id):
        return folders.take(ledger, company_id, sent.data)


def line_post(sent: Sent) -> Answer:
    """A statement's line typed, posted (D270)."""
    with sent.ledger() as (ledger, company_id):
        return line.post_line(ledger, company_id, sent.params["key"], sent.data)


def line_parts(asked: Asked) -> Answer:
    """The parts of the statement's line №`number` (`split.parts`)."""
    view = asked.view
    number = asked.query.get("number", "")
    if not number.isdecimal():
        raise ValueError(tr("Неверный запрос списка"))
    return split.parts(view.conn, view.company_id, asked.params["key"], int(number))


def line_split(sent: Sent) -> Answer:
    """The statement's line split into parts (`split.split`)."""
    with sent.ledger() as (ledger, company_id):
        return split.split(ledger, company_id, sent.params["key"], sent.data)


def line_fact(asked: Asked) -> Answer:
    """The statement's line №`number` as it is, to correct it (`edit.fact`)."""
    view = asked.view
    number = asked.query.get("number", "")
    if not number.isdecimal():
        raise ValueError(tr("Неверный запрос списка"))
    return edit.fact(view.conn, view.company_id, asked.params["key"], int(number))


def line_change(sent: Sent) -> Answer:
    """The statement's line corrected (`edit.change`)."""
    with sent.ledger() as (ledger, company_id):
        return edit.change(ledger, company_id, sent.params["key"], sent.data)


def lines_found(asked: Asked) -> Answer:
    """The lines of the statement the search leaves (`?from=…&to=…&q=`, D256)."""
    view = asked.view
    key, query = asked.params["key"], asked.query.get("q", "")
    return marked.found(view.conn, view.company_id, key, *_dates(view), query)


def marked_directories(asked: Asked) -> Answer:
    """The directories the marked lines' accounts keep (`marked.directories`)."""
    view = asked.view
    numbers = asked.query.get("numbers", "")
    return marked.directories(view.conn, view.company_id, asked.params["key"], numbers)


def marked_change(sent: Sent) -> Answer:
    """The marked lines changed at once, or deleted (`marked.change`)."""
    with sent.ledger() as (ledger, company_id):
        return marked.change(ledger, company_id, sent.company, sent.params["key"], sent.data)


def removal_undo(sent: Sent) -> Answer:
    """«Geri al» of a deletion (`marked.undo`)."""
    with sent.ledger() as (ledger, company_id):
        return marked.undo(ledger, company_id, sent.company, sent.params["key"], sent.data)


def removed_change(sent: Sent) -> Answer:
    """The deleted lines of the bank restored, or said duplicates (`marked.removed`)."""
    with sent.ledger() as (ledger, company_id):
        return marked.removed(ledger, company_id, sent.params["key"], sent.data)


def advances_check(sent: Sent) -> Answer:
    """What «Зачесть авансы» would offset, nothing written (`advances.check`)."""
    with sent.ledger() as (ledger, company_id):
        return advances.check(ledger, company_id, sent.data)


def advances_offset(sent: Sent) -> Answer:
    """The counterparty's advances set against its e-qaimə (`advances.offset`)."""
    with sent.ledger() as (ledger, company_id):
        return advances.offset(ledger, company_id, sent.data)


def _dates(view: View) -> tuple[str, str]:
    return view.date_from, view.date_to


def file_page(asked: Asked) -> Answer:
    """«Выписка из файла» (D269): only the page around — the files come with its requests."""
    return {}


def file_check(sent: Sent) -> Answer:
    """What loading the files would do, nothing written (`file.check`)."""
    with sent.ledger() as (ledger, company_id):
        return file.check(ledger, company_id, sent.data)


def file_load(sent: Sent) -> Answer:
    """The lines ticked into the books (`file.load`)."""
    with sent.ledger() as (ledger, company_id):
        return file.load(ledger, company_id, sent.data)


def portal_page(asked: Asked) -> Answer:
    """«ƏDV depozit с портала» (D272): what was loaded before, the period to load next."""
    view = asked.view
    key = asked.params["key"]
    where = (view.company, key)
    return portal.page(view.conn, view.company_id, key, date.today(), asked.query, where)


def _portal_read(sent: Sent, again: bool) -> DepositFetched:
    """The portal read for the account — outside the reader, no connection held while the
    portal answers (`portal.read_portal`)."""
    with sent.ledger() as (ledger, company_id):
        portal.deposit_place(ledger.conn, company_id, sent.params["key"])
        tin = company_tax_id(ledger.conn, company_id) or ""
    where = (sent.company, sent.params["key"])
    return portal.read_portal(where, tin, sent.data, date.today(), again)


def portal_check(sent: Sent) -> Answer:
    """What loading the period from the portal would do, nothing written: the first look
    reads the portal anew, a tick takes what was read — and the page that came back to
    what was read a moment ago (`kept`)."""
    again = sent.data.get("take") is None and not sent.data.get("kept")
    fetched = _portal_read(sent, again=again)
    with sent.ledger() as (ledger, company_id):
        key = sent.params["key"]
        return portal.check(ledger, company_id, key, sent.data, date.today(), fetched)


def portal_load(sent: Sent) -> Answer:
    """The portal's operations ticked into the books — those the page showed."""
    fetched = _portal_read(sent, again=False)
    where = (sent.company, sent.params["key"])
    try:
        with sent.ledger() as (ledger, company_id):
            return portal.load(
                ledger,
                company_id,
                sent.params["key"],
                sent.data,
                date.today(),
                fetched,
                lambda text: portal.say(where, text),
            )
    finally:
        portal.say(where, "")
        portal.forget_read(where)


def portal_reconciled(sent: Sent) -> Answer:
    """The period the page showed marked reconciled with the portal (`reconciled.mark`)."""
    fetched = _portal_read(sent, again=False)
    with sent.ledger() as (ledger, company_id):
        place = portal.deposit_place(ledger.conn, company_id, sent.params["key"])
        return reconciled.mark(ledger, company_id, place, fetched)


def portal_progress(asked: Asked) -> Answer:
    """How far the reading of the portal got: the page asks while it waits."""
    return portal.progress((asked.view.company, asked.params["key"]))


def loaded_remove(sent: Sent) -> Answer:
    """«Удалить загруженное за период» (`BankPeriodRemovalCommands.remove_loaded`)."""
    with sent.ledger() as (ledger, company_id):
        place = place_of(ledger.conn, company_id, sent.params["key"])
        first = iso_date(str(sent.data.get("from") or ""), "")
        last = iso_date(str(sent.data.get("to") or ""), "")
        if not first or not last or last < first:
            raise ValueError(tr("Неверный период"))
        done = ledger.bank.remove_loaded(company_id, place, first, last)
        n = len(done.removed.kept) + len(done.removed.gone)
        text = (
            tr("Удалено строк: {n}. Теперь загрузите выписку снова.", n=n)
            if n
            else tr("За этот период загруженных строк нет.")
        )
        return {"message": text, "opening": opening.left(ledger.conn, company_id, place)}


def portal_signin(sent: Sent) -> Answer:
    """The portal signed in for the company — its window may take minutes: this runs alone,
    outside the reader, and holds no connection while it waits (`portal.signin`)."""
    with sent.ledger() as (ledger, company_id):
        portal.deposit_place(ledger.conn, company_id, sent.params["key"])
        tin = company_tax_id(ledger.conn, company_id)
        name = company_name(ledger.conn, company_id)
    return portal.signin(tin, name)


def portal_tin(sent: Sent) -> Answer:
    """«Да»: the firm signed in on the portal is this company (`portal.bind`)."""
    with sent.ledger() as (ledger, company_id):
        return portal.bind(ledger, company_id, sent.data)
