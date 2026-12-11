"""What the bank's lists say of an account and a statement (D78): how far it agrees with
the bank, in words and a tone (green, amber, red) — the program's page and the browser's
say the same."""

from __future__ import annotations

from typing import TYPE_CHECKING

from modern_gl.application.bank.accounts import BankAccount
from modern_gl.application.bank.statements import DIFF, OK, BankStatement
from modern_gl.domain.money import format_minor
from modern_gl.i18n import tr

if TYPE_CHECKING:
    from modern_gl.application.bank.batch_commands import BulkPosted
    from modern_gl.application.bank.draft_answers import DraftAnswer
    from modern_gl.application.bank.removal_commands import Removed
    from modern_gl.application.bank.wrong_account_commands import NotThisAccount


def checks_text(a: BankAccount) -> str:
    """What is left to check against the bank; a cash desk has no bank."""
    if a.place.is_cash:
        return ""
    parts = []
    if a.differences:
        parts.append(tr("не сходится с банком: {n}", n=a.differences))
    if a.unchecked:
        # the words of a statement (D132: «не сверена» told the user nothing), counted
        parts.append(tr("остаток банка не введён — выписок: {n}", n=a.unchecked))
    if not parts and a.last_statement:
        return tr("всё сверено")
    return "  ·  ".join(parts)


def checks_tone(a: BankAccount) -> str | None:
    if a.place.is_cash:
        return None
    if a.differences:
        return "red"
    if a.unchecked:
        return "amber"
    return "green" if a.last_statement else None


def status_text(s: BankStatement, portal: bool = False) -> str:
    """How a statement agrees with the bank; `portal` — the ƏDV deposit, with the portal."""
    if s.removed:  # the bank moved this money: the books lack it, whatever the balances
        return tr("удалено строк банка: {n}", n=s.removed)
    if s.is_opening:
        return tr("начальный остаток")
    if s.status == OK:
        return tr("сверена")
    if s.status == DIFF and s.drafts:  # the drafts do not move the balance: say so
        return gap_text(s.difference or 0, portal) + tr(" · черновиков {n}", n=s.drafts)
    if s.status == DIFF:
        return gap_text(s.difference or 0, portal)
    return tr("остаток портала не загружен") if portal else tr("остаток банка не введён")


def gap_text(gap: int, portal: bool = False) -> str:
    """A difference in words (2026-12-10: «расхождение 4 700.00» told a newcomer neither
    between what nor which way): `gap` — the bank's (the portal's) balance less the
    program's."""
    amount = format_minor(abs(gap))
    if portal:
        if gap > 0:
            return tr("на портале на {amount} ₼ больше, чем в программе", amount=amount)
        return tr("на портале на {amount} ₼ меньше, чем в программе", amount=amount)
    if gap > 0:
        return tr("в банке на {amount} больше, чем в программе", amount=amount)
    return tr("в банке на {amount} меньше, чем в программе", amount=amount)


def same_gap(s: BankStatement, before: BankStatement | None) -> bool:
    """The difference came with the statement before (D290): one cause, said once — on the
    day it appeared — not on every statement after it."""
    return (
        before is not None
        and s.status == DIFF
        and not s.removed
        and s.difference == before.difference
    )


def status_tone(s: BankStatement) -> str | None:
    if s.is_opening:
        return None
    # the bank's lines deleted: amber, waiting — not red all over after a deletion
    return "amber" if s.removed else {OK: "green", DIFF: "red"}.get(s.status, "amber")


def removed_text(done: Removed, others: int = 0, duplicate: bool = False) -> str:
    """«Удалено операций: 3 · строк банка 2 — в «Удалённых» выписки»."""
    text = tr("Удалено операций: {n}", n=len(done.kept) + len(done.gone))
    if done.kept and duplicate:
        text += "  ·  " + tr("строк банка {n} — дубли", n=len(done.kept))
    elif done.kept:
        text += "  ·  " + tr("строк банка {n} — в «Удалённых» выписки", n=len(done.kept))
    if others:
        text += "  ·  " + tr("других документов {n} — не тронуты", n=others)
    return text


def not_this_text(done: NotThisAccount) -> str:
    """«Убрано строк банка: 2 · остаток банка снят за 2 дн. · IBAN счёта снят»."""
    text = tr("Убрано строк банка: {n}", n=len(done.operations) + len(done.removals))
    if done.closings:
        text += "  ·  " + tr("остаток банка снят за {n} дн.", n=len(done.closings))
    if done.ibans:
        text += "  ·  " + tr("IBAN счёта снят")
    return text


def answer_text(answer: DraftAnswer) -> str:
    """The button that posts a draft as it is: money that names no e-qaimə is an advance."""
    return tr("Аванс — провести") if answer.advance else tr("Провести")


def kept_draft_text(why: str) -> str:
    """A draft answered that the books still refuse: the parts are kept, the reason said."""
    return tr("Части сохранены, строка осталась черновиком: {why}", why=why)


def reasons(result: BulkPosted) -> str:
    """«№163: строка 1: не указан счёт» — a line for each operation left as it was."""
    return "\n".join(f"№{number}: {why}" for number, why in result.failed)
