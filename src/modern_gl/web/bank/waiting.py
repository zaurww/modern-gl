"""The drafts of an account said once over its statements (D299, D300): how many are not
posted; which of them no answer on a line helps — the e-qaimə are not in the books — and
which the e-qaimə loaded since answer: «Проверить заново» posts those. `application.bank`
decides; here only words and JSON."""

from __future__ import annotations

from typing import Any

from modern_gl.application.bank.places import BankPlace
from modern_gl.application.bank.text_rules import waiting_for_text
from modern_gl.application.bank.waiting import (
    ACCOUNT,
    CAUSES,
    OWN,
    PARTY,
    Waiting,
    accounts_waited_for,
    draft_causes,
    waiting_drafts,
)
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection
from modern_gl.web.bank.places import place_of
from modern_gl.web.sections import Answer, Sent


def cause_labels() -> dict[str, str]:
    """Why a draft waits, in words — over the list with how many, over the lines shown —
    and the words of what is done about it there."""
    return {
        "recheck": tr("Проверить заново"),
        "ibanLines": tr("строк: {n}"),
        "ibanWhat": tr("Не ваш — счёт учёта…"),
        "textWords": tr("слова из назначения"),
        "textWhat": tr("Счёт для таких строк…"),
        "onlyShown": tr("Показаны только:"),
        "showAllLines": tr("показать все"),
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


def hints(
    conn: Connection,
    company_id: int,
    place: BankPlace,
    causes: dict[int, str],
    period: tuple[str, str],
) -> dict[str, Any]:
    """What to do about a cause, said over its lines. Transfers to an own account the
    program lacks (D302, D303): the accounts they wait for — each answered once — and
    both ways out: the bank calls a loan account the company's own as well."""
    found: dict[str, Any] = {}
    asked = {ACCOUNT, PARTY} & set(causes.values())
    answerable = {doc for doc, _ in waiting_for_text(conn, company_id).values()} if asked else ()
    for cause in sorted(asked):
        if not any(c == cause and doc in answerable for doc, c in causes.items()):
            continue  # a payment with a VÖEN is its counterparty's, not the words'
        found[cause] = {  # the words of a purpose, answered once (D305)
            "text": tr(
                "Таких строк много? Назовите слова из их назначения и счёт: программа "
                "проведёт все строки с этими словами, у которых нет VÖEN, и дальше будет "
                "знать сама. Счёт просит статью — назовите и её. Правило останется в "
                "«Hesab bağlantı kodları»."
            ),
            "words": True,
        }
    if OWN not in causes.values():
        return found
    return found | {
        OWN: {
            "text": tr(
                "Счёт ваш — загрузите его выписку: программа сама сделает из этих строк "
                "переводы. Не ваш (кредит, депозит) — выберите счёт учёта: строки уйдут на "
                "него, и дальше программа будет знать сама."
            ),
            "ibans": [
                {"iban": iban, "n": n}
                for iban, n in accounts_waited_for(conn, company_id, place, *period)
            ],
        }
    }


def iban_answer(sent: Sent) -> Answer:
    """«Этот IBAN — счёт такой-то» (D303): the rule, and the lines that waited go there."""
    iban, account = str(sent.data.get("iban") or ""), sent.data.get("account")
    if not iban or not isinstance(account, int):
        raise ValueError(tr("Неверные данные формы"))
    with sent.ledger() as (ledger, company_id):
        place_of(ledger.conn, company_id, sent.params["key"])
        done = ledger.bank.answer_iban(company_id, iban, account)
    if done.posted == done.changed:
        return {"message": tr("Проведено: {n}", n=done.posted)}
    text = tr(
        "Счёт дан строкам: {n}. Проведено: {posted} — остальным чего-то не хватает, "
        "причина сказана в строке.",
        n=done.changed,
        posted=done.posted,
    )
    return {"message": text}


def text_answer(sent: Sent) -> Answer:
    """«В назначении такие слова — счёт такой-то» (D305): the rule, and the lines that
    waited with these words go there."""
    words, account = str(sent.data.get("words") or ""), sent.data.get("account")
    value = sent.data.get("value")  # the subconto the rule names (D306)
    if not isinstance(account, int) or not isinstance(value, int | None):
        raise ValueError(tr("Неверные данные формы"))
    with sent.ledger() as (ledger, company_id):
        place_of(ledger.conn, company_id, sent.params["key"])
        done = ledger.bank.answer_text(company_id, words, account, value)
    if not done.changed:
        return {"message": tr("Правило записано. Ждущих строк с такими словами нет.")}
    if done.posted == done.changed:
        return {"message": tr("Проведено: {n}", n=done.posted)}
    text = tr(
        "Счёт дан строкам: {n}. Проведено: {posted} — остальным чего-то не хватает, "
        "причина сказана в строке.",
        n=done.changed,
        posted=done.posted,
    )
    return {"message": text}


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
