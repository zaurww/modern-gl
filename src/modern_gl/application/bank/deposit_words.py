"""What the loading of the ƏDV deposit account from the portal says (D112, D115): what
was loaded before, what the import is about to do and did, the portal's balance beside the
books' — the program's window and the browser's say the same."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from modern_gl.application.bank.deposit_commands import DepositImported
from modern_gl.application.bank.deposit_import import (
    PortalLoad,
    loaded_already,
    loaded_spans,
    unfinished_days,
)
from modern_gl.application.bank.imported import DRAFT, POSTED
from modern_gl.application.bank.operations import CUSTOMER, IN, OUT, SUPPLIER, TAX, TRANSFER
from modern_gl.application.bank.words import gap_text
from modern_gl.domain.dates import date_range
from modern_gl.domain.money import format_minor
from modern_gl.i18n import N_, tr

# What an operation of the ƏDV deposit is, said as the money goes (D282): the user chooses
# the kind, the account follows it; the likelier first.
KIND_WORDS = {
    IN: (
        (CUSTOMER, N_("ƏDV от покупателя")),
        (TRANSFER, N_("Со своего банковского счёта")),
        (SUPPLIER, N_("Возврат ƏDV от поставщика")),
        (TAX, N_("Возврат из бюджета")),
    ),
    OUT: (
        (SUPPLIER, N_("ƏDV поставщику")),
        (TAX, N_("В бюджет")),
        (CUSTOMER, N_("Возврат ƏDV покупателю")),
        (TRANSFER, N_("На свой банковский счёт")),
    ),
}


def deposit_kinds(direction: str) -> list[tuple[str, str]]:
    """The kinds an operation of the deposit may be, each with its words."""
    return [(kind, tr(words)) for kind, words in KIND_WORDS[direction]]


def loaded_text(
    loads: Sequence[PortalLoad], date_from: str, date_to: str, asked: bool = True
) -> tuple[str, bool]:
    """What was loaded before, and whether the period `date_from`–`date_to` is among it
    (`asked` — it is about to be loaded, not loaded just now)."""
    if not loads:
        return tr("С портала в этот счёт ещё ничего не загружалось."), False
    texts = []
    spans = loaded_spans(loads)
    if spans:
        periods = (date_range(a, b, "–") for a, b in spans)
        texts.append(tr("Уже загружено с портала: {periods}.", periods=", ".join(periods)))
    unfinished = [date.fromisoformat(d).strftime("%d.%m.%Y") for d in unfinished_days(loads)]
    if unfinished:
        texts.append(
            tr(
                "{days} загружено, пока день не кончился: поздние операции этого дня "
                "возьмутся при следующей загрузке.",
                days=", ".join(unfinished),
            )
        )
    again = asked and loaded_already(loads, date_from, date_to)
    if again:
        texts.append(tr("Выбранный период уже загружен."))
    return " ".join(texts), again


def balance_text(books: int, portal: int, after: int | None) -> tuple[str, bool]:
    """The portal's balance now beside the books' — and, before writing (`after`), the
    books' once the operations ticked are posted; whether they differ."""
    text = tr(
        "На портале сейчас {portal} ₼, в программе {books} ₼",
        portal=format_minor(portal),
        books=format_minor(books),
    )
    if after is not None:
        text += tr(", после загрузки будет {after} ₼", after=format_minor(after))
    else:
        after = books
    if after != portal:
        text += " — " + gap_text(portal - after, portal=True)
    return text + ".", after != portal


def preview_summary(seen: DepositImported) -> str:
    """What the import is about to do, in one line over the rows."""
    posted = sum(1 for row in seen.rows if row.state == POSTED)
    drafts = sum(1 for row in seen.rows if row.state == DRAFT)
    if not (posted or drafts or seen.linked):
        return tr("Новых операций нет — запишутся только остатки дней по порталу.")
    text = tr(
        "Будет проведено {posted}, черновиками {drafts} (причина — в строке)",
        posted=posted,
        drafts=drafts,
    )
    if seen.linked:
        text += tr(", введённых вручную будет связано {n}", n=seen.linked)
    if seen.known:
        text += tr(", уже есть {n}", n=seen.known)
    if seen.counterparties:
        text += tr(", новых контрагентов {n}", n=seen.counterparties)
    return text + ". " + tr("Снимите галочку с того, что загружать не нужно.")


def summary(done: DepositImported) -> str:
    """What the import did, in one line after it."""
    text = (
        tr(
            "С портала: проведено {posted}, не разнесено {drafts}",
            posted=done.posted,
            drafts=len(done.drafts),
        )
        if done.drafts
        else tr("С портала: проведено {posted}", posted=done.posted)
    )
    if done.counterparties:
        text += tr(", новых контрагентов {n}", n=done.counterparties)
    if not (done.posted or done.drafts or done.linked):
        text += tr(" — новых операций нет")
    return text
