"""The drafts of an account said once over its statements (D299, D300): how many are not
posted; which of them no answer on a line helps — the e-qaimə are not in the books — and
which the e-qaimə loaded since answer: «Проверить заново» posts those. `application.bank`
decides; here only words and JSON."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.waiting import CAUSES, Waiting, draft_causes, waiting_drafts
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import place_of
from modern_gl.web.sections import Answer, Sent


def cause_labels() -> dict[str, str]:
    """Why a draft waits, in words: over the list with how many, over the lines shown."""
    return {
        "cause.eqaime": tr("ждут e-qaimə"),
        "cause.came": tr("e-qaimə уже есть"),
        "cause.advance": tr("аванс?"),
        "cause.spread": tr("разложено по старым e-qaimə"),
        "cause.party": tr("контрагента нет в справочнике"),
        "cause.tax": tr("налог без счёта"),
        "cause.account": tr("счёт не выбран"),
        "cause.own": tr("перевод на свой счёт, которого нет"),
        "cause.ready": tr("вопросов нет — провести"),
    }


def notes(
    conn: Connection, company_id: int, place: BankPlace, drafts: int, period: tuple[str, str]
) -> dict[str, Any]:
    """`waiting` — the drafts of the period shown, `causes` — why they wait, how many of
    each (the page links each to its lines); `lacking`, `came` — of the account."""
    asked = waiting_drafts(conn, company_id, place) if drafts else Waiting(0, 0)
    found = list(draft_causes(conn, company_id, place, *period).values()) if drafts else []
    return {
        "causes": [{"cause": c, "n": found.count(c)} for c in CAUSES if c in found],
        # one cause said once (2026-12-11): the drafts do not move the balance
        "waiting": tr("Не проведено черновиков: {n}. Остаток считается без них.", n=drafts)
        if drafts
        else "",
        "lacking": tr(
            "Из них {n} называют e-qaimə, которых в программе нет: загрузите e-qaimə "
            "(Alış, Satış) и проверьте заново — программа проведёт их сама.",
            n=asked.lacking,
        )
        if asked.lacking
        else "",
        "came": tr(
            "E-qaimə для {n} черновиков уже в программе — проверьте заново: что без "
            "вопросов, программа проведёт сама.",
            n=asked.came,
        )
        if asked.came
        else "",
    }


def recheck(sent: Sent) -> Answer:
    """«Проверить заново»: the drafts the e-qaimə loaded since answer are posted."""
    with sent.ledger() as (ledger, company_id):
        place_of(ledger.conn, company_id, sent.params["key"])
        done = ledger.bank.recheck_waiting(company_id)
    text = (
        tr("Проведено: {n}", n=done.posted)
        if done.posted
        else tr("Нового нет: e-qaimə для этих строк ещё не загружены.")
    )
    if done.posted and done.waiting:
        text += "  ·  " + tr("ещё ждут e-qaimə: {n}", n=done.waiting)
    return {"message": text}
