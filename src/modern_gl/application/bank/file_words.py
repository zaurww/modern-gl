"""What the loading of an operation from outside says (D146, D112): what each line
becomes and what the import does (did) with it, the summary of the lines — the program's
window and the browser's say the same."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from modern_gl.application.bank.file_commands import FileImported
from modern_gl.application.bank.files import BankFile
from modern_gl.application.bank.imported import DRAFT, KNOWN, LINKED, POSTED, SKIPPED, ImportRow
from modern_gl.application.invoices import eqaime_known
from modern_gl.domain.dates import date_range
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr
from modern_gl.infrastructure.db import Connection

CHOICES = (POSTED, DRAFT, LINKED)  # what can be left out; KNOWN is in the books already


def _money(minor: int) -> str:
    return "" if minor == 0 else format_minor(minor)


def becomes(row: ImportRow) -> str:
    """'62.1 · MT260411000001 540.00; 62.1 · MT260812000002 54.00' — the account, the
    e-qaimə the money closes, the amount when there is more than one line."""
    parts = []
    for code, invoice, amount in row.lines:
        text = " · ".join(x for x in (code or tr("счёт не определён"), invoice) if x)
        if len(row.lines) > 1:
            text += f" {_money(amount)}"
        parts.append(text)
    return "; ".join(parts)


def state(row: ImportRow, written: bool) -> str:
    """What the import does with the operation — or, `written`, what it did."""
    if row.state == KNOWN and row.reason:  # deleted there, or another amount than the bank's
        return tr("уже есть: {why}", why=row.reason)
    if row.state == KNOWN:
        return tr("уже есть")
    if row.state == SKIPPED:  # not in the books: never unsaid
        return tr("не загружена: {why}", why=row.reason)
    if row.state == LINKED:
        return tr("введена вручную — связана") if written else tr("введена вручную — будет связана")
    if row.state == POSTED and row.reason:  # on the unidentified account: to move later
        return row.reason
    if row.state == POSTED:
        return tr("проведена") if written else tr("новая — будет проведена")
    return tr("черновик: {why}", why=row.reason)


def drafts_first(rows: list[ImportRow]) -> list[ImportRow]:
    """The lines to check above, the rest in the order of the files."""
    return sorted(rows, key=lambda row: row.state != DRAFT and not row.reason)


def preview_summary(seen: FileImported) -> str:
    if not (seen.posted or seen.drafts):
        return tr("Новых строк нет — запишутся только остатки дней по выписке.")
    text = tr(
        "Будет проведено {posted}, на проверку черновиками {drafts} (причина — в строке)",
        posted=seen.posted,
        drafts=seen.drafts,
    )
    if seen.known:
        text += tr(", уже есть {n}", n=seen.known)
    if seen.differ:
        text += tr(", сумма не как в банке: {n} (красные строки)", n=seen.differ)
    if seen.unknown_parties:
        text += tr(", контрагентов нет в справочнике: {n}", n=seen.unknown_parties)
    if seen.made:
        text += ", " + tr("новых счетов: {n}", n=seen.made)
    return text + ". " + tr("Снимите галочку с того, что загружать не нужно.")


def summary(done: FileImported) -> str:
    text = tr(
        "Из выписки: проведено {posted}, на проверку {drafts}",
        posted=done.posted,
        drafts=done.drafts,
    )
    if done.known:
        text += tr(", уже есть {n}", n=done.known)
    if done.differ:
        text += tr(", сумма не как в банке: {n} (красные строки)", n=done.differ)
    if done.skipped:
        text += tr(", не загружено {n} (строки сверху, причина — в строке)", n=done.skipped)
    if done.linked:
        text += tr(", введённых вручную связано {n}", n=done.linked)
    if done.unknown_parties:
        text += tr(", контрагентов нет в справочнике: {n}", n=done.unknown_parties)
    if done.made:
        text += ", " + tr("новых счетов: {n}", n=done.made)
    if not (done.posted or done.drafts or done.linked):
        text += tr(" — новых строк нет")
    return tr("Строк в файлах: {n}. ", n=len(done.rows)) + text


def rates_text(missing: Mapping[str, Sequence[str]]) -> str:
    """«Нет курса ЦБА: EUR — дней: 17» (`currencies.days_without_rate`); "" — all known."""
    parts = [tr("{code} — дней: {n}", code=code, n=len(days)) for code, days in missing.items()]
    if not parts:
        return ""
    return tr(
        "Нет курса ЦБА: {what}. Без курса строки этих дней не проводятся.", what=", ".join(parts)
    )


def eqaime_advice(
    conn: Connection, company_id: int, files: Sequence[BankFile], seen: FileImported
) -> str:
    """Senders the directory lacks and no e-qaimə of the files' months known: the
    names and the unpaid come from the portal — better loaded first (D205, D206)."""
    if not seen.unknown_parties or not files:
        return ""
    first = min(f.date_from for f in files)
    last = max(f.date_to for f in files)
    if eqaime_known(conn, company_id, first[:8] + "01", last):
        return ""
    return tr(
        "За {period} e-qaimə не загружены: контрагентов и неоплаченные программа берёт "
        "из них. Лучше сначала загрузить e-qaimə с портала, потом выписку.",
        period=date_range(first, last, "–"),
    )
